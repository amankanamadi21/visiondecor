"""
Chat-style refinement (2026-12-02, user request: "when I ask to add a TV it
changes the full room; it should only make the change I ask for").

Every earlier feedback round re-ran the whole recommendation, so products the
user never mentioned could be swapped. This module starts from the previous
iteration's products instead and applies only what the feedback asks for:

- remove / keep named items;
- add a requested category ("add a TV") as one extra product;
- "less crowded" removes the single lowest-priority item, "more furniture"
  adds one item from the next category not already in the design;
- a style change replaces only the items that don't carry the new style;
- a lower budget replaces the most expensive items with cheaper ones in the
  same category, one at a time, only until the design fits the budget.

Everything else is carried over unchanged, including each item's score and
reason. Each change is also described in a short sentence for the chat reply.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ai.recommendation.needs import ALL_CATEGORIES_PRIORITY, ROOM_TYPE_CATEGORIES, allocate_budget
from ai.recommendation.scoring import (
    AFFINITY_WEIGHT, BUDGET_WEIGHT, COLOR_WEIGHT, DEFAULT_FREE_SPACE_RATIO, SPACE_WEIGHT, STYLE_WEIGHT,
    ScoredItem, best_for_category,
)
from ai.room_analysis.room_model import RoomModel


@dataclass
class PreviousItem:
    catalog_item: object  # FurnitureCatalogItem
    category: str
    action: str
    score_breakdown: dict
    rationale: str


@dataclass
class RefineResult:
    items: list[ScoredItem]
    total_cost: float
    budget: float
    within_budget: bool
    palette: dict
    # old catalog id -> the item that took its place (keeps its spot in the layout)
    swaps: dict[int, ScoredItem] = field(default_factory=dict)
    added: list[ScoredItem] = field(default_factory=list)
    removed: list[object] = field(default_factory=list)  # FurnitureCatalogItem
    picture_additions: list[str] = field(default_factory=list)  # not in the catalog: image only
    changes: list[str] = field(default_factory=list)  # one sentence per change, for the chat reply

    @property
    def catalog_changed(self) -> bool:
        return bool(self.swaps or self.added or self.removed)


def _money(currency: str, amount: float) -> str:
    symbol = "₹" if currency == "INR" else f"{currency} "
    return f"{symbol}{amount:,.0f}"


def _carried(prev: PreviousItem) -> ScoredItem:
    b = prev.score_breakdown or {}
    total = (
        STYLE_WEIGHT * b.get("style_match", 0) + COLOR_WEIGHT * b.get("color_match", 0)
        + BUDGET_WEIGHT * b.get("budget_fit", 0) + SPACE_WEIGHT * b.get("space_fit", 0)
        + AFFINITY_WEIGHT * b.get("affinity", 0.5)
    )
    return ScoredItem(
        catalog_item=prev.catalog_item, category=prev.category, score_breakdown=dict(b),
        total_score=total, rationale=prev.rationale, category_budget=0.0, action=prev.action,
    )


def refine_recommendation(
    db,
    *,
    room: RoomModel,
    room_type: str,
    detected_style: str,
    preferred_style: str,
    preferred_colors: list[str],
    budget: float,
    currency: str,
    previous_items: list[PreviousItem],
    deltas: dict,
    style_affinity: dict | None = None,
    category_affinity: dict | None = None,
) -> RefineResult:
    items = [_carried(p) for p in previous_items]
    result = RefineResult(items=items, total_cost=0.0, budget=budget, within_budget=True, palette={})
    free_area_cm2 = room.area_cm2 * (room.free_space_ratio if room.free_space_ratio is not None else DEFAULT_FREE_SPACE_RATIO)

    def ids() -> set[int]:
        return {i.catalog_item.id for i in items}

    def pick(category: str, *, action: str = "add", max_price=None, require_style=None, exclude=()):
        shares = allocate_budget(budget, sorted({i.category for i in items} | {category}))
        return best_for_category(
            db, category=category, category_budget=shares.get(category, 0.0), room=room,
            preferred_style=preferred_style, detected_style=detected_style, preferred_colors=preferred_colors,
            free_area_cm2=free_area_cm2, currency=currency, excluded_ids=ids() | set(exclude), action=action,
            style_affinity=style_affinity, category_affinity=category_affinity,
            max_price=max_price, require_style=require_style,
        )

    def swap(old: ScoredItem, new: ScoredItem) -> None:
        items[items.index(old)] = new
        if old in result.added:  # added earlier in this same round: it simply becomes the new one
            result.added[result.added.index(old)] = new
            return
        # keyed by the item that was in the previous iteration, even if swapped twice this round
        original_id = next((k for k, v in result.swaps.items() if v is old), old.catalog_item.id)
        result.swaps[original_id] = new

    # 1. explicit removals
    for remove_id in deltas.get("remove_item_ids") or []:
        target = next((i for i in items if i.catalog_item.id == remove_id), None)
        if target is not None:
            items.remove(target)
            result.removed.append(target.catalog_item)
            result.changes.append(f"Removed the {target.catalog_item.name}.")

    # 2. explicit keeps change nothing (everything not mentioned is kept anyway)
    for keep_id in deltas.get("keep_item_ids") or []:
        target = next((i for i in items if i.catalog_item.id == keep_id), None)
        if target is not None:
            result.changes.append(f"Kept the {target.catalog_item.name}.")

    # 3. requested categories: one extra product each
    for category in deltas.get("requested_categories") or []:
        chosen = pick(category)
        if chosen is None:
            label = "a TV" if category == "tv" else f"a {category}"
            result.picture_additions.append(label)
            result.changes.append(f"There's no {category} in our catalogue, so I added {label} to the picture only (no price or shopping-list entry).")
            continue
        items.append(chosen)
        result.added.append(chosen)
        result.changes.append(f"Added the {chosen.catalog_item.name} ({_money(currency, float(chosen.catalog_item.price))}).")

    # 4. crowding
    if deltas.get("crowding_shift") == "less" and items:
        def priority(i: ScoredItem) -> int:
            return ALL_CATEGORIES_PRIORITY.index(i.category) if i.category in ALL_CATEGORIES_PRIORITY else len(ALL_CATEGORIES_PRIORITY)
        target = max(items, key=priority)
        items.remove(target)
        result.removed.append(target.catalog_item)
        result.changes.append(f"Removed the {target.catalog_item.name} to open up the room.")
    elif deltas.get("crowding_shift") == "more":
        present = {i.category for i in items}
        order = ROOM_TYPE_CATEGORIES.get(room_type, ROOM_TYPE_CATEGORIES["other"]) + ALL_CATEGORIES_PRIORITY
        for category in order:
            if category in present or category == "tv":
                continue
            chosen = pick(category)
            if chosen is not None:
                items.append(chosen)
                result.added.append(chosen)
                result.changes.append(f"Added the {chosen.catalog_item.name} ({_money(currency, float(chosen.catalog_item.price))}) to fill the room.")
                break

    # 5. style change: replace only items that don't carry the new style
    new_style = deltas.get("style_shift")
    if new_style:
        unchanged = 0
        for old in list(items):
            if new_style in (old.catalog_item.style_tags or []):
                unchanged += 1
                continue
            chosen = pick(old.category, action="add", require_style=new_style, exclude={old.catalog_item.id})
            if chosen is None:
                result.changes.append(f"Kept the {old.catalog_item.name}: there's no {new_style} {old.category} in our catalogue.")
                continue
            swap(old, chosen)
            result.changes.append(f"Swapped the {old.catalog_item.name} for the {new_style} {chosen.catalog_item.name}.")
        if unchanged:
            result.changes.append(f"{unchanged} item{'s' if unchanged != 1 else ''} already suited {new_style} and stayed.")

    # 6. lower budget: replace the priciest items, one at a time, until it fits
    if (deltas.get("budget_delta") or 0) < 0:
        tried: set[int] = set()
        while sum(float(i.catalog_item.price) for i in items) > budget:
            candidates = sorted((i for i in items if i.catalog_item.id not in tried), key=lambda i: float(i.catalog_item.price), reverse=True)
            if not candidates:
                break
            old = candidates[0]
            tried.add(old.catalog_item.id)
            chosen = pick(old.category, max_price=float(old.catalog_item.price), exclude={old.catalog_item.id})
            if chosen is None:
                continue
            tried.add(chosen.catalog_item.id)
            swap(old, chosen)
            saved = float(old.catalog_item.price) - float(chosen.catalog_item.price)
            result.changes.append(
                f"Swapped the {old.catalog_item.name} for the cheaper {chosen.catalog_item.name} (saves {_money(currency, saved)})."
            )
        result.changes.append(f"Budget is now {_money(currency, budget)}.")
    elif (deltas.get("budget_delta") or 0) > 0:
        result.changes.append(
            f"Budget raised to {_money(currency, budget)}. Nothing had to change; tell me which piece to upgrade."
        )

    # 7. picture-only edits
    for phrase in deltas.get("custom_additions") or []:
        result.picture_additions.append(phrase)
        result.changes.append(f"Added {phrase} to the picture only. It isn't in our catalogue, so it has no price or shopping-list entry.")
    for phrase in deltas.get("picture_removals") or []:
        result.changes.append(f"Removed {phrase} from the picture.")
    if deltas.get("wall_color"):
        result.changes.append(f"Painted the walls {deltas['wall_color']}.")

    result.items = items
    result.total_cost = sum(float(i.catalog_item.price) for i in items)
    result.within_budget = result.total_cost <= budget
    result.palette = {"preferred_colors": preferred_colors, "chosen_item_colors": [i.catalog_item.color for i in items]}
    return result
