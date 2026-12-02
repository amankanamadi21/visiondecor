"""
Recommendation scoring engine (decisions D006a, D007a, D019).

`generate_recommendation` is the single entry point: given a RoomModel, the
detected/existing style, the user's preferences, and a total budget, it
returns one recommended catalog item per needed category, each with a full
`score_breakdown` (so nothing here is a black box) and a rationale string
that cites real, retrieved design principles where relevant.

Scoring weights below (style/color/budget/space) are a recommendation-engine
implementation default — unlike the LAYOUT scoring weights (D021), the brief
does not require these be separately approved (brief PART 25's "small
implementation decisions" carve-out), but they are named constants, not
buried magic numbers, so they're easy to revisit.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ai.recommendation.color import color_match_score
from ai.recommendation.needs import ALL_CATEGORIES_PRIORITY, CATEGORY_KEYWORDS, ROOM_TYPE_CATEGORIES, allocate_budget, categorize_existing
from ai.recommendation.personalization import affinity_score
from ai.recommendation.rag import retrieve_principles
from ai.recommendation.rationale import build_rationale
from ai.room_analysis.room_model import RoomModel
from backend.models.catalog import FurnitureCatalogItem

STYLE_WEIGHT = 0.30
COLOR_WEIGHT = 0.15
BUDGET_WEIGHT = 0.20
SPACE_WEIGHT = 0.20
# Cross-session personalization (2026-10-28) — see
# ai/recommendation/personalization.py. Deliberately a minority weight: this
# session's own stated preferences (style/color/budget/space) must still
# dominate a design's scoring, with affinity only nudging ties toward what
# this user has actually kept before, never overriding what they just asked
# for.
AFFINITY_WEIGHT = 0.15
assert abs((STYLE_WEIGHT + COLOR_WEIGHT + BUDGET_WEIGHT + SPACE_WEIGHT + AFFINITY_WEIGHT) - 1.0) < 1e-9

MAX_ITEM_SHARE_OF_FREE_AREA = 0.30  # a single new item shouldn't dominate the free floor space
DEFAULT_FREE_SPACE_RATIO = 0.6  # used only when RoomModel.free_space_ratio is unset


@dataclass
class ScoredItem:
    catalog_item: FurnitureCatalogItem
    category: str
    score_breakdown: dict
    total_score: float
    rationale: str
    category_budget: float
    action: str = "add"  # "add" | "keep" | "replace" — "keep" only via forced_keep_ids (D024), "replace"
    # when the room's overall detected style doesn't match preferred_style, OR the user explicitly asked
    # for a new item in this category upfront (see generate_recommendation's user_replace_categories)
    replaces_labels: list[str] = field(default_factory=list)  # existing labels this item replaces, if action=="replace"


@dataclass
class RecommendationResult:
    items: list[ScoredItem]
    total_cost: float
    budget: float
    within_budget: bool
    palette: dict
    # Existing furniture labels that a "replace" item is meant to replace —
    # the pipeline uses this to drop the old item from the room model before
    # layout/visualization, so the replacement doesn't just get added
    # alongside it (see generate_recommendation).
    replaced_existing_labels: list[str] = field(default_factory=list)


def _style_match_score(item_styles: list[str], preferred_style: str, detected_style: str) -> float:
    if preferred_style in item_styles:
        return 1.0
    if detected_style in item_styles:
        return 0.6
    return 0.2


def _budget_fit_score(price: float, category_budget: float) -> float:
    if category_budget <= 0:
        return 0.5  # no meaningful budget signal — neutral score, not zero
    if price <= category_budget:
        return 1.0
    overage_ratio = (price - category_budget) / category_budget
    return max(0.0, 1.0 - overage_ratio)


def _space_fit_score(item_area_cm2: float, free_area_cm2: float) -> float:
    if free_area_cm2 <= 0:
        return 0.3
    threshold = MAX_ITEM_SHARE_OF_FREE_AREA * free_area_cm2
    if item_area_cm2 <= threshold:
        return 1.0
    overage_ratio = (item_area_cm2 - threshold) / threshold
    return max(0.2, 1.0 - overage_ratio)


def _retrieve_category_principles(db: Session, room: RoomModel, category: str, preferred_style: str):
    """Retrieved ONCE per category, not per candidate. Each retrieval runs a
    real embedding pass (CPU, ~50-200ms), and the query is essentially the
    same for every candidate in a category — doing it per-candidate cost
    ~20-30 redundant embeddings per generation, which dominated the whole
    request (measured: a first generation took ~32s before this change)."""
    query_text = f"{room.room_type} {category} {preferred_style}"
    return retrieve_principles(db, query_text, room_type=room.room_type, style=preferred_style, top_k=2)


def _score_candidate(
    db: Session,
    candidate: FurnitureCatalogItem,
    *,
    category: str,
    category_budget: float,
    room: RoomModel,
    preferred_style: str,
    detected_style: str,
    preferred_colors: list[str],
    free_area_cm2: float,
    currency: str,
    principles: list,
    action: str = "add",
    replacing_labels: list[str] | None = None,
    style_affinity: dict | None = None,
    category_affinity: dict | None = None,
) -> ScoredItem:
    style_match = _style_match_score(candidate.style_tags, preferred_style, detected_style)
    color_match = color_match_score(preferred_colors, candidate.color)
    budget_fit = _budget_fit_score(float(candidate.price), category_budget)
    item_area_cm2 = candidate.width_cm * candidate.depth_cm
    space_fit = _space_fit_score(item_area_cm2, free_area_cm2)
    affinity = affinity_score(candidate.style_tags, category, style_affinity, category_affinity)

    total_score = (
        STYLE_WEIGHT * style_match + COLOR_WEIGHT * color_match
        + BUDGET_WEIGHT * budget_fit + SPACE_WEIGHT * space_fit
        + AFFINITY_WEIGHT * affinity
    )

    rationale = build_rationale(
        item_name=candidate.name, style_match=style_match, color_match=color_match,
        budget_fit=budget_fit, space_fit=space_fit, price=float(candidate.price),
        category_budget=category_budget, currency=currency, preferred_style=preferred_style,
        principles=principles, affinity=affinity,
    )
    if action == "keep":
        rationale = "Kept per your feedback. " + rationale
    elif action == "replace":
        # No per-item style/color data exists for existing (detected) furniture —
        # only a room-level detected style — so this is a room-level mismatch
        # signal, not a claim about the specific existing piece's own style.
        existing = ", ".join(replacing_labels or []) or "your existing item"
        rationale = (
            f"Your current {existing} doesn't match your preferred {preferred_style} style "
            f"(the room was detected as {detected_style} overall). " + rationale
        )

    return ScoredItem(
        catalog_item=candidate, category=category,
        score_breakdown={
            "style_match": round(style_match, 3), "color_match": round(color_match, 3),
            "budget_fit": round(budget_fit, 3), "space_fit": round(space_fit, 3),
            "affinity": round(affinity, 3),
            "principle_citations": [p.code for p in principles],
        },
        total_score=total_score, rationale=rationale, category_budget=category_budget, action=action,
        replaces_labels=list(replacing_labels or []) if action == "replace" else [],
    )


FACTOR_WEIGHTS = {
    "style_match": STYLE_WEIGHT, "color_match": COLOR_WEIGHT, "budget_fit": BUDGET_WEIGHT,
    "space_fit": SPACE_WEIGHT, "affinity": AFFINITY_WEIGHT,
}


def _runner_up(best: ScoredItem, second: ScoredItem) -> dict:
    """What the winner beat, from the real scores (2026-11-11, "why this
    item?"): the runner-up, both totals, and the factor whose weighted
    difference contributed most to the win. A tie on every factor has no
    deciding factor (None) rather than an invented one."""
    gains = {
        k: w * (best.score_breakdown[k] - second.score_breakdown[k]) for k, w in FACTOR_WEIGHTS.items()
    }
    deciding = max(gains, key=gains.get)
    return {
        "catalog_item_id": second.catalog_item.id,
        "name": second.catalog_item.name,
        "price": float(second.catalog_item.price),
        "total_score": round(second.total_score, 3),
        "chosen_total_score": round(best.total_score, 3),
        "deciding_factor": deciding if gains[deciding] > 0 else None,
    }


def best_for_category(
    db: Session,
    *,
    category: str,
    category_budget: float,
    room: RoomModel,
    preferred_style: str,
    detected_style: str,
    preferred_colors: list[str],
    free_area_cm2: float,
    currency: str,
    excluded_ids=(),
    action: str = "add",
    replacing_labels: list[str] | None = None,
    style_affinity: dict | None = None,
    category_affinity: dict | None = None,
    max_price: float | None = None,
    require_style: str | None = None,
) -> ScoredItem | None:
    """The top-scoring catalog item in one category, with its runner-up
    recorded, or None when no candidate is left. `max_price` and
    `require_style` narrow the candidates for feedback refinement
    (ai/recommendation/refine.py): "cheaper than this one", "in this style"."""
    query = select(FurnitureCatalogItem).where(FurnitureCatalogItem.category == category)
    if excluded_ids:
        query = query.where(FurnitureCatalogItem.id.notin_(list(excluded_ids)))
    if max_price is not None:
        query = query.where(FurnitureCatalogItem.price < max_price)
    candidates = db.execute(query).scalars().all()
    if require_style is not None:
        candidates = [c for c in candidates if require_style in (c.style_tags or [])]
    if not candidates:
        return None
    principles = _retrieve_category_principles(db, room, category, preferred_style)
    ranked = sorted(
        (
            _score_candidate(
                db, candidate, category=category, category_budget=category_budget, room=room,
                preferred_style=preferred_style, detected_style=detected_style,
                preferred_colors=preferred_colors, free_area_cm2=free_area_cm2, currency=currency,
                principles=principles, action=action, replacing_labels=replacing_labels,
                style_affinity=style_affinity, category_affinity=category_affinity,
            )
            for candidate in candidates
        ),
        key=lambda s: s.total_score, reverse=True,
    )
    best = ranked[0]
    best.score_breakdown["candidates_considered"] = len(ranked)
    best.score_breakdown["runner_up"] = _runner_up(best, ranked[1]) if len(ranked) > 1 else None
    return best


def plan_categories(
    room: RoomModel,
    detected_style: str,
    preferred_style: str,
    *,
    drop_lowest_priority_categories: int = 0,
    add_extra_categories: int = 0,
    forced_categories: list[str] | None = None,
    user_keep_categories: list[str] | None = None,
    user_replace_categories: list[str] | None = None,
) -> tuple[list[str], dict[str, list[str]]]:
    """Which catalog categories a design will fill: (categories in order,
    {replaced category: existing labels}). Shared by generate_recommendation
    and the wizard's budget suggestions (budget_tiers), so a suggested budget
    covers exactly the pieces generation would pick. See
    generate_recommendation's docstring for what each argument means."""
    forced_categories = list(forced_categories or [])
    user_keep_categories = set(user_keep_categories or [])
    user_replace_categories = set(user_replace_categories or [])

    existing_labels = [f.label for f in room.existing_furniture]
    covered = categorize_existing(room.room_type, existing_labels)
    needed = [
        category for category, matches in covered.items()
        if not matches and category not in user_keep_categories
    ]
    if drop_lowest_priority_categories > 0:
        needed = needed[: max(0, len(needed) - drop_lowest_priority_categories)]

    if add_extra_categories > 0:
        room_categories = set(ROOM_TYPE_CATEGORIES.get(room.room_type, ROOM_TYPE_CATEGORIES["other"]))
        existing_text = " ".join(label.lower() for label in existing_labels)
        extra_candidates = [
            c for c in ALL_CATEGORIES_PRIORITY
            if c not in room_categories and c not in needed
            and not any(kw in existing_text for kw in CATEGORY_KEYWORDS.get(c, [c]))
        ]
        needed = needed + extra_candidates[:add_extra_categories]

    # No per-item style/color data exists for existing (detected) furniture —
    # only a room-level detected style — so a covered category is only
    # flagged for a possible replacement when the room's overall detected
    # style doesn't match what the user actually wants. User-confirmed items
    # (the one path where a user deliberately placed a real piece — see
    # RoomModel.FurnitureItem.user_confirmed) are never replace-eligible:
    # confirming its geometry is a deliberate act of keeping it, not
    # something a coarse room-level style signal should override.
    confirmed_labels = {f.label for f in room.existing_furniture if f.user_confirmed}
    style_mismatch = bool(preferred_style) and preferred_style != detected_style
    mismatched = {
        c: matches for c, matches in covered.items()
        if matches
        and c not in needed
        and not any(label in confirmed_labels for label in matches)
        and c not in user_keep_categories
        and (style_mismatch or c in user_replace_categories)
    }

    # Explicitly-requested categories (e.g. "I need storage space") are
    # scored as a plain additional "add", not folded into `needed`/
    # `mismatched` — they must never be silently skipped as "already
    # covered", which is exactly what `needed` already does for anything
    # not explicitly forced.
    forced = [c for c in forced_categories if c not in needed and c not in mismatched]

    categories = needed + list(mismatched.keys()) + forced
    return categories, mismatched


def budget_tiers(db: Session, categories: list[str], excluded_catalog_ids=()) -> dict:
    """Suggested total budgets for filling `categories`, from real catalog
    prices only (2026-11-12): Saver = the cheapest item per category,
    Recommended = the median-priced one, Premium = the dearest. A category
    with no catalog items is skipped and reported, never priced by guess.
    There is no tier above Premium: nothing in the catalog costs more."""
    import statistics

    picks = {"saver": [], "recommended": [], "premium": []}
    skipped = []
    for category in categories:
        query = select(FurnitureCatalogItem.price).where(FurnitureCatalogItem.category == category)
        if excluded_catalog_ids:
            query = query.where(FurnitureCatalogItem.id.notin_(list(excluded_catalog_ids)))
        prices = sorted(float(p) for p in db.execute(query).scalars())
        if not prices:
            skipped.append(category)
            continue
        picks["saver"].append({"category": category, "price": prices[0]})
        picks["recommended"].append({"category": category, "price": statistics.median_low(prices)})
        picks["premium"].append({"category": category, "price": prices[-1]})
    return {
        "tiers": [
            {"name": name, "total": round(sum(i["price"] for i in items), 2), "items": items}
            for name, items in picks.items()
        ],
        "skipped": skipped,
    }


def generate_recommendation(
    db: Session,
    *,
    room: RoomModel,
    detected_style: str,
    preferred_style: str,
    preferred_colors: list[str],
    budget: float,
    currency: str = "INR",
    excluded_catalog_ids: list[int] | None = None,
    forced_keep_ids: list[int] | None = None,
    drop_lowest_priority_categories: int = 0,
    add_extra_categories: int = 0,
    forced_categories: list[str] | None = None,
    style_affinity: dict[str, int] | None = None,
    category_affinity: dict[str, int] | None = None,
    user_keep_categories: list[str] | None = None,
    user_replace_categories: list[str] | None = None,
) -> RecommendationResult:
    """`excluded_catalog_ids`/`forced_keep_ids`/`drop_lowest_priority_categories`/
    `add_extra_categories`/`forced_categories` exist for the D024 feedback
    loop (backend/services/pipeline_stages.py reads the latest Feedback row
    and passes these through) — a fresh, first-time call simply omits them.

    `add_extra_categories` (D024 extension, 2026-10-14 — "more furniture"
    feedback): the symmetric inverse of `drop_lowest_priority_categories`.
    Pulls in N categories beyond this room type's own list, in
    ALL_CATEGORIES_PRIORITY order, skipping any already needed or already
    covered by existing furniture.

    `forced_categories` (D024 extension, 2026-10-14 — e.g. "I need storage
    space"): explicitly-requested categories that get recommended as a
    genuinely ADDITIONAL item even if the room already has one in that
    category — a direct request like this is a real, standalone ask, not
    just a gap to fill, so it's never skipped as "already covered".

    `style_affinity`/`category_affinity` (2026-10-28, cross-session
    personalization): the calling user's historical counts — see
    ai.recommendation.personalization. Omitted (None) for a user with no
    history yet; every candidate then scores a neutral 0.5 affinity, so a
    new user's first design is unaffected by this feature.

    `user_keep_categories`/`user_replace_categories` (2026-11-09, upfront
    room customization — see backend/models/session.py's new columns):
    explicit, per-category user intent, overriding the automatic
    room-level `style_mismatch` heuristic below. "Keep my wardrobe even
    though the room doesn't match my preferred style" and "get me something
    new for this category even though the room's overall style already
    matches" were previously impossible to express — only a single
    room-wide style-match signal decided every covered category's fate. A
    category in BOTH lists (shouldn't happen from the wizard UI, but isn't
    validated here) resolves to "keep" — never silently replacing something
    the user asked to keep.

    Bug fixed 2026-11-09: for a REAL photo upload, a detected item never
    becomes part of `room.existing_furniture` unless the user separately
    confirmed its real geometry (no depth info in a 2D photo otherwise) — so
    its category sits in `needed`, not `covered`/`mismatched`, and a
    `user_keep_categories` entry that only touched `mismatched` had no
    effect at all: a "keep" choice still silently got a brand-new item
    recommended. `user_keep_categories` must also be excluded from `needed`
    directly for this to actually suppress a recommendation when nothing
    is modeled as existing furniture yet. `user_replace_categories` needs
    no equivalent fix: an uncovered category already gets a new item
    recommended (action "add") regardless of this feature — and "add" is
    the honest label here, since nothing concrete is actually being removed
    from the (unconfirmed) room model for a "replace" claim to describe."""
    excluded_catalog_ids = set(excluded_catalog_ids or [])
    forced_keep_ids = list(forced_keep_ids or [])
    categories, mismatched = plan_categories(
        room, detected_style, preferred_style,
        drop_lowest_priority_categories=drop_lowest_priority_categories,
        add_extra_categories=add_extra_categories, forced_categories=forced_categories,
        user_keep_categories=user_keep_categories, user_replace_categories=user_replace_categories,
    )
    category_budgets = allocate_budget(budget, categories)

    free_area_cm2 = room.area_cm2 * (room.free_space_ratio if room.free_space_ratio is not None else DEFAULT_FREE_SPACE_RATIO)

    scored_items: list[ScoredItem] = []
    replaced_existing_labels: list[str] = []
    for category in categories:
        action = "replace" if category in mismatched else "add"
        best = best_for_category(
            db, category=category, category_budget=category_budgets[category], room=room,
            preferred_style=preferred_style, detected_style=detected_style, preferred_colors=preferred_colors,
            free_area_cm2=free_area_cm2, currency=currency, excluded_ids=excluded_catalog_ids, action=action,
            replacing_labels=mismatched.get(category), style_affinity=style_affinity, category_affinity=category_affinity,
        )
        if best is not None:
            scored_items.append(best)
            if action == "replace":
                replaced_existing_labels.extend(mismatched[category])

    # D024 feedback loop: honor explicit "keep" requests even if the item
    # wouldn't have won its category on score alone, or belongs to a
    # category not otherwise being recommended this iteration.
    for keep_id in forced_keep_ids:
        kept_candidate = db.get(FurnitureCatalogItem, keep_id)
        if kept_candidate is None:
            continue
        category_budget = category_budgets.get(kept_candidate.category, budget * 0.1)
        principles = _retrieve_category_principles(db, room, kept_candidate.category, preferred_style)
        kept_scored = _score_candidate(
            db, kept_candidate, category=kept_candidate.category, category_budget=category_budget,
            room=room, preferred_style=preferred_style, detected_style=detected_style,
            preferred_colors=preferred_colors, free_area_cm2=free_area_cm2, currency=currency,
            principles=principles, action="keep",
            style_affinity=style_affinity, category_affinity=category_affinity,
        )
        existing_same_category = next((i for i in scored_items if i.category == kept_candidate.category), None)
        if existing_same_category is not None:
            scored_items.remove(existing_same_category)
            if existing_same_category.action == "replace":
                for label in mismatched.get(kept_candidate.category, []):
                    if label in replaced_existing_labels:
                        replaced_existing_labels.remove(label)
        scored_items.append(kept_scored)

    total_cost = sum(float(i.catalog_item.price) for i in scored_items)
    palette = {
        "preferred_colors": preferred_colors,
        "chosen_item_colors": [i.catalog_item.color for i in scored_items],
    }

    return RecommendationResult(
        items=scored_items,
        total_cost=total_cost,
        budget=budget,
        within_budget=total_cost <= budget,
        palette=palette,
        replaced_existing_labels=replaced_existing_labels,
    )
