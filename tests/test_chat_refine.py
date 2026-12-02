"""Chat-style refinement (2026-12-02): the parser recognises TVs and
picture-only requests, and the final image keeps every pixel outside the
change area."""
import io

from PIL import Image, ImageChops

from ai.visualization.masking import keep_outside
from backend.services.feedback_service import _rule_based_parse, has_changes

ITEMS = [
    {"catalog_item": {"id": 1, "name": "Linen Sofa", "category": "sofa"}},
    {"catalog_item": {"id": 2, "name": "Arc Floor Lamp", "category": "lamp"}},
]


def _parse(text):
    return _rule_based_parse(text, ITEMS, 50000.0)


def test_parser_cases():
    assert _parse("add a television")["requested_categories"] == ["tv"]
    assert _parse("add a tv stand")["requested_categories"] == ["cabinet"]
    d = _parse("keep the sofa but remove the lamp")
    assert (d["keep_item_ids"], d["remove_item_ids"]) == ([1], [2])
    assert _parse("add a fireplace next to the window")["custom_additions"]
    assert _parse("remove the flower pots from behind the bed")["picture_removals"]
    assert not has_changes(_parse("hello there"))
    assert not has_changes(_parse("keep the sofa"))


def _jpeg(color):
    buf = io.BytesIO()
    Image.new("RGB", (200, 100), color).save(buf, format="JPEG", quality=100)
    return buf.getvalue()


def test_keep_outside_leaves_pixels_outside_the_mask_untouched():
    mask = Image.new("L", (200, 100), 0)
    mask.paste(255, (80, 40, 120, 60))
    out = Image.open(io.BytesIO(keep_outside(_jpeg((10, 120, 200)), _jpeg((250, 20, 20)), mask))).convert("RGB")
    assert out.getpixel((100, 50))[0] > 200  # inside: the edit
    far = ImageChops.difference(out.crop((0, 0, 40, 100)), Image.new("RGB", (40, 100), (10, 120, 200)))
    assert max(hi for _, hi in far.getextrema()) <= 4  # outside: the previous image (JPEG noise only)
