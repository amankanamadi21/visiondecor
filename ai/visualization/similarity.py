"""
Post-generation check for the `structure_preserving` claim (decision D003
extension, 2026-10-28). A provider accepting the room photo as an image-edit
input does NOT guarantee its diffusion/generative output actually preserves
the room's geometry — this compares the input and output images so the
"structure preserved" claim is only made when they're actually similar,
rather than taken on faith from the provider's API shape.

ponytail: global single-window SSIM on downscaled grayscale images, not a
windowed/multiscale metric (e.g. skimage's structural_similarity) — cheap,
uses only already-installed opencv/numpy, and good enough to catch "this is
a completely different room." The threshold this score is checked against
(render_service.STRUCTURE_SIMILARITY_THRESHOLD) is a heuristic, not
empirically calibrated against a labeled dataset — upgrade to windowed SSIM
or a learned perceptual metric if that calibration ever matters.
"""
from __future__ import annotations

import cv2
import numpy as np


def structural_similarity(image_a_bytes: bytes, image_b_bytes: bytes, size: int = 256) -> float:
    """Returns a 0..1 global SSIM score between two images (JPEG/PNG bytes),
    computed on grayscale after both are resized to the same `size`x`size`
    square (aspect ratio is not preserved — this measures gross structural
    agreement, not a pixel-accurate comparison). Raises ValueError if either
    image can't be decoded."""
    gray_a = _decode_grayscale(image_a_bytes, size)
    gray_b = _decode_grayscale(image_b_bytes, size)

    c1 = (0.01 * 255) ** 2
    c2 = (0.03 * 255) ** 2
    mu_a, mu_b = gray_a.mean(), gray_b.mean()
    var_a, var_b = gray_a.var(), gray_b.var()
    cov_ab = ((gray_a - mu_a) * (gray_b - mu_b)).mean()

    numerator = (2 * mu_a * mu_b + c1) * (2 * cov_ab + c2)
    denominator = (mu_a**2 + mu_b**2 + c1) * (var_a + var_b + c2)
    return float(np.clip(numerator / denominator, 0.0, 1.0))


def _decode_grayscale(image_bytes: bytes, size: int) -> np.ndarray:
    array = np.frombuffer(image_bytes, dtype=np.uint8)
    image = cv2.imdecode(array, cv2.IMREAD_GRAYSCALE)
    if image is None:
        raise ValueError("Could not decode image for structural similarity")
    return cv2.resize(image, (size, size)).astype(np.float64)


def demo() -> None:
    import io

    from PIL import Image, ImageDraw

    def encode(img: Image.Image) -> bytes:
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    same = Image.new("L", (100, 100), color=120)
    ImageDraw.Draw(same).rectangle([10, 10, 60, 60], fill=220)
    same_bytes = encode(same)
    assert structural_similarity(same_bytes, same_bytes) > 0.99

    other = Image.new("L", (100, 100), color=0)
    ImageDraw.Draw(other).ellipse([70, 70, 95, 95], fill=255)
    assert structural_similarity(same_bytes, encode(other)) < 0.5

    print("ok")


if __name__ == "__main__":
    demo()
