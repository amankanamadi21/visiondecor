"""
Flask application factory (decision D012). Wires together config, database
engine, CORS, error handlers, the background JobRunner, and API blueprints.
"""
from __future__ import annotations

import logging

import math

from flask import Flask
from flask.json.provider import DefaultJSONProvider
from flask_cors import CORS

from backend.config import get_config
from backend.db import init_engine, register_teardown
from backend.errors import register_error_handlers
from backend.services.job_runner import JobRunner


def _finite_float(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):  # 1e400 parses to inf without hitting parse_constant
        raise ValueError(f"non-finite number {text}")
    return value


def _reject_constant(text: str):
    raise ValueError(f"{text} is not valid JSON")


class _FiniteJSONProvider(DefaultJSONProvider):
    """Python's json accepts NaN/Infinity, which then slip past every
    `budget < 0` style check and get stored (and served back as invalid
    JSON). Rejecting them here makes the request body malformed instead."""

    def loads(self, s, **kwargs):
        return super().loads(s, parse_constant=_reject_constant, parse_float=_finite_float, **kwargs)


def create_app(config_override=None) -> Flask:
    logging.basicConfig(level=logging.INFO)
    app = Flask(__name__)
    app.json = _FiniteJSONProvider(app)

    config = config_override or get_config()
    app.config["VD_CONFIG"] = config
    app.config["SECRET_KEY"] = config.SECRET_KEY
    # Refuse oversized bodies before reading them into memory (413, not a 15 MB+ read).
    app.config["MAX_CONTENT_LENGTH"] = (config.MAX_UPLOAD_SIZE_MB + 1) * 1024 * 1024

    if app.config.get("ENV") == "production":
        problems = config.validate_for_production()
        if problems:
            raise RuntimeError(
                "Refusing to start in production with unsafe configuration: " + "; ".join(problems)
            )

    CORS(
        app,
        origins=config.CORS_ALLOWED_ORIGINS,
        supports_credentials=True,  # required so the auth cookie is sent cross-origin (frontend on :5173)
    )

    engine = init_engine(config.DATABASE_URL)
    register_teardown(app)

    def _session_factory():
        from sqlalchemy.orm import Session

        return Session(engine)

    app.config["VD_JOB_RUNNER"] = JobRunner(_session_factory, max_workers=config.JOB_RUNNER_MAX_WORKERS)

    register_error_handlers(app)

    from backend.api.auth import bp as auth_bp
    from backend.api.design import bp as design_bp
    from backend.api.feedback import bp as feedback_bp
    from backend.api.homes import bp as homes_bp
    from backend.api.jobs import bp as jobs_bp
    from backend.api.sessions import bp as sessions_bp
    from backend.api.uploads import bp as uploads_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(sessions_bp)
    app.register_blueprint(uploads_bp)
    app.register_blueprint(jobs_bp)
    app.register_blueprint(design_bp)
    app.register_blueprint(feedback_bp)
    app.register_blueprint(homes_bp)

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    return app
