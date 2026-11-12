"""
Pixel-space room-condition heuristics (2026-11-09) — a real user asked for
feedback like "the bed looks placed wrong" right after upload. The honest
ceiling for that: a single 2D photo gives real furniture/architectural
detections only as PIXEL bounding boxes (ai.room_analysis.detection/
segmentation), never real-world (x, y) positions or depth — so nothing here
can say an item is "N cm from the wall" or genuinely "blocking" anything in
3D. What it CAN honestly say: whether a detected furniture item's box
visibly overlaps a detected door/window's box IN THE PHOTO ITSELF. That's a
real, measurable fact about the photo, worded as a heuristic estimate, never
as a precise real-world measurement (same honesty discipline as
free_space_ratio and every other estimate in this project).

Callers must only pass REAL_DETECTION/REAL_SEGMENTATION-sourced boxes (see
backend/api/design.py) — fixture/sample-room rows use a different,
cm-based bbox schema (wall/position_cm) and would produce nonsense here.
"""
from __future__ import annotations

# Below this confidence, a detection is too uncertain to base a finding on —
# mirrors ai.room_analysis.db_adapter.RESERVATION_CONFIDENCE_THRESHOLD's
# reasoning (not imported directly, to keep this module backend/DB-free).
MIN_CONFIDENCE_FOR_FINDING = 0.35

# Fraction of the furniture item's OWN box that must be covered by a
# door/window box to call it an overlap — a heuristic threshold, not
# empirically calibrated against a labeled dataset (ponytail: raise/lower if
# real uploads show too many/few findings; no calibration data exists yet).
BLOCKING_OVERLAP_RATIO = 0.3

BLOCKABLE_ARCHITECTURAL_LABELS = ("door", "window")


def _bbox_overlap_area(a: dict, b: dict) -> float:
    ax0, ay0 = a["x"], a["y"]
    ax1, ay1 = ax0 + a["w"], ay0 + a["h"]
    bx0, by0 = b["x"], b["y"]
    bx1, by1 = bx0 + b["w"], by0 + b["h"]

    ox0, oy0 = max(ax0, bx0), max(ay0, by0)
    ox1, oy1 = min(ax1, bx1), min(ay1, by1)
    if ox1 <= ox0 or oy1 <= oy0:
        return 0.0
    return (ox1 - ox0) * (oy1 - oy0)


def check_blocking_findings(furniture: list[dict], architectural: list[dict]) -> list[dict]:
    """`furniture`/`architectural` — dicts with `class_label`, `confidence`,
    `bbox` (`{"x", "y", "w", "h"}` pixels), already filtered by the caller to
    REAL_DETECTION/REAL_SEGMENTATION rows only.

    Returns a list of `{"message": str, "severity": "warning"}` dicts — one
    per furniture/architectural pair whose boxes overlap enough in the photo
    to be worth flagging. Never claims a real-world position or an actual
    3D blocking relationship, only what the photo's own pixels show."""
    findings: list[dict] = []
    for item in furniture:
        if item["confidence"] < MIN_CONFIDENCE_FOR_FINDING:
            continue
        item_area = item["bbox"]["w"] * item["bbox"]["h"]
        if item_area <= 0:
            continue
        for region in architectural:
            if region["class_label"] not in BLOCKABLE_ARCHITECTURAL_LABELS:
                continue
            overlap_ratio = _bbox_overlap_area(item["bbox"], region["bbox"]) / item_area
            if overlap_ratio >= BLOCKING_OVERLAP_RATIO:
                findings.append(
                    {
                        "message": (
                            f"The detected {item['class_label']} appears to overlap the "
                            f"{region['class_label']} in the photo — it may be blocking it."
                        ),
                        "severity": "warning",
                    }
                )
    return findings
