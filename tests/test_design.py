"""
Design generation API tests (Batch 2): POST /generate, GET /recommendation,
GET /layout, and the honest failure modes (no analysis yet, incomplete
preferences) rather than a silent fallback to fixture data (decision D018
guardrail).
"""
from __future__ import annotations

import time

from sqlalchemy.orm import Session

from ai.room_analysis.db_adapter import persist_fixture
from ai.room_analysis.fixtures import get_fixture
from backend.db import get_engine


def _register_and_login(client, email="alice@example.com", password="hunter2222", name="Alice"):
    client.post("/api/auth/register", json={"email": email, "password": password, "name": name})


def _create_session(client, csrf_headers, room_type="bedroom"):
    resp = client.post("/api/sessions", json={"room_type": room_type}, headers=csrf_headers())
    return resp.json["session"]["id"]


def _set_preferences(client, csrf_headers, session_id, style="Scandinavian", colors=None, budget=60000):
    return client.patch(
        f"/api/sessions/{session_id}",
        json={"preferred_style": style, "preferred_colors": colors or ["white", "natural wood"], "budget": budget},
        headers=csrf_headers(),
    )


def _attach_fixture(app, session_id, fixture_name="bedroom_small_scandinavian"):
    """Test-only equivalent of scripts/seed_fixture_analysis.py — writes
    real RoomAnalysis/DetectedObject/StylePrediction rows for the session."""
    with app.app_context():
        with Session(get_engine()) as db:
            persist_fixture(db, session_id, get_fixture(fixture_name))


def _poll_job_to_terminal(client, job_id, timeout_s=15):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        resp = client.get(f"/api/jobs/{job_id}")
        job = resp.json["job"]
        if job["status"] in ("done", "failed"):
            return job
        time.sleep(0.1)
    raise TimeoutError(f"job {job_id} did not reach a terminal state within {timeout_s}s")


def test_generate_requires_preferences_to_be_set_first(client, app, csrf_headers):
    _register_and_login(client)
    session_id = _create_session(client, csrf_headers)
    _attach_fixture(app, session_id)
    # Deliberately NOT calling _set_preferences.

    resp = client.post(f"/api/sessions/{session_id}/generate", headers=csrf_headers())
    assert resp.status_code == 202
    job = _poll_job_to_terminal(client, resp.json["job_id"])
    assert job["status"] == "failed"
    assert job["error_code"] == "preferences_incomplete"


def test_generate_requires_room_analysis_to_exist(client, app, csrf_headers):
    _register_and_login(client)
    session_id = _create_session(client, csrf_headers)
    _set_preferences(client, csrf_headers, session_id)
    # Deliberately NOT attaching any fixture analysis — this is the D018
    # guardrail: no silent fallback to fixture data in the real pipeline.

    resp = client.post(f"/api/sessions/{session_id}/generate", headers=csrf_headers())
    job = _poll_job_to_terminal(client, resp.json["job_id"])
    assert job["status"] == "failed"
    assert job["error_code"] == "room_analysis_missing"


def test_full_generate_flow_produces_recommendation_and_layout(client, app, csrf_headers):
    _register_and_login(client)
    session_id = _create_session(client, csrf_headers, room_type="bedroom")
    _attach_fixture(app, session_id, "bedroom_small_scandinavian")
    _set_preferences(client, csrf_headers, session_id, style="Scandinavian", budget=60000)

    resp = client.post(f"/api/sessions/{session_id}/generate", headers=csrf_headers())
    assert resp.status_code == 202
    job = _poll_job_to_terminal(client, resp.json["job_id"])
    assert job["status"] == "done", job

    rec_resp = client.get(f"/api/sessions/{session_id}/recommendation")
    assert rec_resp.status_code == 200
    rec = rec_resp.json["recommendation"]
    assert rec["iteration"] == 1
    assert len(rec["items"]) > 0
    for item in rec["items"]:
        # 2026-09-09: catalog is real product data now (was MOCK) — the
        # invariant is still "never hidden", just pointed the other way:
        # every real row must disclose a real product_url + verified date.
        assert item["catalog_item"]["data_source"] == "REAL"
        assert item["catalog_item"]["product_url"]
        assert item["catalog_item"]["price_verified_at"]

    layout_resp = client.get(f"/api/sessions/{session_id}/layout")
    assert layout_resp.status_code == 200
    layout = layout_resp.json["layout"]
    assert all(layout["constraints_satisfied"].values())
    assert len(layout["objects"]) >= len(rec["items"])  # includes existing furniture too
    assert layout["floorplan_svg"].startswith("<svg")
    assert "Old Sofa" not in layout["floorplan_svg"]  # this fixture has no sofa — regression guard
    assert "Platform Bed Frame" in layout["floorplan_svg"] or any(
        i["catalog_item"]["name"] in layout["floorplan_svg"] for i in rec["items"]
    )
    # room geometry (used by the drag-and-drop floor-plan editor to draw
    # walls/door/window at the same scale the server's SVG uses)
    assert layout["room"]["width_cm"] > 0
    assert layout["room"]["length_cm"] > 0
    assert all(o["id"] for o in layout["objects"])


def test_manual_layout_edit_moves_an_item_and_reports_a_real_overlap(client, app, csrf_headers):
    _register_and_login(client)
    session_id = _create_session(client, csrf_headers, room_type="bedroom")
    _attach_fixture(app, session_id, "bedroom_small_scandinavian")
    _set_preferences(client, csrf_headers, session_id, style="Scandinavian", budget=60000)

    resp = client.post(f"/api/sessions/{session_id}/generate", headers=csrf_headers())
    job = _poll_job_to_terminal(client, resp.json["job_id"])
    assert job["status"] == "done", job

    layout = client.get(f"/api/sessions/{session_id}/layout").json["layout"]
    movable = [o for o in layout["objects"] if not o["is_existing"]]
    assert len(movable) >= 1
    target = movable[0]

    # A legitimate move, just relabeled coordinates, must round-trip and
    # still satisfy every constraint — this is the common case.
    moved = client.put(
        f"/api/sessions/{session_id}/layouts/{layout['id']}",
        json={"objects": [{"id": target["id"], "x_cm": target["x_cm"] + 5, "y_cm": target["y_cm"], "rotation_deg": 90}]},
        headers=csrf_headers(),
    )
    assert moved.status_code == 200
    updated = moved.json["layout"]
    moved_obj = next(o for o in updated["objects"] if o["id"] == target["id"])
    assert moved_obj["x_cm"] == target["x_cm"] + 5
    assert moved_obj["rotation_deg"] == 90
    # Regression guard: the PUT response must carry room geometry too, same
    # as the GET — the frontend editor drops back to the static view the
    # instant this is missing from an update response.
    assert updated["room"]["width_cm"] == layout["room"]["width_cm"]

    if len(movable) >= 2:
        # Deliberately stack two items on top of each other — the endpoint
        # must still persist this (it's the user's manual edit, not the
        # optimiser's), but must honestly report the resulting overlap
        # rather than silently reporting everything as fine.
        other = movable[1]
        overlapped = client.put(
            f"/api/sessions/{session_id}/layouts/{layout['id']}",
            json={"objects": [{"id": target["id"], "x_cm": other["x_cm"], "y_cm": other["y_cm"]}]},
            headers=csrf_headers(),
        )
        assert overlapped.status_code == 200
        assert overlapped.json["layout"]["constraints_satisfied"]["no_overlap"] is False


def test_recommendation_not_found_before_generation(client, csrf_headers):
    _register_and_login(client)
    session_id = _create_session(client, csrf_headers)
    resp = client.get(f"/api/sessions/{session_id}/recommendation")
    assert resp.status_code == 404


def test_second_user_cannot_trigger_or_read_first_users_design(client, app, csrf_headers):
    _register_and_login(client, "alice@example.com")
    session_id = _create_session(client, csrf_headers)
    _attach_fixture(app, session_id)
    _set_preferences(client, csrf_headers, session_id)
    client.post("/api/auth/logout")

    _register_and_login(client, "bob@example.com", name="Bob")
    assert client.post(f"/api/sessions/{session_id}/generate", headers=csrf_headers()).status_code == 404
    assert client.get(f"/api/sessions/{session_id}/recommendation").status_code == 404
    assert client.get(f"/api/sessions/{session_id}/layout").status_code == 404


def test_room_condition_summary_bands():
    from backend.api.design import _room_condition_summary

    assert "couldn't" in _room_condition_summary(None, is_sample_room=False).lower()

    crowded = _room_condition_summary(0.15, is_sample_room=False)
    assert "crowded" in crowded.lower() and "15%" in crowded and "estimated" in crowded.lower()

    moderate = _room_condition_summary(0.4, is_sample_room=False)
    assert "40%" in moderate and "estimated" in moderate.lower()

    open_room = _room_condition_summary(0.8, is_sample_room=False)
    assert "80%" in open_room and "estimated" in open_room.lower()

    # A sample room's free_space_ratio is fixture ground truth, not an
    # estimate — worded as a plain fact instead.
    sample = _room_condition_summary(0.8, is_sample_room=True)
    assert "80%" in sample and "estimated" not in sample.lower()


def test_preferences_reject_invalid_style(client, csrf_headers):
    _register_and_login(client)
    session_id = _create_session(client, csrf_headers)
    resp = client.patch(
        f"/api/sessions/{session_id}",
        json={"preferred_style": "Steampunk"},
        headers=csrf_headers(),
    )
    assert resp.status_code == 400


def test_report_pdf_is_a_real_downloadable_file(client, app, csrf_headers):
    _register_and_login(client)
    session_id = _create_session(client, csrf_headers, room_type="bedroom")
    _attach_fixture(app, session_id, "bedroom_small_scandinavian")
    _set_preferences(client, csrf_headers, session_id, style="Scandinavian", budget=60000)

    resp = client.post(f"/api/sessions/{session_id}/generate", headers=csrf_headers())
    job = _poll_job_to_terminal(client, resp.json["job_id"])
    assert job["status"] == "done", job

    report = client.get(f"/api/sessions/{session_id}/report.pdf")
    assert report.status_code == 200
    assert report.content_type == "application/pdf"
    assert report.data.startswith(b"%PDF")
    assert "attachment" in report.headers["Content-Disposition"]


def test_report_pdf_works_before_any_generation(client, csrf_headers):
    # No recommendation yet — must still return a (minimal) real PDF, not error.
    _register_and_login(client)
    session_id = _create_session(client, csrf_headers, room_type="bedroom")
    report = client.get(f"/api/sessions/{session_id}/report.pdf")
    assert report.status_code == 200
    assert report.data.startswith(b"%PDF")


def test_report_pdf_404s_for_another_users_session(client, app, csrf_headers):
    _register_and_login(client, email="owner@example.com")
    session_id = _create_session(client, csrf_headers, room_type="bedroom")
    client.post("/api/auth/logout", headers=csrf_headers())
    _register_and_login(client, email="intruder@example.com")
    assert client.get(f"/api/sessions/{session_id}/report.pdf").status_code == 404


def test_generation_updates_the_users_personalization_affinity(client, app, csrf_headers):
    from backend.models.user import User, UserPreference

    _register_and_login(client, email="affinity@example.com")
    session_id = _create_session(client, csrf_headers, room_type="bedroom")
    _attach_fixture(app, session_id, "bedroom_small_scandinavian")
    _set_preferences(client, csrf_headers, session_id, style="Scandinavian", budget=60000)

    resp = client.post(f"/api/sessions/{session_id}/generate", headers=csrf_headers())
    job = _poll_job_to_terminal(client, resp.json["job_id"])
    assert job["status"] == "done", job

    with app.app_context():
        with Session(get_engine()) as db:
            user = db.query(User).filter_by(email="affinity@example.com").first()
            pref = db.query(UserPreference).filter_by(user_id=user.id).first()
            assert pref is not None
            assert pref.style_affinity.get("Scandinavian", 0) >= 1
            assert sum(pref.category_affinity.values()) >= 1
