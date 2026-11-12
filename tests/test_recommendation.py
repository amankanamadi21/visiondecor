"""
Recommendation engine tests (decisions D006a, D007a, D019).

Uses the real database (real catalog + real design_principles with real
embeddings) rather than mocks — the whole point of D006a's RAG mechanism is
that citations resolve to genuine stored rows, which a mock would hide a
bug in.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ai.recommendation.scoring import generate_recommendation
from ai.room_analysis.fixtures import FIXTURES
from ai.room_analysis.room_model import FurnitureItem, RoomModel
from backend.db import get_engine
from backend.models.principle import DesignPrinciple


def _db(app):
    from backend.db import get_engine as _get_engine

    return Session(_get_engine())


def test_recommendation_stays_within_budget_when_catalog_allows_it(app):
    fixture = FIXTURES["bedroom_small_scandinavian"]
    with _db(app) as db:
        result = generate_recommendation(
            db, room=fixture.room, detected_style=fixture.style.predicted_style,
            preferred_style="Scandinavian", preferred_colors=["white", "natural wood"], budget=100000,
        )
    assert result.total_cost <= result.budget
    assert result.within_budget is True


def test_every_recommended_item_has_full_score_breakdown(app):
    fixture = FIXTURES["living_room_modern_cluttered"]
    with _db(app) as db:
        result = generate_recommendation(
            db, room=fixture.room, detected_style=fixture.style.predicted_style,
            preferred_style="Contemporary", preferred_colors=["charcoal"], budget=80000,
        )
    assert len(result.items) > 0
    for item in result.items:
        for key in ("style_match", "color_match", "budget_fit", "space_fit"):
            assert key in item.score_breakdown
            assert 0.0 <= item.score_breakdown[key] <= 1.0


def test_rationale_citations_resolve_to_real_principle_rows(app):
    fixture = FIXTURES["study_room_industrial"]
    with _db(app) as db:
        result = generate_recommendation(
            db, room=fixture.room, detected_style=fixture.style.predicted_style,
            preferred_style="Industrial", preferred_colors=["black metal"], budget=40000,
        )
        cited_codes = {code for item in result.items for code in item.score_breakdown["principle_citations"]}
        assert cited_codes, "expected at least one principle to be cited across all recommended items"
        real_codes = {p.code for p in db.query(DesignPrinciple).filter(DesignPrinciple.code.in_(cited_codes)).all()}
        assert cited_codes == real_codes, "every cited code must resolve to a real design_principles row"


def test_existing_furniture_suppresses_matching_category_need(app):
    # bedroom_small_scandinavian already has an "Old Wardrobe" -> cabinet
    # category should NOT appear among recommended categories.
    fixture = FIXTURES["bedroom_small_scandinavian"]
    with _db(app) as db:
        result = generate_recommendation(
            db, room=fixture.room, detected_style=fixture.style.predicted_style,
            preferred_style="Scandinavian", preferred_colors=["white"], budget=100000,
        )
    categories = {item.category for item in result.items}
    assert "cabinet" not in categories


def test_style_mismatch_flags_existing_category_for_replacement(app):
    # bedroom_small_scandinavian's "Old Wardrobe" already covers "cabinet",
    # so a matching preferred_style (see the suppression test above) skips
    # it entirely. Asking for a style the room *doesn't* currently have
    # (2026-09-18 feature) should instead flag it as a real "replace"
    # suggestion, not silently leave the mismatched item alone.
    fixture = FIXTURES["bedroom_small_scandinavian"]
    with _db(app) as db:
        result = generate_recommendation(
            db, room=fixture.room, detected_style=fixture.style.predicted_style,
            preferred_style="Industrial", preferred_colors=["black metal"], budget=100000,
        )
    cabinet_items = [i for i in result.items if i.category == "cabinet"]
    assert len(cabinet_items) == 1
    assert cabinet_items[0].action == "replace"
    assert "Old Wardrobe" in cabinet_items[0].replaces_labels
    assert "Old Wardrobe" in result.replaced_existing_labels
    assert "Old Wardrobe" in cabinet_items[0].rationale


def test_matching_style_never_flags_a_replacement(app):
    # Companion to the mismatch test above: when preferred_style already
    # matches what's detected, no category should ever come back as
    # "replace" — this is the "only if necessary" guarantee.
    fixture = FIXTURES["bedroom_small_scandinavian"]
    with _db(app) as db:
        result = generate_recommendation(
            db, room=fixture.room, detected_style=fixture.style.predicted_style,
            preferred_style=fixture.style.predicted_style, preferred_colors=["white"], budget=100000,
        )
    assert all(item.action != "replace" for item in result.items)
    assert result.replaced_existing_labels == []


def test_user_confirmed_existing_item_is_never_flagged_for_replacement(app):
    # A user-confirmed item (the one path where someone deliberately placed
    # a real piece via the "confirm geometry" flow) is a deliberate keep,
    # not something a coarse room-level style mismatch should override —
    # unlike a fixture's given/known furniture, which IS replace-eligible
    # (see test_style_mismatch_flags_existing_category_for_replacement).
    room = RoomModel(
        room_type="bedroom", width_cm=400, length_cm=500,
        existing_furniture=[
            FurnitureItem(
                label="Old Wardrobe", width_cm=100, depth_cm=55, height_cm=180,
                category="cabinet", user_confirmed=True,
            )
        ],
    )
    with _db(app) as db:
        result = generate_recommendation(
            db, room=room, detected_style="Traditional",
            preferred_style="Industrial", preferred_colors=["black metal"], budget=100000,
        )
    assert all(item.category != "cabinet" for item in result.items)
    assert result.replaced_existing_labels == []


def test_add_extra_categories_pulls_in_a_category_beyond_the_room_types_own_list(app):
    # bedroom's own list is bed/cabinet/lighting/decor (ALL_CATEGORIES_PRIORITY
    # order: sofa, bed, table, chair, cabinet, shelf, lighting, rug, curtain,
    # decor) — "sofa" is the first category outside that list and not already
    # covered by the fixture's one existing item (Old Wardrobe -> cabinet).
    fixture = FIXTURES["bedroom_small_scandinavian"]
    with _db(app) as db:
        baseline = generate_recommendation(
            db, room=fixture.room, detected_style=fixture.style.predicted_style,
            preferred_style="Scandinavian", preferred_colors=["white"], budget=100000,
        )
        with_extra = generate_recommendation(
            db, room=fixture.room, detected_style=fixture.style.predicted_style,
            preferred_style="Scandinavian", preferred_colors=["white"], budget=100000,
            add_extra_categories=1,
        )
    baseline_categories = {i.category for i in baseline.items}
    extra_categories = {i.category for i in with_extra.items}
    assert "sofa" not in baseline_categories
    assert extra_categories == baseline_categories | {"sofa"}


def test_forced_categories_adds_an_item_even_when_category_already_covered(app):
    # bedroom_small_scandinavian's "Old Wardrobe" already covers "cabinet",
    # and preferred_style matches detected_style, so cabinet would normally
    # never appear (see test_existing_furniture_suppresses_matching_category_need).
    # forced_categories must add it anyway, as a plain "add", not "replace".
    fixture = FIXTURES["bedroom_small_scandinavian"]
    with _db(app) as db:
        result = generate_recommendation(
            db, room=fixture.room, detected_style=fixture.style.predicted_style,
            preferred_style="Scandinavian", preferred_colors=["white"], budget=100000,
            forced_categories=["cabinet"],
        )
    cabinet_items = [i for i in result.items if i.category == "cabinet"]
    assert len(cabinet_items) == 1
    assert cabinet_items[0].action == "add"


def test_zero_budget_still_returns_a_closest_fit_flagged_over(app):
    fixture = FIXTURES["office_contemporary_empty"]
    with _db(app) as db:
        result = generate_recommendation(
            db, room=fixture.room, detected_style=fixture.style.predicted_style,
            preferred_style="Contemporary", preferred_colors=["white"], budget=1.0,
        )
    assert len(result.items) > 0  # still recommends something per category, per D019
    assert result.within_budget is False
    assert any("over" in item.rationale.lower() for item in result.items)


def test_no_affinity_history_scores_neutral_and_is_unaffected(app):
    # A brand-new user (no style_affinity/category_affinity passed, same as
    # pipeline_stages omitting them for a first-ever UserPreference row)
    # must produce the exact same scores as before personalization existed.
    fixture = FIXTURES["bedroom_small_scandinavian"]
    with _db(app) as db:
        result = generate_recommendation(
            db, room=fixture.room, detected_style=fixture.style.predicted_style,
            preferred_style="Scandinavian", preferred_colors=["white"], budget=100000,
        )
    assert len(result.items) > 0
    for item in result.items:
        assert item.score_breakdown["affinity"] == 0.5


def test_affinity_history_changes_the_score_for_a_matching_category(app):
    fixture = FIXTURES["bedroom_small_scandinavian"]
    with _db(app) as db:
        baseline = generate_recommendation(
            db, room=fixture.room, detected_style=fixture.style.predicted_style,
            preferred_style="Scandinavian", preferred_colors=["white"], budget=100000,
        )
        bed_item = next(i for i in baseline.items if i.category == "bed")

        personalized = generate_recommendation(
            db, room=fixture.room, detected_style=fixture.style.predicted_style,
            preferred_style="Scandinavian", preferred_colors=["white"], budget=100000,
            style_affinity={"Scandinavian": 5}, category_affinity={"bed": 5},
        )
        personalized_bed_item = next(i for i in personalized.items if i.category == "bed")

    assert bed_item.score_breakdown["affinity"] == 0.5
    assert personalized_bed_item.score_breakdown["affinity"] == 1.0
    assert personalized_bed_item.total_score > bed_item.total_score
    assert "favored across your past designs" in personalized_bed_item.rationale


# --- upfront room-customization: user_keep_categories/user_replace_categories (2026-11-09) ---


def test_user_replace_categories_flags_a_category_even_when_style_matches(app):
    # Companion to test_matching_style_never_flags_a_replacement: a matching
    # style would normally never replace anything, but the user can still
    # explicitly ask for a new item in a specific category upfront.
    fixture = FIXTURES["bedroom_small_scandinavian"]
    with _db(app) as db:
        result = generate_recommendation(
            db, room=fixture.room, detected_style=fixture.style.predicted_style,
            preferred_style=fixture.style.predicted_style, preferred_colors=["white"], budget=100000,
            user_replace_categories=["cabinet"],
        )
    cabinet_items = [i for i in result.items if i.category == "cabinet"]
    assert len(cabinet_items) == 1
    assert cabinet_items[0].action == "replace"
    assert "Old Wardrobe" in result.replaced_existing_labels


def test_user_keep_categories_overrides_a_style_mismatch_replacement(app):
    # Companion to test_style_mismatch_flags_existing_category_for_replacement:
    # a style mismatch would normally flag "cabinet" for replacement, but the
    # user can explicitly say "keep my wardrobe anyway".
    fixture = FIXTURES["bedroom_small_scandinavian"]
    with _db(app) as db:
        result = generate_recommendation(
            db, room=fixture.room, detected_style=fixture.style.predicted_style,
            preferred_style="Industrial", preferred_colors=["black metal"], budget=100000,
            user_keep_categories=["cabinet"],
        )
    assert not any(i.category == "cabinet" for i in result.items)
    assert result.replaced_existing_labels == []


def test_user_keep_categories_suppresses_an_uncovered_needed_category(app):
    """Regression test (2026-11-09) — a REAL photo upload never puts a
    detected item into room.existing_furniture unless its geometry was
    separately confirmed (no depth info otherwise), so the category sits in
    `needed`, not `covered`/`mismatched`. A "keep it" choice that only
    touched `mismatched` had no effect at all in this exact shape: the
    category still silently got a brand-new item recommended regardless of
    the user's choice. This is the shape of a real uploaded photo with
    unconfirmed detections — room.existing_furniture is empty."""
    room = RoomModel(room_type="office", width_cm=400, length_cm=500, existing_furniture=[])
    with _db(app) as db:
        result = generate_recommendation(
            db, room=room, detected_style="Modern", preferred_style="Modern",
            preferred_colors=["white"], budget=100000, user_keep_categories=["chair"],
        )
    assert not any(i.category == "chair" for i in result.items)
    # Other needed categories for "office" are unaffected by the keep choice.
    assert any(i.category == "table" for i in result.items)


def test_user_replace_categories_still_adds_an_uncovered_category_honestly(app):
    """Companion to the keep test above — for an uncovered category,
    "replace" and the default both correctly recommend a new item (there's
    nothing concrete to claim is being "replaced" when nothing was ever
    modeled as existing furniture, so action stays "add", not "replace" —
    the honest label for what's actually happening)."""
    room = RoomModel(room_type="office", width_cm=400, length_cm=500, existing_furniture=[])
    with _db(app) as db:
        result = generate_recommendation(
            db, room=room, detected_style="Modern", preferred_style="Modern",
            preferred_colors=["white"], budget=100000, user_replace_categories=["chair"],
        )
    chair_items = [i for i in result.items if i.category == "chair"]
    assert len(chair_items) == 1
    assert chair_items[0].action == "add"


def test_keep_wins_when_a_category_is_in_both_lists(app):
    fixture = FIXTURES["bedroom_small_scandinavian"]
    with _db(app) as db:
        result = generate_recommendation(
            db, room=fixture.room, detected_style=fixture.style.predicted_style,
            preferred_style="Industrial", preferred_colors=["black metal"], budget=100000,
            user_keep_categories=["cabinet"], user_replace_categories=["cabinet"],
        )
    assert not any(i.category == "cabinet" for i in result.items)
