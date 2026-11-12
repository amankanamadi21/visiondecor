"""Whole-home planning (2026-11-11): homes group rooms, split one budget by floor area."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ai.room_analysis.db_adapter import persist_fixture
from ai.room_analysis.fixtures import get_fixture
from backend.api.homes import area_split
from backend.db import get_engine


def _login(client, email="home@example.com"):
    client.post("/api/auth/register", json={"email": email, "password": "hunter2222", "name": "H"})


def _room(client, app, csrf_headers, fixture=None, room_type="bedroom"):
    sid = client.post("/api/sessions", json={"room_type": room_type}, headers=csrf_headers()).json["session"]["id"]
    if fixture:
        with app.app_context(), Session(get_engine()) as db:
            persist_fixture(db, sid, get_fixture(fixture))
    return sid


def test_area_split_is_proportional_and_skips_rooms_without_dimensions():
    assert area_split(100000, {1: 30000.0, 2: 10000.0, 3: None}) == {1: 75000.0, 2: 25000.0, 3: None}
    assert area_split(None, {1: 30000.0}) == {1: None}
    assert area_split(50000, {1: None}) == {1: None}


def test_home_groups_rooms_splits_budget_and_applies_style(client, app, csrf_headers):
    _login(client)
    resp = client.post("/api/homes", json={"name": "Flat", "budget": 200000, "preferred_style": "Scandinavian"}, headers=csrf_headers())
    assert resp.status_code == 201
    home_id = resp.json["home"]["id"]
    assert client.post("/api/homes", json={"name": "  "}, headers=csrf_headers()).status_code == 400

    a = _room(client, app, csrf_headers, "bedroom_small_scandinavian")
    b = _room(client, app, csrf_headers, "living_room_modern_cluttered", "living_room")
    c = _room(client, app, csrf_headers)  # no photo yet, so no dimensions
    for sid in (a, b, c):
        assert client.post(f"/api/homes/{home_id}/rooms", json={"session_id": sid}, headers=csrf_headers()).status_code == 200

    home = client.get(f"/api/homes/{home_id}").json["home"]
    rooms = {r["id"]: r for r in home["rooms"]}
    assert rooms[c]["suggested_budget"] is None and rooms[c]["area_m2"] is None
    shares = rooms[a]["suggested_budget"] + rooms[b]["suggested_budget"]
    assert abs(shares - 200000) < 0.05
    assert abs(rooms[a]["suggested_budget"] / rooms[b]["suggested_budget"] - rooms[a]["area_m2"] / rooms[b]["area_m2"]) < 1e-3

    resp = client.post(f"/api/homes/{home_id}/split-budget", headers=csrf_headers())
    assert resp.json["skipped_room_ids"] == [c]
    assert client.get(f"/api/sessions/{a}").json["session"]["budget"] == rooms[a]["suggested_budget"]
    assert client.get(f"/api/sessions/{c}").json["session"]["budget"] is None

    client.post(f"/api/homes/{home_id}/apply-style", headers=csrf_headers())
    assert {client.get(f"/api/sessions/{s}").json["session"]["preferred_style"] for s in (a, b, c)} == {"Scandinavian"}

    client.delete(f"/api/homes/{home_id}/rooms/{c}", headers=csrf_headers())
    assert client.get(f"/api/sessions/{c}").json["session"]["home_id"] is None
    assert client.delete(f"/api/homes/{home_id}", headers=csrf_headers()).status_code == 204
    assert client.get(f"/api/sessions/{a}").status_code == 200  # rooms outlive their home
    assert client.get(f"/api/sessions/{a}").json["session"]["home_id"] is None


def test_homes_are_private(client, app, csrf_headers):
    _login(client, "owner@example.com")
    home_id = client.post("/api/homes", json={"name": "Mine"}, headers=csrf_headers()).json["home"]["id"]
    client.post("/api/auth/logout", headers=csrf_headers())
    _login(client, "other@example.com")
    assert client.get(f"/api/homes/{home_id}").status_code == 404
    assert client.get("/api/homes").json["homes"] == []
    mine = _room(client, app, csrf_headers)
    assert client.post(f"/api/homes/{home_id}/rooms", json={"session_id": mine}, headers=csrf_headers()).status_code == 404
