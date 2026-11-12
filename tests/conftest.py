"""
Shared pytest fixtures. Uses a real PostgreSQL database (visiondecor_test) —
not SQLite or mocks — so tests exercise the actual pgvector/JSONB/Enum types
the app depends on. The test DB's schema is rebuilt fresh for every test
session and every test runs inside a transaction that is rolled back, so
tests never leak state into each other.
"""
from __future__ import annotations

import os
import shutil
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from backend.app import create_app
from backend.models import Base
from backend.testing import get_test_config

TEST_CONFIG = get_test_config()


def _admin_engine():
    """Engine connected to the default 'postgres' maintenance DB, used only
    to create/drop the visiondecor_test database itself."""
    admin_url = TEST_CONFIG.DATABASE_URL.rsplit("/", 1)[0] + "/postgres"
    return create_engine(admin_url, isolation_level="AUTOCOMMIT")


# Reference/catalog data — seeded once per test session (embedding 40
# principles is real, non-trivial compute; redoing it per-test would make
# the suite unusably slow) and deliberately EXCLUDED from the per-test
# TRUNCATE in _clean_tables below. This is data the app ships with, not
# data a test creates, so it behaves like a fixture of the schema itself.
REFERENCE_TABLES = {"furniture_catalog", "design_principles"}


def _seed_reference_data(engine):
    from ai.recommendation.embeddings import embed_texts
    from ai.recommendation.principles_data import PRINCIPLES
    from backend.models import DesignPrinciple, FurnitureCatalogItem
    from scripts.seed_catalog import CATALOG_BATCHES


    with Session(engine) as db:
        for verified, rows in CATALOG_BATCHES:
            for (name, category, styles, color, price, currency, w, d, h, image_url, product_url) in rows:
                db.add(
                    FurnitureCatalogItem(
                        name=name, category=category, style_tags=styles, color=color,
                        price=price, currency=currency, width_cm=w, depth_cm=d, height_cm=h,
                        image_url=image_url, product_url=product_url, price_verified_at=verified,
                    )
                )

        texts = [f"{p['title']}. {p['body']}" for p in PRINCIPLES]
        vectors = embed_texts(texts)
        for principle, vector in zip(PRINCIPLES, vectors):
            db.add(
                DesignPrinciple(
                    code=principle["code"], category=principle["category"], title=principle["title"],
                    body=principle["body"], applies_to_room_types=principle["applies_to_room_types"],
                    applies_to_styles=principle["applies_to_styles"], source_note=principle["source_note"],
                    embedding=vector.tolist(),
                )
            )
        db.commit()


@pytest.fixture(scope="session", autouse=True)
def _test_database():
    admin_engine = _admin_engine()
    db_name = TEST_CONFIG.DATABASE_URL.rsplit("/", 1)[1]
    with admin_engine.connect() as conn:
        conn.execute(text(f"DROP DATABASE IF EXISTS {db_name}"))
        conn.execute(text(f"CREATE DATABASE {db_name}"))
    admin_engine.dispose()

    engine = create_engine(TEST_CONFIG.DATABASE_URL)
    with engine.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.commit()
    Base.metadata.create_all(engine)
    _seed_reference_data(engine)
    engine.dispose()

    yield

    if os.path.isdir(TEST_CONFIG.UPLOAD_DIR):
        shutil.rmtree(TEST_CONFIG.UPLOAD_DIR)


@pytest.fixture()
def app():
    application = create_app(config_override=TEST_CONFIG)
    application.config["TESTING"] = True
    yield application


# No real render-provider call ever happens as a side effect of the full
# app stack (below) — visualization is exercised honestly only via each
# provider's OWN dedicated, opt-in-gated test file (test_openai_provider.py
# etc.), never via an unrelated integration test. Found live 2026-09-18: a
# recognized sample room still writes a genuine file path on disk (not the
# "FIXTURE:" dev-only marker persist_fixture uses), so without this,
# _attempt_visualization would call real — for OpenAI, PAID — providers on
# every generate/feedback test that uploads a sample room, an unintended
# cost/quota-usage side effect the user explicitly asked to avoid ("usage
# of key is as minimal as possible, and is not overused"). Confirmed via
# the shared render_cache directory picking up new real entries during
# routine test runs.
#
# Patches the FUNCTION, not os.environ — stripping the provider env vars
# was tried first, but `_clean_tables` below is autouse and depends on
# `app`, so pytest silently instantiates `app` for literally every test in
# the suite, including the standalone provider test files that never
# request it and legitimately need their own token to stay real. That made
# their own live tests fail with a KeyError as an unintended side effect of
# this very fix. Patching `build_default_providers` instead only affects
# whoever actually calls it (`_attempt_visualization`) — the standalone
# provider files never do, since they construct their provider classes
# directly.
@pytest.fixture(autouse=True)
def _no_real_render_providers(monkeypatch):
    # Patched at the source module — _attempt_visualization does a LOCAL
    # `from ai.visualization.render_service import build_default_providers`
    # inside its own function body (not a `pipeline_stages.<name>` module
    # attribute lookup), re-importing fresh on every call. Patching
    # `pipeline_stages.build_default_providers` would silently do nothing.
    import ai.visualization.render_service as render_service

    monkeypatch.setattr(render_service, "build_default_providers", lambda *args, **kwargs: [])


# Same class of leak as _no_real_render_providers above, found live
# 2026-10-22: backend/api/feedback.py reads GEMINI_API_KEY/OPENAI_API_KEY
# straight from the real environment on every request, completely
# unprotected by anything in this file — unlike the visualization providers,
# which are only ever constructed via build_default_providers (patched
# above). Every integration test that POSTs to /feedback (e.g.
# test_design_comparison.py's "reduce cost please") was therefore making a
# REAL Gemini call this whole session; it went unnoticed only because
# Gemini's free tier was failing over to the rule-based parser anyway. The
# instant a second, PAID provider (OpenAI) was wired in as the secondary
# fallback, this same leak started making real, billed OpenAI calls during
# routine test runs — caught via a test assertion that depends on the
# rule-based parser's exact deterministic output suddenly not matching.
#
# Fixed the same proven way as the render-provider leak: patch the
# consuming function at its import site, not the environment. Stripping
# GEMINI_API_KEY/OPENAI_API_KEY via os.environ would break the legitimate
# opt-in live tests in test_openai_provider.py/test_visualization.py, which
# read those SAME env vars directly for their own real, intentional calls —
# an autouse env-strip can't tell "the feedback route" apart from "a
# deliberate live provider test". Routing through the real rule-based parser
# (not a stub) preserves every existing test's expectation of its exact
# deterministic behavior.
@pytest.fixture(autouse=True)
def _no_real_feedback_llm_calls(monkeypatch):
    import backend.api.feedback as feedback_api
    from backend.services.feedback_service import _rule_based_parse

    def _rule_based_only(raw_text, current_items, current_budget, gemini_api_key=None, openai_api_key=None):
        return _rule_based_parse(raw_text, current_items, current_budget)

    monkeypatch.setattr(feedback_api, "parse_feedback", _rule_based_only)


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture(autouse=True)
def _clean_tables(app):
    """Truncate every table between tests instead of relying on nested
    transactions — simpler to reason about given the app manages its own
    sessions per-request via Flask's app context.

    IMPORTANT ordering: a test may enqueue a background job (JobRunner,
    Batch 1) and return without waiting for it to finish. If we truncated
    tables while that thread is still writing, the thread's UPDATE could hit
    a row that TRUNCATE ... RESTART IDENTITY just removed (job_id reused by
    the next test), producing sporadic cross-test failures. So we always
    fully drain the current app's JobRunner (blocking until every submitted
    job completes) before truncating anything.
    """
    yield
    app.config["VD_JOB_RUNNER"].shutdown(wait=True)

    from backend.db import get_engine

    engine = get_engine()
    with engine.connect() as conn:
        tables = conn.execute(
            text(
                "SELECT tablename FROM pg_tables WHERE schemaname='public' "
                "AND tablename NOT IN ('alembic_version')"
            )
        ).scalars().all()
        tables = [t for t in tables if t not in REFERENCE_TABLES]
        if tables:
            conn.execute(text(f"TRUNCATE TABLE {', '.join(tables)} RESTART IDENTITY CASCADE"))
            conn.commit()


@pytest.fixture()
def csrf_headers(client):
    """Returns a callable that produces the X-CSRF-Token header from the
    client's current CSRF cookie — mirrors what the real frontend must do
    (double-submit cookie pattern, decision D014). Call it fresh after each
    login/register, since the CSRF token rotates whenever the auth cookie is
    reissued."""

    def _headers():
        cookie = client.get_cookie("vd_csrf_token")
        assert cookie is not None, "CSRF cookie missing — are you logged in?"
        return {"X-CSRF-Token": cookie.value}

    return _headers
