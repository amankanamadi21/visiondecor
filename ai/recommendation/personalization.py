"""
Cross-session personalization (2026-10-28) — the preference-affinity
approach, not a trained model or an embedding similarity search. Counts how
often each style/category has ended up in an "add"/"keep" item across every
design this user has ever generated, and uses the relative frequency as a
secondary, explainable scoring signal — the same "cite the real number, no
black box" discipline already used for style/color/budget/space scoring
(see ai/recommendation/scoring.py's own docstring).

Deliberately NOT redundant with `style_match`: style_match checks whether a
candidate's tags include *this session's* typed `preferred_style`. Affinity
reflects what the user has *actually kept* across potentially many sessions
and styles, including when an item carries more than one style tag — e.g. it
can help prefer an item tagged ["Scandinavian", "Minimalist"] over another
item that also matches this session's style but doesn't align with the
user's broader historical taste.

No history yet (new user, or a style/category never seen before) must score
neutral (0.5), not 0 — same "no signal yet" convention as
`_budget_fit_score`'s neutral-when-no-budget-set case.
"""
from __future__ import annotations


def affinity_score(
    candidate_styles: list[str],
    category: str,
    style_affinity: dict[str, int] | None,
    category_affinity: dict[str, int] | None,
) -> float:
    style_affinity = style_affinity or {}
    category_affinity = category_affinity or {}

    style_component = _relative_frequency(style_affinity, candidate_styles)
    category_component = _relative_frequency(category_affinity, [category])
    return 0.5 * style_component + 0.5 * category_component


def _relative_frequency(counts: dict[str, int], keys: list[str]) -> float:
    if not counts:
        return 0.5
    max_count = max(counts.values())
    if max_count <= 0:
        return 0.5
    best = max((counts.get(k, 0) for k in keys), default=0)
    return best / max_count


def update_affinity(
    style_affinity: dict[str, int] | None,
    category_affinity: dict[str, int] | None,
    kept_items: list[tuple[list[str], str]],
) -> tuple[dict[str, int], dict[str, int]]:
    """`kept_items` is a list of (style_tags, category) for every item whose
    action this iteration was "add" or "keep" — the behavioral signal that
    this specific item genuinely ended up in the user's design, as opposed
    to one that was scored but not chosen, or later removed via feedback."""
    style_affinity = dict(style_affinity or {})
    category_affinity = dict(category_affinity or {})
    for style_tags, category in kept_items:
        for style in style_tags:
            style_affinity[style] = style_affinity.get(style, 0) + 1
        category_affinity[category] = category_affinity.get(category, 0) + 1
    return style_affinity, category_affinity
