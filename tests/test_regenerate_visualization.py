"""
POST /api/sessions/<id>/visualization/regenerate — the manual "I don't like
this image, try again" action (2026-10-28), distinct from feedback: it only
re-rolls the visualization from the original photo, bypassing the render
cache, without touching recommendations or layout.
"""
from __future__ import annotations

import time

from sqlalchemy.orm import Session

from backend.db import get_engine
from backend.models.layout import Layout
from backend.models.recommendation import Recommendation
from backend.models.visualization import Visualization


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


def test_404s_for_a_session_that_does_not_exist(client, csrf_headers):
    _register_and_login(client)
    resp = client.post("/api/sessions/999999/visualization/regenerate", headers=csrf_headers())
    assert resp.status_code == 404


def test_404s_for_another_users_session(client, csrf_headers):
    _register_and_login(client, email="owner@example.com")
    session_resp = client.post("/api/sessions", json={"room_type": "bedroom"}, headers=csrf_headers())
    session_id = session_resp.json["session"]["id"]
    client.post("/api/auth/logout", headers=csrf_headers())

    _register_and_login(client, email="intruder@example.com")
    resp = client.post(f"/api/sessions/{session_id}/visualization/regenerate", headers=csrf_headers())
    assert resp.status_code == 404


def test_fails_honestly_when_no_recommendation_exists_yet(client, csrf_headers):
    _register_and_login(client, email="norec@example.com")
    session_resp = client.post("/api/sessions", json={"room_type": "bedroom"}, headers=csrf_headers())
    session_id = session_resp.json["session"]["id"]

    resp = client.post(f"/api/sessions/{session_id}/visualization/regenerate", headers=csrf_headers())
    assert resp.status_code == 202
    job = _poll_job_to_terminal(client, resp.json["job_id"])
    assert job["status"] == "failed"
    assert job["error_code"] == "recommendation_missing"


def test_a_sample_room_without_an_image_gets_its_first_one_from_the_shipped_photo(client, app, csrf_headers, monkeypatch):
    """Bug fixed 2026-11-12: a sample room's analysis hangs off a placeholder
    "FIXTURE:" image record, so it was never rendered (and the page blamed a
    missing provider), and "try again" refused because no image existed yet.
    The shipped sample photo is now what gets edited, and a retry with no
    previous image creates the first one."""
    from ai.room_analysis.db_adapter import persist_fixture
    from ai.room_analysis.fixtures import get_fixture
    from ai.room_analysis.sample_rooms import SAMPLES_DIR
    import ai.visualization.render_service as render_service
    from ai.visualization.providers.base import RenderProvider

    _register_and_login(client, email="sample@example.com")
    session_id = client.post("/api/sessions", json={"room_type": "bedroom"}, headers=csrf_headers()).json["session"]["id"]
    with Session(get_engine()) as db:
        persist_fixture(db, session_id, get_fixture("bedroom_small_scandinavian"))
    client.patch(f"/api/sessions/{session_id}", json={"preferred_style": "Scandinavian", "budget": 60000}, headers=csrf_headers())
    job = _poll_job_to_terminal(client, client.post(f"/api/sessions/{session_id}/generate", headers=csrf_headers()).json["job_id"])
    assert job["status"] == "done", job
    assert client.get(f"/api/sessions/{session_id}/layout").json["layout"]["visualization"] is None  # no provider in tests

    seen = {}
    sample_photo = open(f"{SAMPLES_DIR}/bedroom_small_scandinavian.jpg", "rb").read()

    class _Echo(RenderProvider):
        name = "echo"
        structure_preserving = True

        def render(self, room_photo_bytes, prompt):
            seen["photo"], seen["prompt"] = room_photo_bytes, prompt
            return room_photo_bytes

    monkeypatch.setattr(render_service, "build_default_providers", lambda *a, **k: [_Echo()])
    resp = client.post(f"/api/sessions/{session_id}/visualization/regenerate", headers=csrf_headers())
    job = _poll_job_to_terminal(client, resp.json["job_id"], timeout_s=120)
    assert job["status"] == "done", job
    assert seen["photo"] == sample_photo
    assert "Scandinavian" in seen["prompt"] and "Add" in seen["prompt"]
    assert client.get(f"/api/sessions/{session_id}/layout").json["layout"]["visualization"] is not None


def test_fails_honestly_when_no_render_provider_is_configured(client, app, monkeypatch, csrf_headers, tmp_path):
    for var in ("GEMINI_API_KEY", "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN", "HUGGINGFACE_API_TOKEN", "OPENAI_API_KEY"):
        monkeypatch.delenv(var, raising=False)

    _register_and_login(client, email="noprovider@example.com")
    session_resp = client.post("/api/sessions", json={"room_type": "bedroom"}, headers=csrf_headers())
    session_id = session_resp.json["session"]["id"]

    photo_path = tmp_path / "room.jpg"
    photo_path.write_bytes(b"\xff\xd8\xff\xe0fake-jpeg")

    db = Session(get_engine())
    try:
        from backend.models.room import RoomAnalysis, RoomImage

        room_image = RoomImage(session_id=session_id, original_path=str(photo_path), file_hash="test-hash")
        db.add(room_image)
        db.flush()
        analysis = RoomAnalysis(
            image_id=room_image.id, floor_polygon=None, free_space_ratio=None,
            room_width_cm=300, room_length_cm=400, model_versions={},
        )
        db.add(analysis)
        db.flush()

        recommendation = Recommendation(
            session_id=session_id, iteration=1, total_cost=1000, budget=2000, within_budget=True
        )
        db.add(recommendation)
        db.flush()
        layout = Layout(
            recommendation_id=recommendation.id, layout_score=0.8, score_breakdown={},
            constraints_satisfied={}, algorithm="simulated_annealing", iterations=100,
        )
        db.add(layout)
        db.flush()
        db.add(
            Visualization(
                layout_id=layout.id, provider="fake", image_path=str(photo_path),
                prompt_used="a test prompt", structure_preserving=True,
            )
        )
        db.commit()
    finally:
        db.close()

    resp = client.post(f"/api/sessions/{session_id}/visualization/regenerate", headers=csrf_headers())
    job = _poll_job_to_terminal(client, resp.json["job_id"])
    assert job["status"] == "failed"
    assert job["error_code"] == "no_render_provider"
