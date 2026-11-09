"""
Cross-session personalization (2026-10-28) — see
ai/recommendation/personalization.py. Pure-function tests for the affinity
scoring/update logic; the end-to-end "a second session actually scores
differently" behavior is covered in test_recommendation.py.
"""
from __future__ import annotations

from ai.recommendation.personalization import affinity_score, update_affinity


def test_no_history_scores_neutral():
    assert affinity_score(["Scandinavian"], "bed", None, None) == 0.5
    assert affinity_score(["Scandinavian"], "bed", {}, {}) == 0.5


def test_never_seen_style_or_category_scores_zero_relative_to_the_max():
    style_affinity = {"Scandinavian": 4}
    category_affinity = {"bed": 4}
    # "Modern"/"rug" were never kept before — 0 relative to Scandinavian's 4.
    score = affinity_score(["Modern"], "rug", style_affinity, category_affinity)
    assert score == 0.0


def test_most_frequent_style_and_category_score_at_the_top():
    style_affinity = {"Scandinavian": 4, "Modern": 1}
    category_affinity = {"bed": 3, "rug": 1}
    score = affinity_score(["Scandinavian"], "bed", style_affinity, category_affinity)
    assert score == 1.0  # both components at their own max


def test_multi_tag_item_uses_its_best_matching_style():
    style_affinity = {"Scandinavian": 2, "Minimalist": 4}
    # Item tagged with both — should use Minimalist's higher relative frequency.
    score = affinity_score(["Scandinavian", "Minimalist"], "rug", style_affinity, {})
    assert score == 0.5 * 1.0 + 0.5 * 0.5  # style maxed out, category neutral (no data)


def test_update_affinity_increments_counts_for_kept_and_added_items():
    style_affinity, category_affinity = update_affinity(
        {}, {},
        kept_items=[(["Scandinavian", "Minimalist"], "bed"), (["Scandinavian"], "rug")],
    )
    assert style_affinity == {"Scandinavian": 2, "Minimalist": 1}
    assert category_affinity == {"bed": 1, "rug": 1}


def test_update_affinity_accumulates_across_calls_without_mutating_the_input():
    original_style = {"Scandinavian": 1}
    original_category = {"bed": 1}
    new_style, new_category = update_affinity(original_style, original_category, [(["Scandinavian"], "bed")])
    assert new_style == {"Scandinavian": 2}
    assert new_category == {"bed": 2}
    # Inputs must be untouched — pipeline_stages reassigns the ORM attribute
    # to the returned value; an in-place mutation would be invisible to
    # SQLAlchemy's change tracking and silently fail to persist.
    assert original_style == {"Scandinavian": 1}
    assert original_category == {"bed": 1}


def test_update_affinity_ignores_nothing_removed_or_replaced():
    # pipeline_stages only ever passes action in ("add", "keep") — this test
    # documents that expectation at the personalization module's own level,
    # independent of how the caller filters.
    style_affinity, category_affinity = update_affinity({}, {}, kept_items=[])
    assert style_affinity == {}
    assert category_affinity == {}
