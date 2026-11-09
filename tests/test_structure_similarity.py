"""ai/visualization/similarity.py — the post-generation check that gates the
`structure_preserving` claim (see render_service.py's docstring for why this
exists: a provider accepting an image-edit input doesn't guarantee its output
actually preserves the room's structure)."""
from __future__ import annotations

import io

from PIL import Image, ImageDraw

from ai.visualization.similarity import structural_similarity


def _encode(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_identical_images_score_near_one():
    img = Image.new("L", (100, 100), color=120)
    ImageDraw.Draw(img).rectangle([10, 10, 60, 60], fill=220)
    b = _encode(img)
    assert structural_similarity(b, b) > 0.99


def test_very_different_images_score_low():
    a = Image.new("L", (100, 100), color=0)
    ImageDraw.Draw(a).rectangle([0, 0, 50, 100], fill=255)
    b = Image.new("L", (100, 100), color=0)
    ImageDraw.Draw(b).ellipse([70, 70, 95, 95], fill=255)
    assert structural_similarity(_encode(a), _encode(b)) < 0.5


def test_raises_on_undecodable_bytes():
    import pytest

    with pytest.raises(ValueError):
        structural_similarity(b"not an image", b"also not an image")
