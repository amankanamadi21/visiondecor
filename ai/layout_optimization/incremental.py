"""
Incremental layout for chat-style refinement (2026-12-02).

A feedback round must not move furniture the user didn't ask about. Items that
stay keep their exact position and rotation; an item that replaces another
takes the old one's spot when it fits there safely; only genuinely new items
are placed by the optimizer, with everything else treated as fixed.
"""
from __future__ import annotations

import dataclasses

from ai.layout_optimization.constraints import check_all_hard_constraints
from ai.layout_optimization.optimizer import (
    OptimizationResult, PlacementSpec, candidate_is_feasible, optimize_layout,
)
from ai.layout_optimization.scoring import compute_layout_score
from ai.room_analysis.room_model import FurnitureItem, RoomModel


def incremental_layout(
    room: RoomModel,
    existing: list[FurnitureItem],
    kept: list[FurnitureItem],
    swaps: list[tuple[FurnitureItem, PlacementSpec]],
    new_specs: list[PlacementSpec],
    *,
    seed: int = 42,
) -> OptimizationResult:
    """`existing`: the room's own furniture as placed last time. `kept`: last
    time's recommended items that stay, at their old positions. `swaps`: (old
    placed item, spec of its replacement). Raises LayoutInfeasibleError when a
    new item cannot fit anywhere."""
    base_room = dataclasses.replace(room, existing_furniture=list(existing))
    placed: list[FurnitureItem] = list(kept)

    for old, spec in swaps:
        candidate = FurnitureItem(
            label=spec.label, width_cm=spec.width_cm, depth_cm=spec.depth_cm, height_cm=spec.height_cm,
            x_cm=old.x_cm, y_cm=old.y_cm, rotation_deg=old.rotation_deg,
            catalog_item_id=spec.catalog_item_id, category=spec.category,
        )
        if candidate_is_feasible(base_room, candidate, placed):
            placed.append(candidate)
        else:
            new_specs = [*new_specs, spec]  # doesn't fit in the old spot: place it like a new item

    if new_specs:
        # Everything already placed is an obstacle the optimizer must work around.
        fixed = [dataclasses.replace(i, is_existing=True) for i in placed]
        frozen_room = dataclasses.replace(room, existing_furniture=[*existing, *fixed])
        result = optimize_layout(frozen_room, new_specs, seed=seed)
        placed.extend(dataclasses.replace(i, is_existing=False) for i in result.placed_items)
        iterations, algorithm = result.iterations_run, result.algorithm
    else:
        iterations, algorithm = 0, "kept"

    return OptimizationResult(
        placed_items=placed,
        score=compute_layout_score(base_room, placed),
        constraints_satisfied=check_all_hard_constraints(base_room, placed),
        iterations_run=iterations,
        seed=seed,
        algorithm=algorithm,
    )
