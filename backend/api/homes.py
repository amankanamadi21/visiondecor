"""
Whole-home planning (2026-11-11, user-approved): group designs (rooms) into
a home with one total budget and an optional shared style.

The home budget is split across rooms by FLOOR AREA (the user's choice):
each room's share is its entered width x length over the summed area of the
home's rooms that have dimensions. A room without dimensions gets no share
until it has them; nothing is guessed. The split is shown as a suggestion on
every GET and only written to the rooms' budgets by POST .../split-budget.
"""
from __future__ import annotations

from flask import Blueprint, g, jsonify, request

from backend.api.sessions import ALLOWED_STYLES, _session_dict, get_owned_session
from backend.db import get_session
from backend.errors import not_found, validation_error
from backend.models.home import Home
from backend.models.recommendation import Recommendation
from backend.models.session import DesignSession
from backend.utils.auth_decorators import login_required

bp = Blueprint("homes", __name__, url_prefix="/api/homes")


def _owned_home(db, home_id: int) -> Home:
    home = db.get(Home, home_id)
    if home is None or home.user_id != g.user.id:
        raise not_found("Home not found.")
    return home


def _apply_fields(home: Home, data: dict) -> None:
    if "name" in data:
        name = (data["name"] or "").strip() if isinstance(data["name"], str) else ""
        if not name or len(name) > 200:
            raise validation_error("name is required (at most 200 characters).", {"field": "name"})
        home.name = name
    if "budget" in data:
        budget = data["budget"]
        if budget is not None and (not isinstance(budget, (int, float)) or isinstance(budget, bool) or budget < 0):
            raise validation_error("budget must be a non-negative number.", {"field": "budget"})
        home.budget = budget
    if "preferred_style" in data:
        if data["preferred_style"] is not None and data["preferred_style"] not in ALLOWED_STYLES:
            raise validation_error(f"preferred_style must be one of {sorted(ALLOWED_STYLES)}.", {"field": "preferred_style"})
        home.preferred_style = data["preferred_style"]
    if "preferred_colors" in data:
        colors = data["preferred_colors"]
        if colors is not None and (not isinstance(colors, list) or not all(isinstance(c, str) for c in colors)):
            raise validation_error("preferred_colors must be a list of strings.", {"field": "preferred_colors"})
        home.preferred_colors = colors


def area_split(budget: float | None, areas: dict[int, float | None]) -> dict[int, float | None]:
    """Each room's share of `budget` by floor area (cm^2); None for a room
    without dimensions, or for every room when there's no budget."""
    total = sum(a for a in areas.values() if a)
    if not budget or not total:
        return {room_id: None for room_id in areas}
    return {room_id: round(budget * a / total, 2) if a else None for room_id, a in areas.items()}


def _room_areas(db, rooms) -> dict[int, float | None]:
    from ai.room_analysis.db_adapter import latest_primary_analysis

    areas = {}
    for room in rooms:
        a = latest_primary_analysis(db, room.id)
        areas[room.id] = a.room_width_cm * a.room_length_cm if a and a.room_width_cm and a.room_length_cm else None
    return areas


def _home_dict(db, home: Home) -> dict:
    rooms = sorted(home.rooms, key=lambda r: r.created_at)
    areas = _room_areas(db, rooms)
    split = area_split(float(home.budget) if home.budget is not None else None, areas)
    room_dicts, spend = [], 0.0
    for room in rooms:
        rec = db.query(Recommendation).filter_by(session_id=room.id).order_by(Recommendation.iteration.desc()).first()
        if rec is not None:
            spend += float(rec.total_cost)
        room_dicts.append({
            **_session_dict(room),
            "area_m2": round(areas[room.id] / 10000, 2) if areas[room.id] else None,
            "spend": float(rec.total_cost) if rec else None,
            "suggested_budget": split[room.id],
        })
    return {
        "id": home.id,
        "name": home.name,
        "budget": float(home.budget) if home.budget is not None else None,
        "currency": home.currency,
        "preferred_style": home.preferred_style,
        "preferred_colors": home.preferred_colors,
        "created_at": home.created_at.isoformat(),
        "rooms": room_dicts,
        "total_spend": spend,
    }


@bp.post("")
@login_required
def create_home():
    data = request.get_json(silent=True) or {}
    if "name" not in data:
        raise validation_error("name is required.", {"field": "name"})
    db = get_session()
    home = Home(user_id=g.user.id, name="")
    _apply_fields(home, data)
    db.add(home)
    db.commit()
    return jsonify({"home": _home_dict(db, home)}), 201


@bp.get("")
@login_required
def list_homes():
    db = get_session()
    homes = db.query(Home).filter_by(user_id=g.user.id).order_by(Home.created_at.desc()).all()
    return jsonify({"homes": [_home_dict(db, h) for h in homes]})


@bp.get("/<int:home_id>")
@login_required
def get_home(home_id: int):
    db = get_session()
    return jsonify({"home": _home_dict(db, _owned_home(db, home_id))})


@bp.patch("/<int:home_id>")
@login_required
def update_home(home_id: int):
    db = get_session()
    home = _owned_home(db, home_id)
    _apply_fields(home, request.get_json(silent=True) or {})
    db.commit()
    return jsonify({"home": _home_dict(db, home)})


@bp.delete("/<int:home_id>")
@login_required
def delete_home(home_id: int):
    """Rooms are kept as standalone designs (home_id SET NULL)."""
    db = get_session()
    home = _owned_home(db, home_id)
    for room in home.rooms:
        room.home_id = None
    db.delete(home)
    db.commit()
    return "", 204


@bp.post("/<int:home_id>/rooms")
@login_required
def add_room(home_id: int):
    db = get_session()
    home = _owned_home(db, home_id)
    session_id = (request.get_json(silent=True) or {}).get("session_id")
    if not isinstance(session_id, int):
        raise validation_error("session_id is required.", {"field": "session_id"})
    room = get_owned_session(db, session_id, g.user.id)
    room.home_id = home.id
    db.commit()
    return jsonify({"home": _home_dict(db, home)})


@bp.delete("/<int:home_id>/rooms/<int:session_id>")
@login_required
def remove_room(home_id: int, session_id: int):
    db = get_session()
    home = _owned_home(db, home_id)
    room = get_owned_session(db, session_id, g.user.id)
    if room.home_id != home.id:
        raise not_found("That design is not in this home.")
    room.home_id = None
    db.commit()
    return jsonify({"home": _home_dict(db, home)})


@bp.post("/<int:home_id>/split-budget")
@login_required
def split_budget(home_id: int):
    """Writes the floor-area split into each room's budget. Rooms without
    dimensions keep their budget and are listed as skipped. Takes effect on
    a room's next generation, like any budget change."""
    db = get_session()
    home = _owned_home(db, home_id)
    if home.budget is None:
        raise validation_error("Set a budget for this home first.", {"field": "budget"})
    split = area_split(float(home.budget), _room_areas(db, home.rooms))
    skipped = []
    for room in home.rooms:
        if split[room.id] is None:
            skipped.append(room.id)
        else:
            room.budget = split[room.id]
            room.currency = home.currency
    db.commit()
    return jsonify({"home": _home_dict(db, home), "skipped_room_ids": skipped})


@bp.post("/<int:home_id>/apply-style")
@login_required
def apply_style(home_id: int):
    """Copies the home's style (and colours, if set) to every room. Takes
    effect on each room's next generation."""
    db = get_session()
    home = _owned_home(db, home_id)
    if not home.preferred_style:
        raise validation_error("Set a style for this home first.", {"field": "preferred_style"})
    for room in home.rooms:
        room.preferred_style = home.preferred_style
        if home.preferred_colors is not None:
            room.preferred_colors = home.preferred_colors
    db.commit()
    return jsonify({"home": _home_dict(db, home)})
