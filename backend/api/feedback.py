"""
Feedback routes (FR-7, decision D024). Submitting feedback: parses the raw
text into structured deltas, applies style/budget shifts directly to the
session, stores the Feedback row (which the next `generate` job reads to
honor keep/remove/crowding — see pipeline_stages.run_generate_design), and
immediately kicks off that regeneration job so the user sees a refined
design without a separate manual step.

This is preference-state updating, not model retraining or fine-tuning
(restates R-11 — brief PART 10's "continuous improvement" is this session-
scoped preference adjustment, never any change to a trained model or its
weights).
"""
from __future__ import annotations

import os

from flask import Blueprint, current_app, g, jsonify, request

from backend.api.sessions import ensure_no_generation_running, get_owned_session
from backend.db import get_session
from backend.errors import validation_error, json_body
from backend.models.feedback import Feedback
from backend.models.recommendation import Recommendation
from backend.models.session import JobStage
from backend.services.feedback_service import _REMOVE_PHRASE, has_changes, parse_feedback
from backend.utils.auth_decorators import login_required

bp = Blueprint("feedback", __name__, url_prefix="/api/sessions")


def _recommendation_items_for_parsing(rec: Recommendation) -> list[dict]:
    return [
        {
            "catalog_item": {
                "id": item.catalog_item.id,
                "name": item.catalog_item.name,
                "category": item.catalog_item.category,
            }
        }
        for item in rec.items
    ]


@bp.post("/<int:session_id>/feedback")
@login_required
def submit_feedback(session_id: int):
    db = get_session()
    design_session = get_owned_session(db, session_id, g.user.id)

    data = json_body()
    raw_text = data.get("raw_text")
    raw_text = raw_text.strip() if isinstance(raw_text, str) else ""
    rating = data.get("rating")
    if not raw_text:
        raise validation_error("Please provide feedback text.", {"field": "raw_text"})
    if rating is not None and (not isinstance(rating, int) or isinstance(rating, bool) or not (1 <= rating <= 5)):
        raise validation_error("rating must be an integer from 1 to 5.", {"field": "rating"})

    latest_rec = (
        db.query(Recommendation)
        .filter_by(session_id=session_id)
        .order_by(Recommendation.iteration.desc())
        .first()
    )
    current_items = _recommendation_items_for_parsing(latest_rec) if latest_rec else []
    current_budget = float(design_session.budget) if design_session.budget else 0.0

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip() or None
    openai_key = os.environ.get("OPENAI_API_KEY", "").strip() or None
    deltas = parse_feedback(
        raw_text, current_items, current_budget, gemini_api_key=gemini_key, openai_api_key=openai_key
    )

    # Apply session-level shifts immediately (D024) — keep/remove/crowding
    # deltas are applied later, inside the next generate job, since they
    # affect recommendation selection rather than session preferences.
    if deltas.get("style_shift"):
        design_session.preferred_style = deltas["style_shift"]
    if deltas.get("budget_delta") and design_session.budget is not None:
        design_session.budget = max(0.0, float(design_session.budget) + deltas["budget_delta"])

    feedback = Feedback(
        session_id=session_id,
        recommendation_id=latest_rec.id if latest_rec else None,
        raw_text=raw_text,
        structured_deltas=deltas,
        rating=rating,
    )
    db.add(feedback)

    # Chat-style refinement (2026-12-02): a message that asks for no change
    # gets an answer and leaves the design alone, instead of regenerating it.
    if not has_changes(deltas):
        names = {i["catalog_item"]["id"]: i["catalog_item"]["name"] for i in current_items}
        kept = [names[k] for k in deltas.get("keep_item_ids") or [] if k in names]
        # "remove the rug" when the design has no rug: say so, not "couldn't tell".
        absent = [m.group(1).strip() for m in _REMOVE_PHRASE.finditer(raw_text.lower())]
        feedback.reply = (
            f"Sure, the {', '.join(kept)} stays. Nothing else changed."
            if kept else
            f"There's no {absent[0]} in this design, so nothing changed."
            if absent else
            "I couldn't tell what to change. Try something like \"add a TV\", \"remove the lamp\", "
            "\"make it cheaper\" or \"paint the walls sage green\"."
        )
        db.commit()
        return jsonify({"feedback": _feedback_dict(feedback), "job_id": None}), 200

    ensure_no_generation_running(db, session_id)  # before commit: nothing is saved on a 409
    db.commit()
    job_runner = current_app.config["VD_JOB_RUNNER"]
    feedback_id = feedback.id

    def _work(job_id: int, report_progress):
        from backend.db import get_engine
        from backend.services.pipeline_stages import run_generate_design, run_refine_design
        from sqlalchemy.orm import Session as SASession

        factory = lambda: SASession(get_engine())  # noqa: E731
        if latest_rec is None:
            run_generate_design(job_id, report_progress, session_id=session_id, session_factory=factory)
        else:
            run_refine_design(job_id, report_progress, session_id=session_id, feedback_id=feedback_id, session_factory=factory)

    job_id = job_runner.submit(session_id, JobStage.GENERATE_DESIGN, _work)
    return jsonify({"feedback": _feedback_dict(feedback), "job_id": job_id}), 202


def _feedback_dict(f: Feedback) -> dict:
    return {
        "id": f.id,
        "raw_text": f.raw_text,
        "structured_deltas": f.structured_deltas,
        "rating": f.rating,
        "reply": f.reply,
        "created_at": f.created_at.isoformat() if f.created_at else None,
    }


@bp.get("/<int:session_id>/feedback")
@login_required
def list_feedback(session_id: int):
    db = get_session()
    get_owned_session(db, session_id, g.user.id)

    entries = (
        db.query(Feedback)
        .filter_by(session_id=session_id)
        .order_by(Feedback.created_at.desc())
        .all()
    )
    return jsonify(
        {
            "feedback": [
                _feedback_dict(f)
                for f in entries
            ]
        }
    )
