"""
Regression tests for API inputs that used to crash with a 500 or be stored
silently (2026-12-09 backend probe): wrong JSON types, NaN/Infinity,
out-of-range numbers, over-long strings, and unhandled HTTP errors.
"""
from __future__ import annotations

import pytest

from test_design import _attach_fixture, _create_session, _poll_job_to_terminal, _register_and_login, _set_preferences

JSON = {"Content-Type": "application/json"}


def _raw(client, method, url, body, headers=None):
    return getattr(client, method)(url, data=body, headers={**JSON, **(headers or {})})


@pytest.mark.parametrize("body", [
    {"email": 1, "password": "password123", "name": "x"},
    {"email": "a@example.com", "password": 12345678, "name": "x"},
    {"email": "a@example.com", "password": "password123", "name": 5},
    {"email": "a@example.com", "password": "password123", "name": "n" * 121},
    {"email": "a" * 300 + "@example.com", "password": "password123", "name": "x"},
    {"email": "a@example.com", "password": "        ", "name": "x"},
    [1, 2],
])
def test_register_rejects_bad_fields_with_400(client, body):
    resp = client.post("/api/auth/register", json=body)
    assert resp.status_code == 400, resp.json


def test_login_with_non_string_email_or_list_body_is_400_or_401(client):
    assert client.post("/api/auth/login", json={"email": 1, "password": "x"}).status_code == 401
    assert client.post("/api/auth/login", json=[1]).status_code == 400


def test_malformed_json_and_wrong_method_are_json_errors_not_500(client):
    resp = _raw(client, "post", "/api/auth/register", "{bad")
    assert resp.status_code == 400 and resp.json["error"]["code"] == "validation_error"
    resp = client.delete("/api/auth/me")
    assert resp.status_code == 405 and resp.json["error"]["code"] == "method_not_allowed"


def test_session_create_and_patch_reject_bad_types(client, csrf_headers):
    _register_and_login(client)
    h = csrf_headers()
    assert client.post("/api/sessions", json={"room_type": ["bedroom"]}, headers=h).status_code == 400
    assert client.post("/api/sessions", json={"title": "t" * 201}, headers=h).status_code == 400
    assert client.post("/api/sessions", json={"title": 5}, headers=h).status_code == 400
    sid = _create_session(client, csrf_headers)
    url = f"/api/sessions/{sid}"
    for body in ({"budget": True}, {"budget": 1e20}, {"preferred_style": ["Modern"]}, {"currency": "$$$"}):
        assert client.patch(url, json=body, headers=h).status_code == 400, body
    for raw in ('{"budget": NaN}', '{"budget": Infinity}', '{"budget": 1e400}'):
        assert _raw(client, "patch", url, raw, h).status_code == 400, raw
    assert client.get(url).json["session"]["budget"] is None  # nothing slipped through


def test_feedback_rejects_non_string_text_and_bool_rating(client, csrf_headers):
    _register_and_login(client)
    sid = _create_session(client, csrf_headers)
    url = f"/api/sessions/{sid}/feedback"
    assert client.post(url, json={"raw_text": 5}, headers=csrf_headers()).status_code == 400
    assert client.post(url, json={"raw_text": "hello", "rating": True}, headers=csrf_headers()).status_code == 400


def test_home_rejects_huge_budget_list_style_and_bool_session_id(client, csrf_headers):
    _register_and_login(client)
    h = csrf_headers()
    assert client.post("/api/homes", json={"name": "h", "budget": 1e15}, headers=h).status_code == 400
    assert client.post("/api/homes", json={"name": "h", "preferred_style": ["x"]}, headers=h).status_code == 400
    assert _raw(client, "post", "/api/homes", '{"name": "h", "budget": NaN}', h).status_code == 400
    hid = client.post("/api/homes", json={"name": "h"}, headers=h).json["home"]["id"]
    assert client.post(f"/api/homes/{hid}/rooms", json={"session_id": True}, headers=h).status_code == 400


def test_layout_put_rejects_garbage_but_allows_out_of_room_positions(client, app, csrf_headers):
    _register_and_login(client)
    sid = _create_session(client, csrf_headers)
    _attach_fixture(app, sid, "bedroom_small_scandinavian")
    _set_preferences(client, csrf_headers, sid, style="Scandinavian", budget=60000)
    job = _poll_job_to_terminal(client, client.post(f"/api/sessions/{sid}/generate", headers=csrf_headers()).json["job_id"])
    assert job["status"] == "done", job
    layout = client.get(f"/api/sessions/{sid}/layout").json["layout"]
    oid = next(o["id"] for o in layout["objects"] if not o["is_existing"])
    url = f"/api/sessions/{sid}/layouts/{layout['id']}"
    h = csrf_headers()

    for body in ([1], {"objects": "abc"}, {"objects": {"id": oid}}, {"objects": [5]}, {"objects": [{"id": [1]}]},
                 {"objects": [{"id": oid, "x_cm": "abc"}]}, {"objects": [{"id": oid, "x_cm": None}]},
                 {"objects": [{"id": oid, "x_cm": True}]}, {"objects": [{"id": oid, "rotation_deg": "abc"}]},
                 {"objects": [{"id": oid, "rotation_deg": 90.7}]}):
        assert client.put(url, json=body, headers=h).status_code == 400, body
    assert _raw(client, "put", url, '{"objects": [{"id": %d, "x_cm": NaN}]}' % oid, h).status_code == 400

    # A real but out-of-room position is the user's call: stored, and flagged.
    resp = client.put(url, json={"objects": [{"id": oid, "x_cm": -5000, "y_cm": 10}]}, headers=h)
    assert resp.status_code == 200
    assert resp.json["layout"]["constraints_satisfied"]["within_bounds"] is False


def test_second_generate_while_one_is_running_is_409(client, app, csrf_headers):
    """Two concurrent generate jobs both saved the same iteration number."""
    from sqlalchemy.orm import Session

    from backend.db import get_engine
    from backend.models.session import Job, JobStage, JobStatus

    _register_and_login(client)
    sid = _create_session(client, csrf_headers)
    with app.app_context(), Session(get_engine()) as db:
        db.add(Job(session_id=sid, stage=JobStage.GENERATE_DESIGN, status=JobStatus.RUNNING, progress=10))
        db.commit()

    resp = client.post(f"/api/sessions/{sid}/generate", headers=csrf_headers())
    assert resp.status_code == 409
    _set_preferences(client, csrf_headers, sid, budget=60000)
    resp = client.post(f"/api/sessions/{sid}/feedback", json={"raw_text": "make it cheaper"}, headers=csrf_headers())
    assert resp.status_code == 409
    assert client.get(f"/api/sessions/{sid}/feedback").json["feedback"] == []  # nothing saved
    assert client.get(f"/api/sessions/{sid}").json["session"]["budget"] == 60000  # shift not applied


def test_report_pdf_for_a_missing_iteration_is_404(client, csrf_headers):
    _register_and_login(client)
    sid = _create_session(client, csrf_headers)
    assert client.get(f"/api/sessions/{sid}/report.pdf").status_code == 200  # incomplete design: still a report
    assert client.get(f"/api/sessions/{sid}/report.pdf?iteration=99").status_code == 404
