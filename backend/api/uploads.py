"""
Room image upload — FR-2 entry point. Validates the file (magic bytes, size,
corruption), strips EXIF/GPS, dedupes by content hash, stores it under a
per-user path, records a RoomImage row, and enqueues the `preprocess`
background job.

Detection/segmentation as REAL, general-purpose stages are explicitly NOT
triggered here — see backend/services/pipeline_stages.py and decision
D018/D022. If the uploaded image's content hash matches one of the shipped
sample-room images, its corresponding fixture RoomAnalysis is auto-attached
(decision D022) — recognition of a known, fixed set of demo images, not
general room analysis.

Style recognition (D005) IS real and IS triggered here for any genuine,
unrecognized photo — see run_style_recognition_for_upload. Optional
`room_width_cm`/`room_length_cm` form fields (D004, locked 2026-09-08:
user-provided dimensions) let a real photo unlock full recommendation
generation too, not just a style prediction — stamped
`scale_source=USER_PROVIDED`. Without them, dimensions stay unknown and
`run_generate_design` reports that honestly via `room_dimensions_missing`
rather than guessing.
"""
from __future__ import annotations

import os

from flask import Blueprint, current_app, g, jsonify, request

from backend.api.sessions import get_owned_session
from backend.db import get_session
from backend.errors import validation_error
from backend.models.room import RoomImage
from backend.models.session import JobStage
from backend.services.image_validation import validate_and_clean_image
from backend.services.pipeline_stages import run_preprocess, run_style_recognition_for_upload
from backend.utils.auth_decorators import login_required

bp = Blueprint("uploads", __name__, url_prefix="/api/sessions")

MIN_ROOM_DIMENSION_CM = 50.0
MAX_ROOM_DIMENSION_CM = 3000.0


def _parse_optional_room_dimension(form, field_name: str) -> float | None:
    raw = form.get(field_name)
    if raw is None or raw.strip() == "":
        return None
    try:
        value = float(raw)
    except ValueError:
        raise validation_error(f"{field_name} must be a number.", {"field": field_name})
    if not (MIN_ROOM_DIMENSION_CM <= value <= MAX_ROOM_DIMENSION_CM):
        raise validation_error(
            f"{field_name} must be between {MIN_ROOM_DIMENSION_CM:.0f} and {MAX_ROOM_DIMENSION_CM:.0f} cm.",
            {"field": field_name},
        )
    return value


@bp.post("/<int:session_id>/image")
@login_required
def upload_room_image(session_id: int):
    config = current_app.config["VD_CONFIG"]
    db = get_session()
    design_session = get_owned_session(db, session_id, g.user.id)

    if "image" not in request.files:
        raise validation_error("No image file provided.", {"field": "image"})
    file_storage = request.files["image"]
    raw_bytes = file_storage.read()

    validated = validate_and_clean_image(
        raw_bytes, config.MAX_UPLOAD_SIZE_MB, config.ALLOWED_IMAGE_TYPES
    )

    # D004: optional, user-provided room dimensions for a genuine (non-sample)
    # photo. Both-or-neither — a single dimension alone can't be used (D021's
    # space_utilization term needs a real floor area, not a partial guess).
    room_width_cm = _parse_optional_room_dimension(request.form, "room_width_cm")
    room_length_cm = _parse_optional_room_dimension(request.form, "room_length_cm")
    if (room_width_cm is None) != (room_length_cm is None):
        raise validation_error(
            "Provide both room_width_cm and room_length_cm, or neither.", {"field": "room_width_cm"}
        )

    from ai.room_analysis.db_adapter import MAX_EXTRA_VIEWS, is_extra_view
    from ai.room_analysis.sample_rooms import fixture_for_uploaded_hash

    # Multi-photo rooms (2026-11-11): `extra_view=true` adds another angle of
    # the room to the design's main (primary) photo. It is analysed like any
    # upload but only adds evidence (ai/room_analysis/db_adapter.py's
    # summarize_views); dimensions belong to the main photo.
    extra_view = request.form.get("extra_view") == "true"
    fixture_name = fixture_for_uploaded_hash(validated.sha256_hex)
    same_photo = db.query(RoomImage).filter_by(session_id=session_id, file_hash=validated.sha256_hex).first()
    primary_image = None
    if extra_view:
        if room_width_cm is not None:
            raise validation_error("Enter the room's dimensions with the main photo, not an extra one.", {"field": "room_width_cm"})
        if fixture_name is not None:
            raise validation_error("Sample rooms can't be added as extra photos.", {"field": "image"})
        if same_photo is not None:
            raise validation_error("This photo is already part of this design.", {"field": "image"})
        images = db.query(RoomImage).filter_by(session_id=session_id).order_by(RoomImage.created_at.desc()).all()
        primary_image = next((img for img in images if not is_extra_view(img)), None)
        if primary_image is None or primary_image.original_path.startswith("FIXTURE:"):
            raise validation_error("Upload the main room photo first; sample rooms can't take extra photos.", {"field": "image"})
        taken = sum(1 for img in images if is_extra_view(img) and img.quality_flags.get("primary_image_id") == primary_image.id)
        if taken >= MAX_EXTRA_VIEWS:
            raise validation_error(f"A design can have at most {MAX_EXTRA_VIEWS} extra photos.", {"field": "image"})
    elif same_photo is not None and is_extra_view(same_photo):
        raise validation_error("This photo is already added as an extra photo of this design.", {"field": "image"})

    user_dir = os.path.join(config.UPLOAD_DIR, str(g.user.id), str(session_id))
    os.makedirs(user_dir, exist_ok=True)
    # Stored as an absolute path — Flask's send_file (used when serving this
    # back, e.g. get_original_photo) resolves a relative path against
    # app.root_path (backend/), not this process's cwd (the repo root, per
    # this project's documented run command) — the exact bug found and fixed
    # 2026-09-09 for visualization images, applied here from the start.
    original_path = os.path.abspath(os.path.join(user_dir, f"{validated.sha256_hex}.jpg"))
    with open(original_path, "wb") as f:
        f.write(validated.clean_bytes)

    # Dedupe: if this exact (already-cleaned) image was uploaded before for
    # this session, reuse the row instead of creating a duplicate.
    if same_photo is not None:
        room_image = same_photo
    else:
        room_image = RoomImage(
            session_id=session_id,
            original_path=original_path,
            width=validated.width,
            height=validated.height,
            file_hash=validated.sha256_hex,
            quality_flags={"extra_view": True, "primary_image_id": primary_image.id} if extra_view else {},
        )
        db.add(room_image)
        db.commit()

    # D022: recognize a shipped sample-room image and auto-attach its
    # fixture RoomAnalysis — idempotent (skipped if this room_image already
    # has one, e.g. from a prior identical upload for this same session).
    from ai.room_analysis.db_adapter import persist_fixture
    from ai.room_analysis.fixtures import get_fixture

    if fixture_name is not None and not room_image.analyses:
        persist_fixture(db, session_id, get_fixture(fixture_name))

    processed_path = os.path.abspath(os.path.join(user_dir, f"{validated.sha256_hex}_processed.jpg"))

    job_runner = current_app.config["VD_JOB_RUNNER"]

    def _preprocess_work(job_id: int, report_progress):
        run_preprocess(job_id, report_progress, image_path=original_path, output_path=processed_path)
        # Record the processed path on a fresh session — the worker thread
        # cannot reuse the request-scoped session `db` above.
        from backend.db import get_engine
        from sqlalchemy.orm import Session as SASession

        with SASession(get_engine()) as s:
            img = s.get(RoomImage, room_image.id)
            img.processed_path = processed_path
            s.commit()

    job_id = job_runner.submit(session_id, JobStage.PREPROCESS, _preprocess_work)

    # D005/Batch ④: real style recognition for a genuine (unrecognized)
    # photo — runs as its own independent job (not chained after preprocess;
    # classify_style does its own resizing, so it doesn't need the
    # processed output, and two unrelated 0-100 progress bars in one job
    # would look like a glitch). Not run for recognized sample rooms —
    # persist_fixture already gave them a style, and re-running a real
    # classifier over a placeholder graphic would be meaningless (see
    # ai/room_analysis/sample_rooms.py).
    style_job_id = None
    if fixture_name is None:
        def _style_work(job_id: int, report_progress):
            from backend.db import get_engine
            from sqlalchemy.orm import Session as SASession

            run_style_recognition_for_upload(
                job_id, report_progress, room_image_id=room_image.id, image_path=original_path,
                session_factory=lambda: SASession(get_engine()),
                room_width_cm=room_width_cm, room_length_cm=room_length_cm,
            )

        style_job_id = job_runner.submit(session_id, JobStage.STYLE_RECOGNITION, _style_work)

    return (
        jsonify(
            {
                "room_image": {
                    "id": room_image.id,
                    "width": room_image.width,
                    "height": room_image.height,
                },
                # Lets the frontend show "Sample room (demo data)" immediately
                # rather than waiting for the recommendation/layout response
                # to discover it — D022 disclosure guardrail.
                "is_sample_room": fixture_name is not None,
                "job_id": job_id,
                "style_job_id": style_job_id,
            }
        ),
        202,
    )
