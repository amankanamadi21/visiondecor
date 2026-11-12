"""
Visualization tests (decisions D003/D023). The critical property: the
system must work correctly with NO Gemini key configured (the shipped
default) — the job still completes, recommendation and layout are still
produced, and the layout response honestly reports no visualization rather
than fabricating one or failing the whole design generation.
"""
from __future__ import annotations

import time

from ai.visualization.cache import RenderCache, cache_key
from ai.visualization.providers.base import RenderProvider, RenderUnavailableError
from ai.visualization.render_service import render_with_fallback


def _register_and_login(client, email="alice@example.com", password="hunter2222", name="Alice"):
    client.post("/api/auth/register", json={"email": email, "password": password, "name": name})


def _poll_job_to_terminal(client, job_id, timeout_s=15):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        resp = client.get(f"/api/jobs/{job_id}")
        job = resp.json["job"]
        if job["status"] in ("done", "failed"):
            return job
        time.sleep(0.1)
    raise TimeoutError(f"job {job_id} did not reach a terminal state within {timeout_s}s")


def test_generate_succeeds_with_no_visualization_provider_configured(client, monkeypatch, csrf_headers):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    _register_and_login(client)
    session_resp = client.post("/api/sessions", json={"room_type": "bedroom"}, headers=csrf_headers())
    session_id = session_resp.json["session"]["id"]

    import io

    from PIL import Image

    with open(
        __import__("ai.room_analysis.sample_rooms", fromlist=["SAMPLES_DIR"]).SAMPLES_DIR
        + "/bedroom_small_scandinavian.jpg",
        "rb",
    ) as f:
        sample_bytes = f.read()
    data = {"image": (io.BytesIO(sample_bytes), "sample.jpg", "image/jpeg")}
    upload_resp = client.post(
        f"/api/sessions/{session_id}/image", data=data, content_type="multipart/form-data",
        headers=csrf_headers(),
    )
    _poll_job_to_terminal(client, upload_resp.json["job_id"])

    client.patch(
        f"/api/sessions/{session_id}",
        json={"preferred_style": "Scandinavian", "budget": 60000},
        headers=csrf_headers(),
    )
    gen_resp = client.post(f"/api/sessions/{session_id}/generate", headers=csrf_headers())
    job = _poll_job_to_terminal(client, gen_resp.json["job_id"])
    assert job["status"] == "done", job  # must NOT fail just because no render provider exists

    layout = client.get(f"/api/sessions/{session_id}/layout").json["layout"]
    assert layout["visualization"] is None  # honest — no fabricated image, no fake provider name


class _FakeProvider(RenderProvider):
    name = "fake"
    structure_preserving = True

    def __init__(self, image_bytes: bytes = b"fake-image-bytes", should_fail: bool = False):
        self._image_bytes = image_bytes
        self._should_fail = should_fail
        self.call_count = 0

    def render(self, room_photo_bytes: bytes, prompt: str) -> bytes:
        self.call_count += 1
        if self._should_fail:
            raise RenderUnavailableError("fake failure")
        return self._image_bytes


def test_render_with_fallback_uses_cache_on_second_call(tmp_path):
    provider = _FakeProvider()
    cache = RenderCache(str(tmp_path))

    result1 = render_with_fallback(b"photo-bytes", "a prompt", [provider], cache)
    result2 = render_with_fallback(b"photo-bytes", "a prompt", [provider], cache)

    assert result1.cache_hit is False
    assert result2.cache_hit is True
    assert result1.image_bytes == result2.image_bytes == b"fake-image-bytes"
    assert provider.call_count == 1  # second call must NOT hit the provider again


def test_render_with_fallback_tries_next_provider_on_failure(tmp_path):
    failing = _FakeProvider(should_fail=True)
    working = _FakeProvider(image_bytes=b"second-provider-image")
    cache = RenderCache(str(tmp_path))

    result = render_with_fallback(b"photo", "prompt", [failing, working], cache)

    assert result is not None
    assert result.provider_name == "fake"
    assert result.image_bytes == b"second-provider-image"


def test_render_with_fallback_returns_none_when_all_providers_fail(tmp_path):
    failing = _FakeProvider(should_fail=True)
    cache = RenderCache(str(tmp_path))

    result = render_with_fallback(b"photo", "prompt", [failing], cache)
    assert result is None


def test_render_with_fallback_confirms_structure_preserving_for_a_similar_output(tmp_path):
    """The provider claims editing capability (structure_preserving=True) AND
    the output is actually close to the input — the claim should survive."""
    import io

    from PIL import Image, ImageDraw

    def encode(img: Image.Image) -> bytes:
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    photo = Image.new("L", (256, 256), color=30)
    ImageDraw.Draw(photo).rectangle([40, 40, 200, 200], fill=220)
    photo_bytes = encode(photo)
    edited_bytes = encode(photo)  # same structure — simulates a faithful edit

    provider = _FakeProvider(image_bytes=edited_bytes)
    cache = RenderCache(str(tmp_path))

    result = render_with_fallback(photo_bytes, "prompt", [provider], cache)

    assert result.structure_preserving is True
    assert result.structure_similarity is not None and result.structure_similarity > 0.9


def test_render_with_fallback_rejects_the_claim_for_a_dissimilar_output(tmp_path):
    """The provider CLAIMS editing capability, but what it actually returned
    looks nothing like the input room — this is exactly the bug a user hit
    (completely different generated room, UI still said 'preserved by
    construction'). The claim must be downgraded, not taken on faith."""
    import io

    from PIL import Image, ImageDraw

    def encode(img: Image.Image) -> bytes:
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    photo = Image.new("L", (256, 256), color=30)
    ImageDraw.Draw(photo).rectangle([40, 40, 200, 200], fill=220)
    photo_bytes = encode(photo)

    unrelated = Image.new("L", (256, 256), color=255)
    ImageDraw.Draw(unrelated).ellipse([10, 10, 60, 60], fill=0)
    unrelated_bytes = encode(unrelated)

    provider = _FakeProvider(image_bytes=unrelated_bytes)
    cache = RenderCache(str(tmp_path))

    result = render_with_fallback(photo_bytes, "prompt", [provider], cache)

    assert result.structure_preserving is False
    assert result.structure_similarity is not None  # it WAS checked, just failed


def test_render_with_fallback_prefers_a_failed_edit_over_a_non_editing_fallback(tmp_path):
    """Regression test (2026-10-28) — a real user reported getting a
    Cloudflare (text-to-image, unrelated-room) result despite having
    configured OpenAI (genuine editing). Root cause: once OpenAI's edit
    failed the structure-similarity check, the code fell through to
    Cloudflare and accepted ITS result unconditionally, discarding OpenAI's
    real (if imperfect) edit of the user's actual photo for a guaranteed-
    unrelated one. An editing provider's failed attempt must always beat a
    non-editing provider's "success", since the latter was never a candidate
    for actually depicting the user's room at all."""
    import io

    from PIL import Image, ImageDraw

    def encode(img: Image.Image) -> bytes:
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    photo = Image.new("L", (256, 256), color=30)
    ImageDraw.Draw(photo).rectangle([40, 40, 200, 200], fill=220)
    photo_bytes = encode(photo)

    unrelated = Image.new("L", (256, 256), color=255)
    ImageDraw.Draw(unrelated).ellipse([10, 10, 60, 60], fill=0)
    unrelated_bytes = encode(unrelated)

    class _NonEditingProvider(_FakeProvider):
        name = "cloudflare-like"
        structure_preserving = False

    editing_provider = _FakeProvider(image_bytes=unrelated_bytes)  # structure_preserving=True, fails the check
    non_editing_provider = _NonEditingProvider(image_bytes=b"some-cloudflare-style-image")
    cache = RenderCache(str(tmp_path))

    result = render_with_fallback(photo_bytes, "prompt", [editing_provider, non_editing_provider], cache)

    assert result.provider_name == editing_provider.name
    assert result.image_bytes == unrelated_bytes
    assert result.structure_preserving is False  # honestly reported as failed, but still the edit attempt
    assert non_editing_provider.call_count == 0  # never even called — the editing attempt already wins


def test_render_with_fallback_never_claims_preservation_for_a_non_editing_provider(tmp_path):
    class _TextToImageProvider(_FakeProvider):
        structure_preserving = False

    provider = _TextToImageProvider(image_bytes=b"not-even-a-real-image")
    cache = RenderCache(str(tmp_path))

    result = render_with_fallback(b"photo-bytes", "prompt", [provider], cache)

    assert result.structure_preserving is False
    assert result.structure_similarity is None  # never attempted editing, so never checked


def test_cache_key_differs_by_prompt_and_provider():
    k1 = cache_key(b"photo", "prompt A", "gemini")
    k2 = cache_key(b"photo", "prompt B", "gemini")
    k3 = cache_key(b"photo", "prompt A", "cloudflare")
    assert len({k1, k2, k3}) == 3


def test_visualization_image_endpoint_serves_a_relative_path_correctly(app, client, csrf_headers):
    """Regression test (2026-09-09): GET .../visualization/<id>/image used
    `send_file(visualization.image_path, ...)` directly. Flask's send_file
    resolves a relative path against `app.root_path` (backend/), NOT the
    process's actual working directory (the repo root, per this project's
    documented run command) — silently 404ing whenever they differ. No test
    exercised this endpoint before, and every manual verification this
    session happened to start Flask from backend/ (making root_path == cwd
    by coincidence), so the bug went unnoticed until a user correctly
    followed the README and ran it from the repo root. Writes the image at
    a RELATIVE path (as pre-fix code always did) to prove the read-side fix
    (os.path.abspath in get_visualization_image) handles it regardless of
    cwd, not just newly-written absolute-path rows."""
    import os

    from sqlalchemy.orm import Session

    from backend.db import get_engine
    from backend.models.layout import Layout
    from backend.models.recommendation import Recommendation
    from backend.models.session import DesignSession
    from backend.models.visualization import Visualization

    _register_and_login(client)
    session_resp = client.post("/api/sessions", json={"room_type": "bedroom"}, headers=csrf_headers())
    session_id = session_resp.json["session"]["id"]

    db = Session(get_engine())
    design_session = db.get(DesignSession, session_id)
    recommendation = Recommendation(
        session_id=session_id, iteration=1, total_cost=1000, budget=2000, within_budget=True
    )
    db.add(recommendation)
    db.flush()
    layout = Layout(
        recommendation_id=recommendation.id, layout_score=0.8, score_breakdown={}, constraints_satisfied={},
        algorithm="simulated_annealing", iterations=100,
    )
    db.add(layout)
    db.flush()

    real_image_bytes = b"\xff\xd8\xff\xe0fake-jpeg-bytes-for-this-test"
    # A relative path that does NOT exist under backend/ — proves resolution
    # happens against cwd (repo root), not app.root_path, without touching
    # the real generated/ tree.
    relative_image_path = f"./_test_visualization_tmp/layout_{layout.id}.jpg"
    abs_dir = os.path.dirname(os.path.abspath(relative_image_path))
    os.makedirs(abs_dir, exist_ok=True)
    with open(os.path.abspath(relative_image_path), "wb") as f:
        f.write(real_image_bytes)

    visualization = Visualization(
        layout_id=layout.id, provider="cloudflare", image_path=relative_image_path,
        prompt_used="test prompt", structure_preserving=False,
    )
    db.add(visualization)
    db.commit()
    visualization_id = visualization.id
    db.close()

    try:
        resp = client.get(f"/api/sessions/{session_id}/visualization/{visualization_id}/image")
        assert resp.status_code == 200
        assert resp.data == real_image_bytes
    finally:
        os.remove(os.path.abspath(relative_image_path))
        os.rmdir(abs_dir)


def test_masked_render_restores_the_photo_where_it_agrees_and_never_cuts_new_furniture(tmp_path):
    """2026-11-11: the photo's own pixels come back where the model's frame
    still matches it, and nothing the model drew is overlaid by the original
    (found live: a new sofa's back, taller than the mask, was covered by the
    original stairs and came out ghosted)."""
    import io

    from PIL import Image, ImageDraw

    def encode(img):
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    original = Image.effect_noise((400, 300), 10).convert("RGB")  # a textured real wall
    generated = Image.new("RGB", (400, 300), (128, 128, 128))  # the model's smoother redraw
    ImageDraw.Draw(generated).rectangle([0, 200, 400, 300], fill=(240, 20, 20))  # new floor
    ImageDraw.Draw(generated).rectangle([20, 120, 140, 300], fill=(240, 20, 20))  # sofa back rising above the mask
    generated = generated.resize((1024, 1024))  # a different size, as the API returns
    mask = Image.new("L", (400, 300), 0)
    mask.paste(255, (0, 200, 400, 300))

    provider = _FakeProvider(image_bytes=encode(generated))
    result = render_with_fallback(encode(original), "prompt", [provider], RenderCache(str(tmp_path)), edit_mask=mask)

    out = Image.open(io.BytesIO(result.image_bytes)).convert("RGB")
    assert result.masked and out.size == (400, 300)
    assert out.getpixel((200, 280))[0] > 200  # repainted floor
    assert out.getpixel((80, 130))[0] > 200  # sofa back above the mask: kept, not overlaid
    wall = lambda im: [im.getpixel((x, 40))[0] for x in range(250, 390)]
    assert sum(abs(a - b) for a, b in zip(wall(out), wall(original))) < sum(abs(a - 128) for a in wall(out)) / 2


def test_non_editing_providers_are_never_composited(tmp_path):
    import io

    from PIL import Image

    class _TextToImage(_FakeProvider):
        name = "t2i"
        structure_preserving = False

    other_room = Image.new("RGB", (300, 300), (10, 200, 10))
    buf = io.BytesIO()
    other_room.save(buf, format="PNG")
    mask = Image.new("L", (300, 300), 255)
    provider = _TextToImage(image_bytes=buf.getvalue())
    result = render_with_fallback(b"photo-bytes", "prompt", [provider], RenderCache(str(tmp_path)), edit_mask=mask)
    assert result.image_bytes == buf.getvalue()  # a different room is shown as-is, never a collage
