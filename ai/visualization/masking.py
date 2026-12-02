"""
Masked editing + paste-back (2026-11-11). The image model is asked to repaint
only the floor zone where furniture goes, and after generation the original
photograph's own pixels are restored wherever the model's frame still matches
them (composite() says why it is not a hard paste-back outside the mask), so
the "after" image carries the real room's texture and light.

The editable zone comes from the pretrained SegFormer segmentation already
used for room analysis (ai.room_analysis.segmentation): the lower part of the
room, from just above the visible floor, minus every window, door and ceiling
region. The upper walls, ceiling, windows and doors are always the original. No training and no dataset: one pretrained
model, a polygon fill and an alpha composite.

ponytail: the band's top is a fixed fraction of the image height, not a
per-item depth estimate; a tall wardrobe near the camera can be clipped at the
band's top. Upgrade path: grow the band from the layout's tallest item.
"""
from __future__ import annotations

import io
import os
import tempfile

from PIL import Image, ImageChops, ImageDraw, ImageFilter

# How far above the floor's top edge furniture may be painted, as a share of
# the image height (a sofa back or a bed headboard rises above the floor line).
RISE_FRACTION = 0.30
# A mask covering less than this share of the photo has too little room to
# place furniture; below it we skip masking rather than fake an edit.
MIN_EDITABLE_SHARE = 0.04
BAND_TOP_MIN = 0.30
BAND_TOP_MAX = 0.50
BOX_PAD = 0.02  # padding round each detected piece, as a share of the image size
MIN_DETECTION_CONFIDENCE = 0.35
MIN_OBJECT_SHARE = 0.003  # ignore specks of segmentation noise  # matches room analysis's own confidence bar
FEATHER_FRACTION = 0.004  # edge softening, as a share of the image's long side
# Paste-back (composite): the per-pixel difference (0-255) below which the
# model's frame counts as unchanged and the photo's own pixel is restored;
# and the largest overall colour correction applied to the generated frame.
DIFF_THRESHOLD = 28
MIN_RESTORE_SHARE = 0.01  # smallest agreeing area restored, as a share of the image
COLOUR_SHIFT_MAX = 20
PROTECTED_LABELS = ("window", "door", "ceiling")


def build_edit_mask(image_bytes: bytes) -> Image.Image | None:
    """An "L" mask the size of the photo: 255 where the model may paint,
    0 where the original must stay. None when no floor is found."""
    from ai.room_analysis.detection import detect_objects
    from ai.room_analysis.segmentation import segment_room

    with Image.open(io.BytesIO(image_bytes)) as img:
        size = img.size
    # segment_architecture reads from a path; a temp file keeps it unchanged.
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        Image.open(io.BytesIO(image_bytes)).convert("RGB").save(tmp, format="PNG")
        path = tmp.name
    try:
        regions, objects = segment_room(path)
        detections = detect_objects(path)
    finally:
        os.unlink(path)
    return mask_from_regions(size, regions, detections, objects)


# Detector classes that show each catalog category in a photo (COCO has no
# lamp, rug, cabinet, shelf or curtain class, so those can't be located).
COCO_FOR_CATEGORY = {
    "sofa": ("couch",), "chair": ("chair",), "bed": ("bed",), "table": ("dining table",),
    "tv": ("tv",), "decor": ("potted plant", "vase", "clock"),
}


def _segment_and_detect(image_bytes: bytes):
    from ai.room_analysis.detection import detect_objects
    from ai.room_analysis.segmentation import segment_room

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        Image.open(io.BytesIO(image_bytes)).convert("RGB").save(tmp, format="PNG")
        path = tmp.name
    try:
        regions, objects = segment_room(path)
        detections = detect_objects(path)
    finally:
        os.unlink(path)
    return regions, objects, detections


def build_change_mask(
    image_bytes: bytes, *, remove_categories=(), remove_phrases=(), add=False, walls=False,
) -> Image.Image | None:
    """Mask for one chat-style change to an already-designed image
    (2026-12-02): only what the request touches may be repainted.

    - removed/replaced items: their detected boxes (padded);
    - additions: the lower band of the room minus every piece of furniture
      that stays, so the new item lands in free space;
    - wall colour: the wall regions minus furniture, windows and doors.
    When a removed item can't be located (e.g. a lamp: no detector class),
    the band is opened without protecting furniture, so the request can
    still be honoured. Returns None when nothing editable is left."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        size = img.size
    width, height = size
    regions, _objects, detections = _segment_and_detect(image_bytes)
    dets = [d for d in detections if d.confidence >= MIN_DETECTION_CONFIDENCE]
    pad_x, pad_y = int(width * BOX_PAD), int(height * BOX_PAD)

    def box(d):
        b = d.bbox_px
        return [max(0, b["x"] - pad_x), max(0, b["y"] - pad_y), min(width, b["x"] + b["w"] + pad_x), min(height, b["y"] + b["h"] + pad_y)]

    target_classes = {c for cat in remove_categories for c in COCO_FOR_CATEGORY.get(cat, ())}
    phrase_words = [w[:4] for p in remove_phrases for w in p.lower().split() if len(w) >= 3]
    by_category = [d for d in dets if d.class_label in target_classes]
    by_phrase = [d for d in dets if any(w in d.class_label for w in phrase_words)]
    targets = by_category + [d for d in by_phrase if d not in by_category]
    # Anything asked to go that the detector can't find in the image.
    unlocated = {cat for cat in remove_categories if not any(d.class_label in COCO_FOR_CATEGORY.get(cat, ()) for d in by_category)}
    if remove_phrases and not by_phrase:
        unlocated.add("picture removal")
    stays = [d for d in dets if d not in targets]

    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    floors = [r for r in regions if r.class_label == "floor" and len(r.polygon_px) >= 3]
    floor_top = min((min(p[1] for p in f.polygon_px) for f in floors), default=int(height * 0.7))
    band_top = int(min(max(floor_top - height * RISE_FRACTION, height * BAND_TOP_MIN), height * BAND_TOP_MAX))

    if add or unlocated:
        draw.rectangle([0, band_top, width, height], fill=255)
        if not unlocated:  # protect furniture that stays, so additions land in free space
            for d in stays:
                draw.rectangle(box(d), fill=0)
    for d in targets:
        draw.rectangle(box(d), fill=255)
    if walls:
        for r in regions:
            if r.class_label == "wall" and len(r.polygon_px) >= 3:
                draw.polygon([tuple(p) for p in r.polygon_px], fill=255)
        for d in stays:
            draw.rectangle(box(d), fill=0)

    protected = Image.new("L", size, 0)
    pdraw = ImageDraw.Draw(protected)
    for r in regions:
        if r.class_label in PROTECTED_LABELS and len(r.polygon_px) >= 3:
            pdraw.polygon([tuple(p) for p in r.polygon_px], fill=255)
    mask = ImageChops.subtract(mask, protected)
    for d in targets:  # a removed piece is cleared whole, even in front of a window
        draw = ImageDraw.Draw(mask)
        draw.rectangle(box(d), fill=255)

    editable = sum(mask.histogram()[128:]) / float(width * height)
    return mask if editable >= MIN_EDITABLE_SHARE else None


def keep_outside(base_bytes: bytes, edited_bytes: bytes, mask: Image.Image) -> bytes:
    """Final image for a chat-style change: the edited pixels inside the
    (slightly grown, softened) mask, the previous image's own pixels
    everywhere else, so nothing outside the request can drift."""
    base = Image.open(io.BytesIO(base_bytes)).convert("RGB")
    edited = Image.open(io.BytesIO(edited_bytes)).convert("RGB").resize(base.size, Image.LANCZOS)
    radius = max(1.0, max(base.size) * FEATHER_FRACTION)
    grow = int(radius * 4) | 1
    soft = mask.resize(base.size, Image.NEAREST).filter(ImageFilter.MaxFilter(grow)).filter(ImageFilter.GaussianBlur(radius))
    out = Image.composite(edited, base, soft)
    buf = io.BytesIO()
    out.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def mask_from_regions(size: tuple[int, int], regions, detections=(), objects=None) -> Image.Image | None:
    width, height = size
    floors = [r for r in regions if r.class_label == "floor" and len(r.polygon_px) >= 3]
    if not floors:
        return None

    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    # Furniture hides most of the floor in a real room photo (measured: 6% and
    # 12% of two real photos were visible floor), so the floor alone leaves no
    # room for a sofa or a bed. The editable zone is the whole lower part of
    # the room, from just above the visible floor, clamped so it never reaches
    # above 30% or starts below 50% of the image height.
    floor_top = min(min(p[1] for p in f.polygon_px) for f in floors)
    band_top = int(min(max(floor_top - height * RISE_FRACTION, height * BAND_TOP_MIN), height * BAND_TOP_MAX))
    draw.rectangle([0, band_top, width, height], fill=255)
    for floor in floors:
        draw.polygon([tuple(p) for p in floor.polygon_px], fill=255)

    protected = Image.new("L", size, 0)
    pdraw = ImageDraw.Draw(protected)
    for region in regions:
        if region.class_label in PROTECTED_LABELS and len(region.polygon_px) >= 3:
            pdraw.polygon([tuple(p) for p in region.polygon_px], fill=255)
    mask = ImageChops.subtract(mask, protected)

    # Bug found live (2026-11-11, a user's photo): the band's straight top edge
    # cut through a sofa, so the model drew a new sofa below the line while the
    # old sofa's back and cushions were pasted back above it: one sofa sitting
    # on another. Every detected piece of furniture is therefore editable as a
    # whole box (padded a little), even where it crosses the band's top or sits
    # in front of a window: a piece is either fully replaced or fully kept,
    # never cut in half. The window's own pixels outside the box stay original.
    draw = ImageDraw.Draw(mask)
    pad_x, pad_y = int(width * BOX_PAD), int(height * BOX_PAD)
    for det in detections:
        if det.confidence < MIN_DETECTION_CONFIDENCE:
            continue
        b = det.bbox_px
        draw.rectangle(
            [max(0, b["x"] - pad_x), max(0, b["y"] - pad_y), min(width, b["x"] + b["w"] + pad_x), min(height, b["y"] + b["h"] + pad_y)],
            fill=255,
        )

    # The detector has no shelf, basket or cabinet class, so those were still
    # sliced at the band's top (found live: half a bookshelf kept, half
    # repainted). Every segmented object region that reaches across the band's
    # top is made editable whole; stairs, railings and curtains count as the
    # room itself (segmentation.STRUCTURE_SUBSTRINGS) and stay original.
    if objects is not None:
        import cv2
        import numpy as np

        count, labels = cv2.connectedComponents(objects.astype(np.uint8))
        min_area = width * height * MIN_OBJECT_SHARE
        crossing = np.zeros_like(objects, dtype=bool)
        for i in range(1, count):
            component = labels == i
            ys = np.nonzero(component.any(axis=1))[0]
            if ys.min() < band_top <= ys.max() and component.sum() >= min_area:
                crossing |= component
        if crossing.any():
            grow = max(3, int(max(width, height) * BOX_PAD / 2))
            grown = Image.fromarray(crossing.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(grow * 2 + 1))
            mask = ImageChops.lighter(mask, grown)

    # Doors always stay original, even under a furniture box: found live, a
    # plant's box beside a front door let the model repaint the door's lower
    # half into wall. A window may sit behind a sofa (its box wins there);
    # furniture almost never stands in front of a door.
    doors = Image.new("L", size, 0)
    ddraw = ImageDraw.Draw(doors)
    boxes = [d.bbox_px for d in detections if d.confidence >= MIN_DETECTION_CONFIDENCE]
    for region in regions:
        if region.class_label != "door" or len(region.polygon_px) < 3:
            continue
        ddraw.polygon([tuple(p) for p in region.polygon_px], fill=255)
        # Segmentation often finds only a door's upper part; a door runs down
        # to whatever stands in front of it (or the floor). Protect that strip
        # too, so a shorter new sofa can't uncover it and have it painted over.
        xs = [p[0] for p in region.polygon_px]
        x0, x1, top = min(xs), max(xs), min(p[1] for p in region.polygon_px)
        in_front = [box["y"] for box in boxes if box["x"] < x1 and box["x"] + box["w"] > x0 and box["y"] > top]
        bottom = min(in_front) if in_front else floor_top
        if bottom > top:
            ddraw.rectangle([x0, top, x1, bottom], fill=255)
    mask = ImageChops.subtract(mask, doors)

    editable = sum(mask.histogram()[128:]) / float(width * height)
    if editable < MIN_EDITABLE_SHARE:
        return None
    return mask


def api_size_for(size: tuple[int, int]) -> str:
    """The OpenAI edit size closest to the photo's shape, so the result isn't
    squashed into a square and back."""
    width, height = size
    ratio = width / height
    if ratio >= 1.2:
        return "1536x1024"
    if ratio <= 1 / 1.2:
        return "1024x1536"
    return "1024x1024"


def openai_inputs(image_bytes: bytes, mask: Image.Image) -> tuple[bytes, bytes, str]:
    """The photo and mask as same-size PNGs in OpenAI's convention (the mask's
    transparent pixels are the ones it may repaint), plus the size string."""
    image = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    size_str = api_size_for(image.size)
    target = tuple(int(v) for v in size_str.split("x"))
    image = image.resize(target, Image.LANCZOS)
    editable = mask.resize(target, Image.NEAREST)

    alpha_mask = Image.new("RGBA", target, (0, 0, 0, 255))
    alpha_mask.putalpha(ImageChops.invert(editable))  # editable -> alpha 0

    image_png, mask_png = io.BytesIO(), io.BytesIO()
    image.save(image_png, format="PNG")
    alpha_mask.save(mask_png, format="PNG")
    return image_png.getvalue(), mask_png.getvalue(), size_str


def composite(original_bytes: bytes, generated_bytes: bytes, mask: Image.Image) -> bytes:
    """The final image, at the original's size: the model's frame, with the
    original photo's own pixels restored wherever the two already agree.

    Root cause of every ghost/seam found live (2026-11-11: a sofa on a sofa,
    half a bookshelf, a sofa back overlaid by the original stairs, then a
    door with two handles): the mask is only a hint. The model redraws the
    whole frame and moves things slightly (that door came back 20px
    narrower), so pasting the original over ANY region the model drew
    differently puts two versions of one object side by side. Original
    pixels therefore go back only where the model's frame already matches
    them: unchanged walls, windows and floor get the photo's real texture
    and light, and nothing can be duplicated. The mask only marks where the
    model was asked not to change anything, used to match its colour cast
    to the photo's first so more of the photo can be restored seamlessly."""
    import cv2
    import numpy as np

    original = Image.open(io.BytesIO(original_bytes)).convert("RGB")
    generated = Image.open(io.BytesIO(generated_bytes)).convert("RGB").resize(original.size, Image.LANCZOS)
    w, h = original.size
    o = np.asarray(original, dtype=np.float32)
    g = np.asarray(generated, dtype=np.float32).copy()
    zone = np.asarray(mask.resize(original.size, Image.NEAREST)) > 127

    keep = ~zone
    if keep.sum() > 0.05 * w * h:
        for c in range(3):
            gk, ok = g[..., c][keep], o[..., c][keep]
            scale = float(np.clip(ok.std() / max(gk.std(), 1.0), 0.85, 1.15))
            mean = gk.mean() + float(np.clip(ok.mean() - gk.mean(), -COLOUR_SHIFT_MAX, COLOUR_SHIFT_MAX))
            g[..., c] = (g[..., c] - gk.mean()) * scale + mean
        g = np.clip(g, 0, 255)

    diff = cv2.GaussianBlur(np.abs(g - o).max(axis=2), (5, 5), 0)
    agree = (diff < DIFF_THRESHOLD).astype(np.uint8)
    # Only large agreeing areas are restored: a small agreeing blob inside a
    # redrawn floor or a new cushion would show as a smudge of the old tone.
    count, labels, stats, _ = cv2.connectedComponentsWithStats(agree)
    big = [i for i in range(1, count) if stats[i, cv2.CC_STAT_AREA] >= MIN_RESTORE_SHARE * w * h]
    agree = np.isin(labels, big).astype(np.uint8)
    # Shrink before softening, so the soft edge lies on agreeing pixels only
    # (found live: the feather drew the old clothes' outlines back in).
    radius = max(1.0, max(w, h) * FEATHER_FRACTION)
    k = int(radius * 4) | 1
    agree = cv2.erode(agree, np.ones((k, k), np.uint8))
    soft = Image.fromarray(agree * 255).filter(ImageFilter.GaussianBlur(radius))
    out = Image.composite(original, Image.fromarray(g.astype(np.uint8)), soft)
    buf = io.BytesIO()
    out.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def demo() -> None:
    from dataclasses import dataclass

    @dataclass
    class R:
        class_label: str
        polygon_px: list

    size = (400, 300)
    regions = [
        R("floor", [[0, 200], [400, 200], [400, 300], [0, 300]]),
        R("window", [[150, 120], [250, 120], [250, 190], [150, 190]]),
    ]
    mask = mask_from_regions(size, regions)
    assert mask is not None
    assert mask.getpixel((50, 250)) == 255  # floor: editable
    assert mask.getpixel((50, 150)) == 255  # band above the floor: editable
    assert mask.getpixel((200, 150)) == 0  # window: protected
    assert mask.getpixel((50, 20)) == 0  # top of the wall: protected
    assert mask_from_regions(size, [R("wall", [[0, 0], [400, 0], [400, 300]])]) is None

    @dataclass
    class D:
        confidence: float
        bbox_px: dict

    sofa = D(0.9, {"x": 260, "y": 40, "w": 120, "h": 200})  # its back rises far above the band
    with_sofa = mask_from_regions(size, regions, [sofa])
    assert with_sofa.getpixel((320, 45)) == 255  # the whole sofa is editable, not cut at the band
    assert with_sofa.getpixel((50, 20)) == 0  # wall away from the sofa stays original
    door_regions = regions + [R("door", [[300, 60], [360, 60], [360, 230], [300, 230]])]
    assert mask_from_regions(size, door_regions, [sofa]).getpixel((330, 100)) == 0  # door beats the sofa box
    import numpy as np

    objects = np.zeros((300, 400), dtype=bool)
    objects[60:260, 10:70] = True  # an undetected shelf crossing the band's top
    shelf_mask = mask_from_regions(size, regions, [], objects)
    assert shelf_mask.getpixel((40, 70)) == 255  # the shelf's top is editable too, not cut off
    faint = D(0.1, {"x": 0, "y": 0, "w": 60, "h": 60})
    assert mask_from_regions(size, regions, [faint]).getpixel((20, 20)) == 0  # low confidence ignored

    # The model drew a sofa taller than the zone and nudged a wall's tone:
    # the sofa is whole (never overlaid by the old wall), and the wall where
    # the frames agree is the photo's own pixels, noise and all.
    to_bytes = lambda im: (lambda b: (im.save(b, format="PNG"), b.getvalue())[1])(io.BytesIO())
    room = Image.effect_noise(size, 10).convert("RGB")  # a textured "real" wall
    drawn = Image.new("RGB", size, (128, 128, 128))  # the model's smoother redraw of it
    ImageDraw.Draw(drawn).rectangle([20, 60, 140, 260], fill=(150, 70, 40))  # sofa rises above the zone
    out = Image.open(io.BytesIO(composite(to_bytes(room), to_bytes(drawn), mask))).convert("RGB")
    assert out.getpixel((80, 70))[2] < 90  # sofa back above the zone: generated
    import numpy as np

    wall = lambda im: np.asarray(im.crop((250, 10, 390, 50)), dtype=float)
    # agreeing wall: the photo's own texture, not the model's smooth redraw
    assert np.abs(wall(out) - wall(room)).mean() < np.abs(wall(out) - wall(drawn)).mean() / 2
    assert api_size_for((1600, 1066)) == "1536x1024" and api_size_for((900, 1200)) == "1024x1536"
    print("ok")


if __name__ == "__main__":
    demo()
