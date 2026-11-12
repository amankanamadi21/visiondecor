"""
ai/room_analysis/condition_check.py — the pixel-space "does this furniture
box overlap a door/window box in the photo" heuristic (2026-11-09). Pure
function tests only; backend/api/design.py's wiring (REAL_DETECTION/
REAL_SEGMENTATION filtering) is covered in tests/test_design.py.
"""
from __future__ import annotations

from ai.room_analysis.condition_check import check_blocking_findings


def _box(x, y, w, h, label="bed", confidence=0.9):
    return {"class_label": label, "confidence": confidence, "bbox": {"x": x, "y": y, "w": w, "h": h}}


def test_flags_a_furniture_item_that_mostly_overlaps_a_window():
    bed = _box(10, 10, 100, 100, label="bed")
    window = _box(20, 20, 200, 200, label="window")  # fully contains the bed's box

    findings = check_blocking_findings([bed], [window])

    assert len(findings) == 1
    assert "bed" in findings[0]["message"]
    assert "window" in findings[0]["message"]
    assert findings[0]["severity"] == "warning"


def test_no_finding_when_boxes_barely_touch():
    bed = _box(0, 0, 100, 100)
    window = _box(95, 95, 100, 100)  # tiny corner overlap, well under the threshold

    assert check_blocking_findings([bed], [window]) == []


def test_no_finding_when_boxes_dont_overlap_at_all():
    bed = _box(0, 0, 50, 50)
    window = _box(1000, 1000, 50, 50)

    assert check_blocking_findings([bed], [window]) == []


def test_ignores_non_blockable_architectural_labels():
    bed = _box(0, 0, 100, 100)
    wall = _box(0, 0, 100, 100, label="wall")  # fully overlapping, but not door/window

    assert check_blocking_findings([bed], [wall]) == []


def test_ignores_low_confidence_detections():
    bed = _box(0, 0, 100, 100, confidence=0.1)
    window = _box(0, 0, 100, 100)

    assert check_blocking_findings([bed], [window]) == []


def test_multiple_findings_for_multiple_overlaps():
    bed = _box(0, 0, 100, 100, label="bed")
    couch = _box(200, 200, 100, 100, label="couch")
    door = _box(0, 0, 100, 100, label="door")
    window = _box(200, 200, 100, 100, label="window")

    findings = check_blocking_findings([bed, couch], [door, window])

    assert len(findings) == 2
