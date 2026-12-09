"""
Design session routes — FR-1/FR-8 (a session groups one room's images,
analyses, recommendations, layouts and feedback under one user).

Per-user authorization is enforced explicitly here (`_get_owned_session`)
rather than relying on `login_required` alone: being logged in proves *who*
you are, not that you may access a specific session id — a second user must
never be able to fetch the first user's session by guessing its id.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

from flask import Blueprint, g, jsonify, request

from backend.db import get_session
from backend.errors import conflict, not_found, validation_error, json_body
from backend.models import DesignSession
from backend.models.session import Job, JobStage, JobStatus
from backend.utils.auth_decorators import login_required

bp = Blueprint("sessions", __name__, url_prefix="/api/sessions")

ALLOWED_ROOM_TYPES = {"living_room", "bedroom", "office", "study_room", "other"}
# FR-3 style categories, exactly as named in the report.
ALLOWED_STYLES = {"Modern", "Minimalist", "Contemporary", "Traditional", "Industrial", "Scandinavian"}
# ai.recommendation.needs.ALL_CATEGORIES_PRIORITY's own vocabulary — kept as
# a plain literal here (not imported) so this route never depends on the
# recommendation engine module just to validate a string.
ALLOWED_CATEGORIES = {"sofa", "bed", "table", "chair", "cabinet", "shelf", "lighting", "rug", "curtain", "decor"}


def _session_dict(s: DesignSession) -> dict:
    return {
        "id": s.id,
        "room_type": s.room_type,
        "title": s.title,
        "status": s.status.value,
        "preferred_style": s.preferred_style,
        "preferred_colors": s.preferred_colors,
        "budget": float(s.budget) if s.budget is not None else None,
        "currency": s.currency,
        "keep_categories": s.keep_categories,
        "replace_categories": s.replace_categories,
        "reduce_crowding": s.reduce_crowding,
        "home_id": s.home_id,
        "created_at": s.created_at.isoformat(),
        "updated_at": s.updated_at.isoformat(),
    }


def _validate_category_list(value, field: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(c, str) for c in value):
        raise validation_error(f"{field} must be a list of strings.", {"field": field})
    invalid = [c for c in value if c not in ALLOWED_CATEGORIES]
    if invalid:
        raise validation_error(
            f"{field} contains unknown categories {invalid} — must be one of {sorted(ALLOWED_CATEGORIES)}.",
            {"field": field},
        )
    return value


MAX_BUDGET = 10**10  # budget columns are Numeric(12, 2)


def validate_budget(budget):
    """None, or a non-negative number the budget columns can store. bool is
    an int subclass, so it's excluded explicitly; NaN/Infinity never reach
    here (rejected at JSON parse, see backend/app.py)."""
    if budget is not None and (
        not isinstance(budget, (int, float)) or isinstance(budget, bool) or not 0 <= budget < MAX_BUDGET
    ):
        raise validation_error("budget must be a non-negative number below 10,000,000,000.", {"field": "budget"})
    return budget


def get_owned_session(db, session_id: int, user_id: int) -> DesignSession:
    """Fetch a DesignSession, raising 404 (not 403) if it doesn't belong to
    this user — this avoids confirming to an attacker that the id exists."""
    design_session = db.get(DesignSession, session_id)
    if design_session is None or design_session.user_id != user_id:
        raise not_found("Design session not found.")
    return design_session


def ensure_no_generation_running(db, session_id: int) -> None:
    """Two generate jobs at once both read the same iteration count and save
    duplicate iteration numbers, so a second one is refused while one runs."""
    # ponytail: jobs older than 10 min are ignored so one orphaned by a server
    # restart (left RUNNING forever) can't lock the design; a DB unique
    # constraint on (session_id, iteration) would also close the check-then-submit race.
    busy = db.query(Job).filter(
        Job.session_id == session_id,
        Job.stage == JobStage.GENERATE_DESIGN,
        Job.status.in_((JobStatus.QUEUED, JobStatus.RUNNING)),
        Job.created_at > datetime.now(timezone.utc) - timedelta(minutes=10),
    ).first()
    if busy is not None:
        raise conflict("This design is already being generated. Please wait for it to finish.", {"job_id": busy.id})


@bp.post("")
@login_required
def create_session():
    data = json_body()
    room_type = data.get("room_type")
    if room_type is not None and (not isinstance(room_type, str) or room_type not in ALLOWED_ROOM_TYPES):
        raise validation_error(
            f"room_type must be one of {sorted(ALLOWED_ROOM_TYPES)}.", {"field": "room_type"}
        )
    title = data.get("title")
    if title is not None and (not isinstance(title, str) or len(title) > 200):
        raise validation_error("title must be text of at most 200 characters.", {"field": "title"})

    db = get_session()
    design_session = DesignSession(
        user_id=g.user.id, room_type=room_type, title=title
    )
    db.add(design_session)
    db.commit()
    return jsonify({"session": _session_dict(design_session)}), 201


@bp.get("")
@login_required
def list_sessions():
    db = get_session()
    sessions = (
        db.query(DesignSession)
        .filter_by(user_id=g.user.id)
        .order_by(DesignSession.updated_at.desc())
        .all()
    )
    return jsonify({"sessions": [_session_dict(s) for s in sessions]})


@bp.get("/<int:session_id>")
@login_required
def get_session_detail(session_id: int):
    db = get_session()
    design_session = get_owned_session(db, session_id, g.user.id)
    return jsonify({"session": _session_dict(design_session)})


@bp.patch("/<int:session_id>")
@login_required
def update_session_preferences(session_id: int):
    """FR-1/FR-4: set this design's preferred style, colors, and budget
    (decision D019 — a single total budget; see PLAN.md). Distinct from
    UserPreference, which only stores remembered defaults across designs."""
    db = get_session()
    design_session = get_owned_session(db, session_id, g.user.id)
    data = json_body()

    if "preferred_style" in data:
        style = data["preferred_style"]
        if style is not None and (not isinstance(style, str) or style not in ALLOWED_STYLES):
            raise validation_error(f"preferred_style must be one of {sorted(ALLOWED_STYLES)}.", {"field": "preferred_style"})
        design_session.preferred_style = style

    if "preferred_colors" in data:
        colors = data["preferred_colors"]
        if colors is not None and (not isinstance(colors, list) or not all(isinstance(c, str) for c in colors)):
            raise validation_error("preferred_colors must be a list of strings.", {"field": "preferred_colors"})
        design_session.preferred_colors = colors

    if "budget" in data:
        design_session.budget = validate_budget(data["budget"])

    if "currency" in data:
        currency = data["currency"]
        if not isinstance(currency, str) or len(currency) != 3 or not currency.isalpha():
            raise validation_error("currency must be a 3-letter code.", {"field": "currency"})
        design_session.currency = currency.upper()

    # Upfront room-customization choices (2026-11-09) — see
    # backend/models/session.py's column docstring and
    # ai/recommendation/scoring.py's user_keep_categories/user_replace_categories.
    if "keep_categories" in data:
        design_session.keep_categories = _validate_category_list(data["keep_categories"], "keep_categories")
    if "replace_categories" in data:
        design_session.replace_categories = _validate_category_list(data["replace_categories"], "replace_categories")
    if "reduce_crowding" in data:
        if not isinstance(data["reduce_crowding"], bool):
            raise validation_error("reduce_crowding must be a boolean.", {"field": "reduce_crowding"})
        design_session.reduce_crowding = data["reduce_crowding"]

    db.commit()
    return jsonify({"session": _session_dict(design_session)})


@bp.delete("/<int:session_id>")
@login_required
def delete_session(session_id: int):
    """2026-09-09: deletes a design permanently. The DB side is a single
    cascading delete (every child table's FK is ondelete=CASCADE from
    design_sessions down through images/analyses/recommendations/layouts/
    visualizations/feedback/jobs) — but that cascade never touches the
    filesystem, so uploaded/processed photos and generated visualization
    images are collected and removed explicitly first, or they'd become
    permanently orphaned disk space with no DB row pointing at them."""
    db = get_session()
    design_session = get_owned_session(db, session_id, g.user.id)

    file_paths: list[str] = []
    for room_image in design_session.images:
        if room_image.original_path and not room_image.original_path.startswith("FIXTURE:"):
            file_paths.append(room_image.original_path)
        if room_image.processed_path:
            file_paths.append(room_image.processed_path)
    for recommendation in design_session.recommendations:
        for layout in recommendation.layouts:
            for visualization in layout.visualizations:
                file_paths.append(visualization.image_path)

    db.delete(design_session)
    db.commit()

    for path in file_paths:
        try:
            os.remove(os.path.abspath(path))
        except OSError:
            pass  # already missing, or a permissions quirk — the DB row is gone either way, don't fail the request over a stray file

    return "", 204
