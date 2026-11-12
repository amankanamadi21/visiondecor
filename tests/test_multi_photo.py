"""
Multi-photo rooms (2026-11-11): up to two extra photos of the same room add
style and furniture evidence to the design's main photo, without ever
becoming the photo that is measured, shown as "Before" or rendered.
"""
from __future__ import annotations

import io
import os
import time
from types import SimpleNamespace

from PIL import Image
from sqlalchemy.orm import Session

from ai.room_analysis.db_adapter import merge_style_predictions, merged_reservation_counts
from backend.db import get_engine
from backend.models.room import DetectionSource, RoomImage


def _photo(color) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (640, 480), color).save(buf, format="JPEG")
    return buf.getvalue()


def _upload(client, csrf_headers, session_id, image: bytes, **form):
    data = {"image": (io.BytesIO(image), "room.jpg", "image/jpeg"), **form}
    return client.post(f"/api/sessions/{session_id}/image", data=data, content_type="multipart/form-data", headers=csrf_headers())


def _wait(client, job_id, timeout_s=60):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json["job"]
        if job["status"] in ("done", "failed"):
            return job
        time.sleep(0.1)
    raise TimeoutError(job_id)


def _new_session(client, csrf_headers):
    client.post("/api/auth/register", json={"email": "multi@example.com", "password": "hunter2222", "name": "M"})
    return client.post("/api/sessions", json={"room_type": "living_room"}, headers=csrf_headers()).json["session"]["id"]


def test_style_evidence_from_several_photos_is_averaged():
    p = lambda style, conf, alts: SimpleNamespace(predicted_style=style, confidence=conf, alternatives=[{"style": s, "confidence": c} for s, c in alts])
    style, conf, alternatives = merge_style_predictions([
        p("Modern", 0.5, [("Scandinavian", 0.4), ("Industrial", 0.1)]),
        p("Scandinavian", 0.7, [("Modern", 0.2), ("Industrial", 0.1)]),
    ])
    assert style == "Scandinavian" and abs(conf - 0.55) < 1e-9
    assert [a["style"] for a in alternatives] == ["Modern", "Industrial"]


def test_one_sofa_seen_from_two_angles_reserves_space_once():
    det = lambda label, conf=0.9, confirmed=None: SimpleNamespace(
        source=DetectionSource.REAL_DETECTION, class_label=label, confidence=conf, confirmed_width_cm=confirmed,
    )
    primary = [det("couch"), det("chair"), det("chair", conf=0.1)]  # the faint chair doesn't count
    photo2 = [det("couch"), det("chair"), det("chair"), det("bed")]
    assert merged_reservation_counts(primary, [photo2]) == {"couch": 1, "chair": 2, "bed": 1}
    # A sofa the user already placed exactly is not reserved a second time.
    assert merged_reservation_counts([det("couch", confirmed=200.0)], [[det("couch")]]) == {}


def test_extra_photos_join_the_main_one_and_never_replace_it(client, app, csrf_headers):
    session_id = _new_session(client, csrf_headers)
    assert _upload(client, csrf_headers, session_id, _photo((90, 90, 90)), extra_view="true").status_code == 400  # no main photo yet

    main = _photo((200, 180, 150))
    resp = _upload(client, csrf_headers, session_id, main, room_width_cm="400", room_length_cm="500")
    assert _wait(client, resp.json["style_job_id"])["status"] == "done"
    single = client.get(f"/api/sessions/{session_id}/style").json
    assert single["photo_count"] == 1

    assert _upload(client, csrf_headers, session_id, _photo((20, 40, 60)), extra_view="true", room_width_cm="400", room_length_cm="500").status_code == 400
    assert _upload(client, csrf_headers, session_id, main, extra_view="true").status_code == 400  # already the main photo

    for color in ((20, 40, 60), (60, 120, 40)):
        resp = _upload(client, csrf_headers, session_id, _photo(color), extra_view="true")
        assert resp.status_code == 202, resp.json
        assert _wait(client, resp.json["style_job_id"])["status"] == "done"
    assert _upload(client, csrf_headers, session_id, _photo((1, 2, 3)), extra_view="true").status_code == 400  # max two extras

    combined = client.get(f"/api/sessions/{session_id}/style").json
    assert combined["photo_count"] == 3
    assert combined["has_known_dimensions"] and combined["room_width_cm"] == 400  # the main photo's
    with app.app_context(), Session(get_engine()) as db:
        images = db.query(RoomImage).filter_by(session_id=session_id).order_by(RoomImage.created_at).all()
        vectors = [
            {p.predicted_style: p.confidence, **{a["style"]: a["confidence"] for a in p.alternatives}}
            for img in images for p in img.analyses[-1].style_predictions
        ]
    expected = sum(v[combined["style"]["predicted_style"]] for v in vectors) / 3
    assert abs(combined["style"]["confidence"] - expected) < 1e-6
    assert client.get(f"/api/sessions/{session_id}/original-photo").data == open(images[0].original_path, "rb").read()

    client.patch(f"/api/sessions/{session_id}", json={"preferred_style": "Modern", "budget": 80000}, headers=csrf_headers())
    job = _wait(client, client.post(f"/api/sessions/{session_id}/generate", headers=csrf_headers()).json["job_id"])
    assert job["status"] == "done", job


def test_a_sample_room_cannot_take_extra_photos(client, csrf_headers):
    session_id = _new_session(client, csrf_headers)
    sample_path = os.path.join(os.path.dirname(__file__), "..", "frontend", "public", "samples", "bedroom_small_scandinavian.jpg")
    with open(sample_path, "rb") as f:
        assert _upload(client, csrf_headers, session_id, f.read()).json["is_sample_room"] is True
    assert _upload(client, csrf_headers, session_id, _photo((5, 5, 5)), extra_view="true").status_code == 400
