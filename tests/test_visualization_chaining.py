"""
backend/services/pipeline_stages.py's `_previous_iteration_visualization` —
the lookup that lets a feedback-driven refinement chain its image edit onto
the previous iteration's actual output instead of re-editing the original
photo from scratch every time (2026-10-28; see that function's docstring for
the user-reported bug this fixes).
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from backend.db import get_engine
from backend.models.layout import Layout
from backend.models.recommendation import Recommendation
from backend.models.session import DesignSession
from backend.models.visualization import Visualization
from backend.services.pipeline_stages import _previous_iteration_visualization


def _register_and_login(client, email="alice@example.com", password="hunter2222", name="Alice"):
    client.post("/api/auth/register", json={"email": email, "password": password, "name": name})


def _make_recommendation_and_layout(db, session_id: int, iteration: int):
    recommendation = Recommendation(
        session_id=session_id, iteration=iteration, total_cost=1000, budget=2000, within_budget=True
    )
    db.add(recommendation)
    db.flush()
    layout = Layout(
        recommendation_id=recommendation.id, layout_score=0.8, score_breakdown={}, constraints_satisfied={},
        algorithm="simulated_annealing", iterations=100,
    )
    db.add(layout)
    db.flush()
    return recommendation, layout


def test_returns_none_for_the_first_iteration(client, csrf_headers):
    _register_and_login(client)
    session_resp = client.post("/api/sessions", json={"room_type": "bedroom"}, headers=csrf_headers())
    session_id = session_resp.json["session"]["id"]

    db = Session(get_engine())
    try:
        previous_rec, previous_viz = _previous_iteration_visualization(db, session_id, current_iteration=1)
        assert previous_rec is None
        assert previous_viz is None
    finally:
        db.close()


def test_returns_none_when_previous_iteration_never_produced_an_image(client, csrf_headers):
    _register_and_login(client, email="bob@example.com", name="Bob")
    session_resp = client.post("/api/sessions", json={"room_type": "bedroom"}, headers=csrf_headers())
    session_id = session_resp.json["session"]["id"]

    db = Session(get_engine())
    try:
        _make_recommendation_and_layout(db, session_id, iteration=1)
        db.commit()

        previous_rec, previous_viz = _previous_iteration_visualization(db, session_id, current_iteration=2)
        assert previous_rec is None
        assert previous_viz is None
    finally:
        db.close()


def test_returns_the_previous_visualization_when_its_file_exists(client, csrf_headers, tmp_path):
    _register_and_login(client, email="carol@example.com", name="Carol")
    session_resp = client.post("/api/sessions", json={"room_type": "bedroom"}, headers=csrf_headers())
    session_id = session_resp.json["session"]["id"]

    db = Session(get_engine())
    try:
        recommendation, layout = _make_recommendation_and_layout(db, session_id, iteration=1)

        image_path = str(tmp_path / "layout.jpg")
        with open(image_path, "wb") as f:
            f.write(b"\xff\xd8\xff\xe0fake-jpeg")

        visualization = Visualization(
            layout_id=layout.id, provider="fake", image_path=image_path,
            prompt_used="a test prompt", structure_preserving=True, structure_similarity=0.9,
        )
        db.add(visualization)
        db.commit()

        previous_rec, previous_viz = _previous_iteration_visualization(db, session_id, current_iteration=2)
        assert previous_rec is not None and previous_rec.id == recommendation.id
        assert previous_viz is not None and previous_viz.id == visualization.id
    finally:
        db.close()


def test_returns_none_when_the_previous_images_file_is_missing(client, csrf_headers):
    """The Visualization row still exists, but its file was deleted/moved —
    chaining onto a nonexistent image isn't possible, must fall back."""
    _register_and_login(client, email="dave@example.com", name="Dave")
    session_resp = client.post("/api/sessions", json={"room_type": "bedroom"}, headers=csrf_headers())
    session_id = session_resp.json["session"]["id"]

    db = Session(get_engine())
    try:
        _recommendation, layout = _make_recommendation_and_layout(db, session_id, iteration=1)
        visualization = Visualization(
            layout_id=layout.id, provider="fake", image_path="/nonexistent/path/layout.jpg",
            prompt_used="a test prompt", structure_preserving=True,
        )
        db.add(visualization)
        db.commit()

        previous_rec, previous_viz = _previous_iteration_visualization(db, session_id, current_iteration=2)
        assert previous_rec is None
        assert previous_viz is None
    finally:
        db.close()
