"""
Registry of pipeline-stage implementations run by JobRunner.

Batch 1 implemented `preprocess`. Batch 2 adds `generate_design`, which runs
the recommendation engine (ai/recommendation) and layout optimiser
(ai/layout_optimization) against whatever RoomAnalysis/StylePrediction rows
already exist for a session — real ones from a future CV pipeline, or
dev-only fixture rows from scripts/seed_fixture_analysis.py (decision
D018). This function does not know or care which; it only requires the
rows to exist, and raises a clear, specific PipelineStageError if they
don't — it never silently substitutes fixture data (see PLAN.md D018
guardrail).

Batch ④ adds `run_style_recognition_for_upload`: for a genuine (non-sample)
uploaded photo, runs the REAL CLIP-RN50 zero-shot classifier (D005) and
persists a real StylePrediction — attached to a minimal RoomAnalysis "shell"
with dimensions explicitly NULL (`scale_source=UNKNOWN`), since detection/
segmentation/dimension estimation remain deferred (D018/D022, and D004 is
still unresolved). This deliberately does NOT unlock full recommendation
generation for real photos — `run_generate_design` below now raises a
distinct `room_dimensions_missing` error for exactly this case, rather than
crashing on `None * None` or silently guessing a room size.

`room_analysis` (detection/segmentation) and `visualization` remain
deliberate placeholders — there is no fake YOLO detection and no fake
render hiding behind these functions.
"""
from __future__ import annotations

import os
from typing import Callable

from PIL import Image
from sqlalchemy.orm import Session

MAX_DIMENSION_PX = 1600  # long-edge cap; keeps CPU-bound downstream stages fast


class PipelineStageError(Exception):
    """Carries a specific, user-safe error code/message through JobRunner —
    see backend/services/job_runner.py, which uses these instead of its
    generic fallback message when a stage raises this (brief PART 15: every
    failure needs a meaningful message, not a generic 500)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def run_preprocess(job_id: int, report_progress: Callable[[int], None], *, image_path: str, output_path: str) -> None:
    report_progress(10)
    img = Image.open(image_path)
    img.load()
    report_progress(40)

    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")

    width, height = img.size
    longest = max(width, height)
    if longest > MAX_DIMENSION_PX:
        scale = MAX_DIMENSION_PX / longest
        img = img.resize((int(width * scale), int(height * scale)), Image.LANCZOS)
    report_progress(75)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    img.save(output_path, format="JPEG", quality=90)
    report_progress(100)


def run_style_recognition_for_upload(
    job_id: int,
    report_progress: Callable[[int], None],
    *,
    room_image_id: int,
    image_path: str,
    session_factory,
    room_width_cm: float | None = None,
    room_length_cm: float | None = None,
) -> None:
    """D005, wired into the live upload path for a genuine (non-sample)
    photo — see module docstring. Idempotent: does nothing if this
    RoomImage already has an analysis (e.g. a duplicate upload).

    Also runs real furniture detection + architectural segmentation
    (2026-09-08 CV batch) in the same job — kept the original name since this
    is still the one "analyze a genuine upload" job the frontend polls.

    `room_width_cm`/`room_length_cm` resolve D004 (decision log, 2026-09-08):
    when both are given (validated upstream in backend/api/uploads.py), the
    RoomAnalysis is stamped `scale_source=USER_PROVIDED` with real
    dimensions, unlocking full recommendation generation for a real photo —
    not just a style prediction. When absent, dimensions stay NULL and
    `scale_source=UNKNOWN`, exactly as before this decision was made."""
    from ai.room_analysis import detection, segmentation
    from ai.room_analysis.db_adapter import persist_real_cv_detections
    from ai.style_recognition.classifier import classify_style
    from backend.models.room import RoomAnalysis, RoomImage, ScaleSource
    from backend.models.style import StylePrediction

    db: Session = session_factory()
    try:
        room_image = db.get(RoomImage, room_image_id)
        if room_image is None or room_image.analyses:
            report_progress(100)
            return

        report_progress(20)
        image = Image.open(image_path)
        result = classify_style(image)
        report_progress(50)

        has_dimensions = room_width_cm is not None and room_length_cm is not None
        analysis = RoomAnalysis(
            image_id=room_image.id,
            floor_polygon=None,
            free_space_ratio=None,
            room_width_cm=room_width_cm,
            room_length_cm=room_length_cm,
            scale_source=ScaleSource.USER_PROVIDED if has_dimensions else ScaleSource.UNKNOWN,
            model_versions={
                "source": "real_upload", "classifier": result.model_name,
                "detector": detection.MODEL_NAME, "segmenter": segmentation.MODEL_NAME,
            },
        )
        db.add(analysis)
        db.flush()

        db.add(
            StylePrediction(
                analysis_id=analysis.id,
                predicted_style=result.predicted_style,
                confidence=result.confidence,
                alternatives=result.alternatives,
                model_name=result.model_name,
                abstained=result.abstained,
            )
        )
        db.commit()
        report_progress(70)

        # Real furniture detection + architectural segmentation (2026-09-08
        # CV batch, FR-2/R-07) — persisted for display, and reduces
        # free_space_ratio for confidently-detected furniture (see
        # db_adapter.py's persist_real_cv_detections). Runs after the style
        # commit above so a slow/failed CV pass never blocks the style
        # prediction the rest of the UI depends on.
        persist_real_cv_detections(db, analysis, image_path)
        report_progress(100)
    finally:
        db.close()


def recommendation_overrides(db: Session, design_session) -> tuple[dict, str | None]:
    """Everything besides room, style, colours and budget that steers
    generate_recommendation: the latest feedback's deltas and the wizard's
    upfront choices. Shared by real generation and the read-only budget
    variants (backend/api/design.py), so a variant at 1x the budget picks
    what generating would. Returns (kwargs, wall_color)."""
    from backend.models.feedback import Feedback

    # D024 feedback loop: honor deltas from the most recent feedback
    # (if any) — first-iteration generation simply has none.
    latest_feedback = (
        db.query(Feedback)
        .filter_by(session_id=design_session.id)
        .order_by(Feedback.created_at.desc())
        .first()
    )
    deltas = (latest_feedback.structured_deltas if latest_feedback is not None else None) or {}
    drop_categories = 1 if deltas.get("crowding_shift") == "less" else 0
    # Upfront room-customization choices (2026-11-09): reduce_crowding ORs
    # with any later feedback-expressed "less furniture" request — the
    # wizard's upfront preference is a floor, never silently overridden back
    # down by an unrelated feedback round.
    if design_session.reduce_crowding:
        drop_categories = max(drop_categories, 1)
    overrides = {
        "excluded_catalog_ids": deltas.get("remove_item_ids") or [],
        "forced_keep_ids": deltas.get("keep_item_ids") or [],
        "drop_lowest_priority_categories": drop_categories,
        # D024 extension, 2026-10-14: "more furniture" previously parsed fine
        # but had no effect on generation at all.
        "add_extra_categories": 1 if deltas.get("crowding_shift") == "more" else 0,
        # "I need a bed"/"I need storage space" forces the requested category
        # in even if it already exists — see generate_recommendation.
        "forced_categories": deltas.get("requested_categories") or [],
        "user_keep_categories": design_session.keep_categories,
        "user_replace_categories": design_session.replace_categories,
    }
    # wall_color only ever reaches the visualization prompt — there is no
    # "wall" catalog item, so it has no effect on recommendation or layout.
    return overrides, deltas.get("wall_color")


def run_generate_design(job_id: int, report_progress: Callable[[int], None], *, session_id: int, session_factory) -> None:
    from ai.layout_optimization.optimizer import LayoutInfeasibleError, PlacementSpec, optimize_layout
    from ai.recommendation.personalization import update_affinity
    from ai.recommendation.scoring import generate_recommendation
    from ai.room_analysis.db_adapter import latest_primary_analysis, load_room_model_from_db
    from backend.models.layout import Layout, LayoutObject
    from backend.models.recommendation import Recommendation, RecommendationAction, RecommendationItem
    from backend.models.session import DesignSession, SessionStatus

    db: Session = session_factory()
    try:
        design_session = db.get(DesignSession, session_id)
        if design_session is None:
            raise PipelineStageError("session_not_found", "This design session no longer exists.")

        if design_session.budget is None or not design_session.preferred_style:
            raise PipelineStageError(
                "preferences_incomplete",
                "Please set a preferred style and budget for this design before generating recommendations.",
            )

        analysis = latest_primary_analysis(db, session_id)
        if analysis is None:
            raise PipelineStageError(
                "room_analysis_missing",
                "Room analysis is not available yet for this design. Upload a room image and wait for "
                "analysis to complete before generating recommendations.",
            )
        if analysis.room_width_cm is None or analysis.room_length_cm is None:
            # D005/Batch ④: a real (non-sample) uploaded photo gets a genuine
            # style prediction but no known dimensions (D004 remains
            # unresolved — no detection/segmentation/depth estimation yet).
            # Distinct from room_analysis_missing: analysis DOES exist here,
            # it's just incomplete — a different, equally honest failure mode.
            raise PipelineStageError(
                "room_dimensions_missing",
                "This design's room style has been identified, but its physical dimensions are not known "
                "yet, so a layout cannot be generated. Automatic room-dimension detection from a photo is "
                "not yet implemented — try one of the sample rooms to see the full pipeline.",
            )
        report_progress(10)

        loaded = load_room_model_from_db(db, analysis, design_session.room_type or "other")
        overrides, wall_color = recommendation_overrides(db, design_session)

        # Cross-session personalization (2026-10-28) — see
        # ai.recommendation.personalization. One row per user, created on
        # first use; a brand-new user has empty dicts, which score_candidate
        # treats as neutral (0.5), so their first-ever design is unaffected.
        from backend.models.user import UserPreference

        user_pref = db.query(UserPreference).filter_by(user_id=design_session.user_id).first()
        if user_pref is None:
            user_pref = UserPreference(user_id=design_session.user_id, currency=design_session.currency)
            db.add(user_pref)
            db.flush()

        rec_result = generate_recommendation(
            db,
            room=loaded.room,
            detected_style=loaded.predicted_style,
            preferred_style=design_session.preferred_style,
            preferred_colors=design_session.preferred_colors or [],
            budget=float(design_session.budget),
            currency=design_session.currency,
            style_affinity=user_pref.style_affinity,
            category_affinity=user_pref.category_affinity,
            **overrides,
        )
        report_progress(45)

        # A "replace" recommendation's whole point is that the old item goes
        # away — without this, the old existing item would still get placed
        # (loaded.room.existing_furniture, below) right alongside its own
        # replacement, showing both in the layout and the render.
        if rec_result.replaced_existing_labels:
            loaded.room.existing_furniture = [
                f for f in loaded.room.existing_furniture if f.label not in rec_result.replaced_existing_labels
            ]

        prior_iterations = db.query(Recommendation).filter_by(session_id=session_id).count()
        recommendation = Recommendation(
            session_id=session_id,
            iteration=prior_iterations + 1,
            total_cost=rec_result.total_cost,
            budget=rec_result.budget,
            within_budget=rec_result.within_budget,
            palette=rec_result.palette,
        )
        db.add(recommendation)
        db.flush()

        for scored in rec_result.items:
            db.add(
                RecommendationItem(
                    recommendation_id=recommendation.id,
                    catalog_item_id=scored.catalog_item.id,
                    action=RecommendationAction(scored.action),  # "add" | "keep" | "replace"
                    score_breakdown=scored.score_breakdown,
                    rationale=scored.rationale,
                    quantity=1,
                )
            )

        # Update this user's affinity counts from what this iteration
        # genuinely kept/added — never from items that were merely scored
        # but lost, or later removed (see
        # ai.recommendation.personalization.update_affinity's docstring).
        kept_items = [
            (scored.catalog_item.style_tags, scored.category)
            for scored in rec_result.items
            if scored.action in ("add", "keep")
        ]
        user_pref.style_affinity, user_pref.category_affinity = update_affinity(
            user_pref.style_affinity, user_pref.category_affinity, kept_items
        )

        db.commit()
        report_progress(55)

        specs = [
            PlacementSpec(
                label=scored.catalog_item.name, width_cm=scored.catalog_item.width_cm,
                depth_cm=scored.catalog_item.depth_cm, height_cm=scored.catalog_item.height_cm,
                category=scored.category, catalog_item_id=scored.catalog_item.id,
            )
            for scored in rec_result.items
        ]

        try:
            layout_result = optimize_layout(loaded.room, specs)
        except LayoutInfeasibleError as exc:
            raise PipelineStageError("layout_infeasible", str(exc)) from exc
        report_progress(85)

        layout = Layout(
            recommendation_id=recommendation.id,
            layout_score=layout_result.score.total_score,
            score_breakdown=layout_result.score.breakdown,
            constraints_satisfied=layout_result.constraints_satisfied,
            algorithm=layout_result.algorithm,
            iterations=layout_result.iterations_run,
        )
        db.add(layout)
        db.flush()

        for item in loaded.room.existing_furniture:
            db.add(
                LayoutObject(
                    layout_id=layout.id, catalog_item_id=None, label=item.label,
                    x_cm=item.x_cm, y_cm=item.y_cm, width_cm=item.width_cm, depth_cm=item.depth_cm,
                    rotation_deg=item.rotation_deg, is_existing=True,
                )
            )
        for item in layout_result.placed_items:
            db.add(
                LayoutObject(
                    layout_id=layout.id, catalog_item_id=item.catalog_item_id, label=item.label,
                    x_cm=item.x_cm, y_cm=item.y_cm, width_cm=item.width_cm, depth_cm=item.depth_cm,
                    rotation_deg=item.rotation_deg, is_existing=False,
                )
            )

        design_session.status = SessionStatus.READY
        db.commit()
        report_progress(90)

        _attempt_visualization(
            db, layout, analysis, loaded, rec_result, design_session, layout_result, recommendation, wall_color
        )
        report_progress(100)
    finally:
        db.close()


def _build_default_providers_from_env():
    import os

    from ai.visualization.render_service import build_default_providers

    return build_default_providers(
        os.environ.get("GEMINI_API_KEY", "").strip() or None,
        os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip() or None,
        os.environ.get("CLOUDFLARE_API_TOKEN", "").strip() or None,
        os.environ.get("HUGGINGFACE_API_TOKEN", "").strip() or None,
        os.environ.get("OPENAI_API_KEY", "").strip() or None,
    )


def _save_visualization(db, layout_id: int, design_session, result, prompt: str, filename_suffix: str = "") -> None:
    """Shared by both the normal generate pipeline and the manual
    "regenerate" job — writes the rendered image to disk, records it on the
    layout, and updates the lightweight provider-reliability counters
    (ai/visualization/provider_stats.py) whenever the provider actually
    attempted a structure-preserving edit (never for a pure text-to-image
    provider, whose output was never a candidate for that claim at all)."""
    import os

    from ai.visualization.provider_stats import record_attempt
    from backend.models.visualization import Visualization

    generated_dir = os.environ.get("GENERATED_DIR", "./generated")
    image_dir = os.path.join(generated_dir, str(design_session.user_id), str(design_session.id))
    os.makedirs(image_dir, exist_ok=True)
    # Stored as an absolute path — Flask's send_file (backend/api/design.py's
    # get_visualization_image) resolves a relative path against app.root_path
    # (backend/), not this process's cwd (the repo root, per this project's
    # documented run command), which silently 404s whenever they differ.
    image_path = os.path.abspath(os.path.join(image_dir, f"layout_{layout_id}{filename_suffix}.jpg"))
    with open(image_path, "wb") as f:
        f.write(result.image_bytes)

    if result.structure_similarity is not None:
        record_attempt(generated_dir, result.provider_name, result.structure_preserving)

    db.add(
        Visualization(
            # "(masked)" tells the UI the original photo was pasted back
            # outside the edit area (ai/visualization/masking.py).
            layout_id=layout_id, provider=result.provider_name + (" (masked)" if result.masked else ""), image_path=image_path,
            prompt_used=prompt, structure_preserving=result.structure_preserving,
            structure_similarity=result.structure_similarity, cache_hit=result.cache_hit,
        )
    )
    db.commit()


def _previous_iteration_visualization(db, session_id: int, current_iteration: int):
    """The previous iteration's Recommendation + its most recent Visualization
    row, if one was actually produced — None/None for the first iteration,
    or if that attempt never produced an image (every provider was
    unconfigured/failed at the time) or its file has since gone missing.
    Chaining an edit onto a nonexistent image isn't possible, so in either
    case the caller falls back to editing the original photo from scratch."""
    import os

    from backend.models.layout import Layout
    from backend.models.recommendation import Recommendation
    from backend.models.visualization import Visualization

    if current_iteration <= 1:
        return None, None

    previous_recommendation = (
        db.query(Recommendation).filter_by(session_id=session_id, iteration=current_iteration - 1).first()
    )
    if previous_recommendation is None:
        return None, None

    previous_layout = db.query(Layout).filter_by(recommendation_id=previous_recommendation.id).first()
    if previous_layout is None:
        return None, None

    previous_visualization = (
        db.query(Visualization)
        .filter_by(layout_id=previous_layout.id)
        .order_by(Visualization.created_at.desc())
        .first()
    )
    if previous_visualization is None or not os.path.exists(previous_visualization.image_path):
        return None, None

    return previous_recommendation, previous_visualization


def _photo_path_for(analysis) -> str | None:
    """The real photo file an analysis describes. A sample room's labelled
    analysis hangs off a placeholder "FIXTURE:<name>" image record, but its
    photo is the shipped file frontend/public/samples/<name>.jpg (the same one
    the UI shows as "Before"). Bug fixed 2026-11-12: sample rooms were
    silently never rendered, and the page blamed a missing provider."""
    import os

    path = analysis.image.original_path
    if path.startswith("FIXTURE:"):
        from ai.room_analysis.sample_rooms import SAMPLES_DIR

        name = (analysis.model_versions or {}).get("fixture_name")
        path = os.path.join(SAMPLES_DIR, f"{name}.jpg") if name else ""
    return path if path and os.path.exists(path) else None


def _first_render_prompt(db, design_session, recommendation, layout, analysis) -> str:
    """The edit prompt for a design that has no image yet, rebuilt from what
    was saved: the layout's placed objects, and for a "replace" item the
    existing pieces of its category it replaces."""
    from ai.room_analysis.db_adapter import load_room_model_from_db
    from ai.visualization.prompt_builder import build_edit_prompt

    room = load_room_model_from_db(db, analysis, design_session.room_type or "other").room
    replaces = {
        item.catalog_item_id: [f.label for f in room.existing_furniture if f.category == item.catalog_item.category]
        for item in recommendation.items if item.action.value == "replace"
    }
    return build_edit_prompt(
        room, list(layout.objects), style=design_session.preferred_style, palette=recommendation.palette,
        replaces_by_catalog_id=replaces,
    )


def _edit_mask_for(photo_bytes: bytes):
    """The floor-zone mask for masked editing (ai/visualization/masking.py),
    or None when no floor is found or segmentation fails: rendering then
    falls back to a whole-image edit, labelled honestly as before."""
    import logging

    from ai.visualization.masking import build_edit_mask

    try:
        return build_edit_mask(photo_bytes)
    except Exception:  # noqa: BLE001 — a missing mask must never fail the design
        logging.getLogger("visiondecor.visualization").exception("Could not build an edit mask")
        return None


def _attempt_visualization(
    db, layout, analysis, loaded, rec_result, design_session, layout_result, recommendation, wall_color: str | None = None
) -> None:
    """Best-effort — a missing/failed provider is a normal, expected state
    (no GEMINI_API_KEY configured is the documented default), not a job
    failure. The floor plan (always available, computed on demand by the
    layout API) is what guarantees a visual result regardless of what
    happens here."""
    import os

    from ai.visualization.cache import RenderCache
    from ai.visualization.prompt_builder import build_edit_prompt, build_refinement_prompt
    from ai.visualization.provider_stats import order_by_reliability
    from ai.visualization.render_service import render_with_fallback

    original_path = _photo_path_for(analysis)
    if original_path is None:
        return  # no photo file to edit (e.g. a dev-script fixture without a shipped image)

    providers = _build_default_providers_from_env()
    if not providers:
        return  # no provider configured — expected default state, not an error

    generated_dir = os.environ.get("GENERATED_DIR", "./generated")
    providers = order_by_reliability(providers, generated_dir)

    all_items = [*loaded.room.existing_furniture, *layout_result.placed_items]
    replaces_by_catalog_id = {
        scored.catalog_item.id: scored.replaces_labels for scored in rec_result.items if scored.action == "replace"
    }

    # Chain onto the previous iteration's actual generated image rather than
    # re-editing the original photo every time (2026-10-28 — a user reported
    # every feedback round produced a completely unrelated-looking room,
    # because each iteration re-described and re-edited the UNTOUCHED
    # original photo from scratch instead of building on the last edit).
    previous_recommendation, previous_visualization = _previous_iteration_visualization(
        db, design_session.id, recommendation.iteration
    )
    if previous_visualization is not None:
        previous_catalog_item_ids = {item.catalog_item_id for item in previous_recommendation.items}
        current_catalog_item_ids = {scored.catalog_item.id for scored in rec_result.items}
        removed_labels = [
            item.catalog_item.name
            for item in previous_recommendation.items
            if item.catalog_item_id not in current_catalog_item_ids
        ]
        prompt = build_refinement_prompt(
            loaded.room, all_items, previous_catalog_item_ids, removed_labels,
            style=design_session.preferred_style, palette=rec_result.palette,
            replaces_by_catalog_id=replaces_by_catalog_id, wall_color=wall_color,
        )
        base_image_path = previous_visualization.image_path
    else:
        prompt = build_edit_prompt(
            loaded.room, all_items, style=design_session.preferred_style, palette=rec_result.palette,
            replaces_by_catalog_id=replaces_by_catalog_id, wall_color=wall_color,
        )
        base_image_path = original_path

    with open(base_image_path, "rb") as f:
        room_photo_bytes = f.read()

    cache = RenderCache(os.path.join(generated_dir, "render_cache"))
    result = render_with_fallback(room_photo_bytes, prompt, providers, cache, edit_mask=_edit_mask_for(room_photo_bytes))
    if result is None:
        return  # every configured provider failed — logged in render_service, not fatal here

    _save_visualization(db, layout.id, design_session, result, prompt)


def run_regenerate_visualization(job_id: int, report_progress: Callable[[int], None], *, session_id: int, session_factory) -> None:
    """A manual "I don't like this image, try again" request — distinct from
    feedback (which may also change recommendations/layout). Re-renders from
    the ORIGINAL photo using the exact prompt that produced the current
    visualization, bypassing the render cache so a provider is actually
    called again rather than handing back the same cached image. Does not
    touch the recommendation or layout at all."""
    import os
    import time

    from ai.visualization.cache import RenderCache
    from ai.visualization.provider_stats import order_by_reliability
    from ai.visualization.render_service import render_with_fallback
    from backend.models.layout import Layout
    from backend.models.recommendation import Recommendation
    from backend.models.session import DesignSession
    from backend.models.visualization import Visualization

    db: Session = session_factory()
    try:
        design_session = db.get(DesignSession, session_id)
        if design_session is None:
            raise PipelineStageError("session_not_found", "This design session no longer exists.")
        report_progress(10)

        recommendation = (
            db.query(Recommendation).filter_by(session_id=session_id).order_by(Recommendation.iteration.desc()).first()
        )
        if recommendation is None:
            raise PipelineStageError(
                "recommendation_missing", "Generate a design before requesting a new render attempt."
            )
        layout = db.query(Layout).filter_by(recommendation_id=recommendation.id).first()
        if layout is None:
            raise PipelineStageError("layout_missing", "This design has no layout to render yet.")
        previous_visualization = (
            db.query(Visualization).filter_by(layout_id=layout.id).order_by(Visualization.created_at.desc()).first()
        )
        from ai.room_analysis.db_adapter import latest_primary_analysis

        analysis = latest_primary_analysis(db, session_id)
        original_path = _photo_path_for(analysis) if analysis is not None else None
        if original_path is None:
            raise PipelineStageError(
                "photo_unavailable", "The original room photo is no longer available to render from."
            )
        report_progress(30)

        providers = _build_default_providers_from_env()
        if not providers:
            raise PipelineStageError(
                "no_render_provider", "No image-generation provider is currently configured."
            )
        generated_dir = os.environ.get("GENERATED_DIR", "./generated")
        providers = order_by_reliability(providers, generated_dir)

        with open(original_path, "rb") as f:
            room_photo_bytes = f.read()

        prompt = (
            previous_visualization.prompt_used if previous_visualization is not None
            else _first_render_prompt(db, design_session, recommendation, layout, analysis)
        )
        cache = RenderCache(os.path.join(generated_dir, "render_cache"))
        result = render_with_fallback(
            room_photo_bytes, prompt, providers, cache, bypass_cache=True,
            edit_mask=_edit_mask_for(room_photo_bytes),
        )
        if result is None:
            raise PipelineStageError(
                "render_failed", "Every configured image-generation provider failed. Please try again later."
            )
        report_progress(80)

        # A fresh suffix — unlike a normal iteration (new layout.id each
        # time), a manual retry re-renders the SAME layout, so reusing the
        # un-suffixed filename would silently overwrite the file any earlier
        # Visualization row for this layout still points at.
        _save_visualization(
            db, layout.id, design_session, result, prompt,
            filename_suffix=f"_retry_{int(time.time())}",
        )
        report_progress(100)
    finally:
        db.close()


def _not_yet_implemented(stage_name: str, decision_ref: str):
    def _stage(job_id: int, report_progress: Callable[[int], None], **kwargs):
        raise NotImplementedError(
            f"'{stage_name}' is not implemented yet — it is scheduled for a later build batch "
            f"once {decision_ref} is locked. See PLAN.md decision log."
        )

    return _stage


# Placeholders — intentionally raise rather than fabricate a result.
run_room_analysis = _not_yet_implemented("room_analysis", "D003 (CV strategy, deferred by D018)")
run_style_recognition = _not_yet_implemented("style_recognition", "D005 (locked: CLIP-RN50 zero-shot; wiring deferred by D018)")
run_visualization = _not_yet_implemented("visualization", "D010 (render conditioning, Batch 3)")


def run_refine_design(
    job_id: int, report_progress: Callable[[int], None], *, session_id: int, feedback_id: int, session_factory
) -> None:
    """Chat-style feedback round (2026-12-02): start from the latest iteration
    and change only what the feedback asks for. Products the user didn't
    mention stay, furniture that stays keeps its position, and the picture is
    the previous one edited only where the change is. The outcome is written
    to the Feedback row's `reply`, which the chat shows."""
    import os

    from ai.layout_optimization.incremental import incremental_layout
    from ai.layout_optimization.optimizer import LayoutInfeasibleError, PlacementSpec
    from ai.recommendation.personalization import update_affinity
    from ai.recommendation.refine import PreviousItem, refine_recommendation
    from ai.room_analysis.db_adapter import latest_primary_analysis, load_room_model_from_db
    from ai.room_analysis.room_model import FurnitureItem
    from backend.models.catalog import FurnitureCatalogItem
    from backend.models.feedback import Feedback
    from backend.models.layout import Layout, LayoutObject
    from backend.models.recommendation import Recommendation, RecommendationAction, RecommendationItem
    from backend.models.session import DesignSession, SessionStatus
    from backend.models.user import UserPreference
    from backend.models.visualization import Visualization

    db: Session = session_factory()
    try:
        design_session = db.get(DesignSession, session_id)
        feedback = db.get(Feedback, feedback_id)
        previous = (
            db.query(Recommendation).filter_by(session_id=session_id).order_by(Recommendation.iteration.desc()).first()
        )
        analysis = latest_primary_analysis(db, session_id)
        if design_session is None or feedback is None or previous is None or analysis is None:
            raise PipelineStageError("refine_unavailable", "There is no earlier design to change yet.")
        previous_layout = db.query(Layout).filter_by(recommendation_id=previous.id).first()
        loaded = load_room_model_from_db(db, analysis, design_session.room_type or "other")
        deltas = feedback.structured_deltas or {}
        report_progress(10)

        user_pref = db.query(UserPreference).filter_by(user_id=design_session.user_id).first()
        result = refine_recommendation(
            db, room=loaded.room, room_type=design_session.room_type or "other",
            detected_style=loaded.predicted_style, preferred_style=design_session.preferred_style,
            preferred_colors=design_session.preferred_colors or [], budget=float(design_session.budget),
            currency=design_session.currency,
            previous_items=[
                PreviousItem(i.catalog_item, i.catalog_item.category, i.action.value, i.score_breakdown or {}, i.rationale or "")
                for i in previous.items
            ],
            deltas=deltas,
            style_affinity=user_pref.style_affinity if user_pref else None,
            category_affinity=user_pref.category_affinity if user_pref else None,
        )
        report_progress(30)

        # ---- layout: keep every position that can be kept ----
        def spec(scored) -> PlacementSpec:
            c = scored.catalog_item
            return PlacementSpec(label=c.name, width_cm=c.width_cm, depth_cm=c.depth_cm, height_cm=c.height_cm,
                                 category=scored.category, catalog_item_id=c.id)

        heights = {f.label: f.height_cm for f in loaded.room.existing_furniture}

        def placed(obj, existing: bool) -> FurnitureItem:
            catalog = db.get(FurnitureCatalogItem, obj.catalog_item_id) if obj.catalog_item_id else None
            return FurnitureItem(
                label=obj.label, width_cm=obj.width_cm, depth_cm=obj.depth_cm,
                height_cm=catalog.height_cm if catalog else heights.get(obj.label, 0.0),
                x_cm=obj.x_cm, y_cm=obj.y_cm, rotation_deg=obj.rotation_deg, is_existing=existing,
                catalog_item_id=obj.catalog_item_id, category=catalog.category if catalog else None,
            )

        previous_objects = list(previous_layout.objects) if previous_layout is not None else []
        existing = [placed(o, True) for o in previous_objects if o.is_existing]
        by_id = {o.catalog_item_id: o for o in previous_objects if not o.is_existing and o.catalog_item_id}
        now_ids = {i.catalog_item.id for i in result.items}
        new_picks = [*result.added, *result.swaps.values()]
        kept = [placed(o, False) for cid, o in by_id.items() if cid in now_ids]
        swaps = [(placed(by_id[old], False), spec(new)) for old, new in result.swaps.items() if old in by_id]
        new_specs = [spec(a) for a in result.added]
        new_specs += [spec(new) for old, new in result.swaps.items() if old not in by_id]
        new_specs += [spec(i) for i in result.items if i.catalog_item.id not in by_id and i not in new_picks]
        if previous_layout is None:
            existing = list(loaded.room.existing_furniture)
        try:
            layout_result = incremental_layout(loaded.room, existing, kept, swaps, new_specs)
        except LayoutInfeasibleError:
            names = ", ".join(s.label for s in new_specs) or "the new piece"
            feedback.reply = f"I couldn't fit {names} anywhere in the free floor space without blocking a door, a window or a walkway, so I left the design as it was."
            db.commit()
            report_progress(100)
            return
        report_progress(55)

        # ---- save the new iteration ----
        recommendation = Recommendation(
            session_id=session_id, iteration=previous.iteration + 1, total_cost=result.total_cost,
            budget=result.budget, within_budget=result.within_budget, palette=result.palette,
        )
        db.add(recommendation)
        db.flush()
        for scored in result.items:
            db.add(RecommendationItem(
                recommendation_id=recommendation.id, catalog_item_id=scored.catalog_item.id,
                action=RecommendationAction(scored.action), score_breakdown=scored.score_breakdown,
                rationale=scored.rationale, quantity=1,
            ))
        if user_pref is not None and new_picks:
            user_pref.style_affinity, user_pref.category_affinity = update_affinity(
                user_pref.style_affinity, user_pref.category_affinity,
                [(p.catalog_item.style_tags, p.category) for p in new_picks],
            )
        layout = Layout(
            recommendation_id=recommendation.id, layout_score=layout_result.score.total_score,
            score_breakdown=layout_result.score.breakdown, constraints_satisfied=layout_result.constraints_satisfied,
            algorithm=layout_result.algorithm, iterations=layout_result.iterations_run,
        )
        db.add(layout)
        db.flush()
        for item in [*existing, *layout_result.placed_items]:
            db.add(LayoutObject(
                layout_id=layout.id, catalog_item_id=item.catalog_item_id, label=item.label,
                x_cm=item.x_cm, y_cm=item.y_cm, width_cm=item.width_cm, depth_cm=item.depth_cm,
                rotation_deg=item.rotation_deg, is_existing=item.is_existing,
            ))
        design_session.status = SessionStatus.READY
        db.commit()
        report_progress(70)

        # ---- picture: edit the previous image only where the change is ----
        previous_viz = (
            db.query(Visualization).filter_by(layout_id=previous_layout.id).order_by(Visualization.created_at.desc()).first()
            if previous_layout is not None else None
        )
        has_previous_image = previous_viz is not None and os.path.exists(previous_viz.image_path)
        picture_changes = (
            result.catalog_changed or result.picture_additions or deltas.get("picture_removals") or deltas.get("wall_color")
        )
        image_note = ""
        if has_previous_image and not picture_changes:
            db.add(Visualization(  # nothing visible changed: reuse the same picture, no new render
                layout_id=layout.id, provider=previous_viz.provider, image_path=previous_viz.image_path,
                prompt_used=previous_viz.prompt_used, structure_preserving=previous_viz.structure_preserving,
                structure_similarity=previous_viz.structure_similarity, cache_hit=True,
            ))
            db.commit()
        elif has_previous_image:
            image_note = _render_change(
                db, layout, design_session, previous_viz.image_path, loaded, result, layout_result, existing, kept, by_id, deltas,
            )
        else:
            _attempt_visualization(db, layout, analysis, loaded, result, design_session, layout_result, recommendation, deltas.get("wall_color"))

        reply = " ".join(result.changes) or "Done."
        if result.catalog_changed or result.picture_additions:
            reply += " Everything else is unchanged."
        if not result.within_budget:
            over = result.total_cost - result.budget
            reply += f" The design is now {design_session.currency} {over:,.0f} over budget."
        feedback.reply = (reply + image_note).strip()
        db.commit()
        report_progress(100)
    finally:
        db.close()


def _render_change(db, layout, design_session, base_path, loaded, result, layout_result, existing, kept, by_id, deltas) -> str:
    """Edit the previous picture for this change only. Returns a note for the
    chat reply when the picture couldn't be updated."""
    import dataclasses
    import logging
    import os

    from ai.visualization.cache import RenderCache
    from ai.visualization.masking import build_change_mask, build_edit_mask
    from ai.visualization.prompt_builder import build_change_prompt
    from ai.visualization.provider_stats import order_by_reliability
    from ai.visualization.render_service import render_with_fallback

    providers = _build_default_providers_from_env()
    if not providers:
        return " (The picture couldn't be updated because no image service is set up; the floor plan shows the change.)"
    generated_dir = os.environ.get("GENERATED_DIR", "./generated")
    providers = order_by_reliability(providers, generated_dir)

    added_ids = {a.catalog_item.id for a in result.added}
    swapped_new_ids = {new.catalog_item.id for new in result.swaps.values()}
    placed_by_id = {p.catalog_item_id: p for p in layout_result.placed_items}
    added_items = [placed_by_id[i] for i in added_ids if i in placed_by_id]
    # Everything already in the picture can anchor "near the ..." descriptions.
    anchors = [*existing, *(dataclasses.replace(k, is_existing=True) for k in kept), *added_items]
    swap_pairs = [
        (by_id[old].label if old in by_id else new.catalog_item.name, placed_by_id[new.catalog_item.id])
        for old, new in result.swaps.items() if new.catalog_item.id in placed_by_id
    ]
    prompt = build_change_prompt(
        loaded.room, anchors,
        removed_labels=[c.name for c in result.removed], swaps=swap_pairs, added_items=added_items,
        picture_additions=result.picture_additions, picture_removals=deltas.get("picture_removals") or [],
        wall_color=deltas.get("wall_color"), style=design_session.preferred_style,
    )
    with open(base_path, "rb") as f:
        base = f.read()
    swapped_categories = [new.category for new in result.swaps.values()]
    try:
        mask = build_change_mask(
            base,
            remove_categories=[c.category for c in result.removed] + swapped_categories,
            remove_phrases=deltas.get("picture_removals") or [],
            add=bool(added_ids or result.picture_additions or (swapped_new_ids - set(placed_by_id))),
            walls=bool(deltas.get("wall_color")),
        ) or build_edit_mask(base)
    except Exception:  # noqa: BLE001 — never fail the round over the mask
        logging.getLogger("visiondecor.visualization").exception("Could not build a change mask")
        mask = None
    cache = RenderCache(os.path.join(generated_dir, "render_cache"))
    rendered = render_with_fallback(base, prompt, providers, cache, edit_mask=mask, keep_outside_mask=mask is not None)
    if rendered is None:
        return " (The picture couldn't be updated right now; the floor plan shows the change.)"
    _save_visualization(db, layout.id, design_session, rendered, prompt)
    if not rendered.masked:
        return " (The image service couldn't edit only the changed area this time, so the picture may differ elsewhere; the floor plan is exact.)"
    return ""
