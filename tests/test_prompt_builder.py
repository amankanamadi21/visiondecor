"""
D023 layout->prompt translator tests. The key regression guard is against
circular references (two new items describing each other), which is a real
bug this module used to have.
"""
from __future__ import annotations

import pytest

from ai.layout_optimization.optimizer import PlacementSpec, optimize_layout
from ai.room_analysis.fixtures import FIXTURES
from ai.visualization.prompt_builder import _article_for, build_edit_prompt, build_refinement_prompt

# Deliberately modest sizes — must fit comfortably in the smallest fixture
# (study_room_industrial, 260x300cm, already containing an existing desk).
# This test is about the generated prompt text, not optimizer feasibility
# limits (covered separately in test_layout_optimization.py).
SPECS = [
    PlacementSpec(label="Glass Coffee Table", width_cm=70, depth_cm=45, height_cm=40, category="table"),
    PlacementSpec(label="Arc Floor Lamp", width_cm=30, depth_cm=30, height_cm=165, category="lighting"),
    PlacementSpec(label="Small Area Rug", width_cm=90, depth_cm=60, height_cm=1, category="rug"),
]


@pytest.mark.parametrize("fixture_name", sorted(FIXTURES))
def test_prompt_mentions_style_and_no_crash(fixture_name):
    fixture = FIXTURES[fixture_name]
    result = optimize_layout(fixture.room, SPECS, iterations=300)
    all_items = [*fixture.room.existing_furniture, *result.placed_items]
    prompt = build_edit_prompt(fixture.room, all_items, style="Modern")
    assert "Modern" in prompt
    assert prompt.endswith(".")


def test_no_circular_new_item_references():
    fixture = FIXTURES["living_room_modern_cluttered"]
    result = optimize_layout(fixture.room, SPECS, iterations=300)
    all_items = [*fixture.room.existing_furniture, *result.placed_items]
    prompt = build_edit_prompt(fixture.room, all_items, style="Contemporary")

    new_labels = {"glass coffee table", "arc floor lamp", "small area rug"}
    for label in new_labels:
        others = new_labels - {label}
        for other in others:
            assert f"{label} near the {other}" not in prompt.lower()


def test_existing_items_are_mentioned_as_kept():
    fixture = FIXTURES["bedroom_small_scandinavian"]
    result = optimize_layout(fixture.room, SPECS[:1], iterations=200)
    all_items = [*fixture.room.existing_furniture, *result.placed_items]
    prompt = build_edit_prompt(fixture.room, all_items, style="Scandinavian")
    assert "Old Wardrobe" in prompt
    assert "keep" in prompt.lower()


def test_no_full_room_redecorate_instruction():
    # Regression guard (2026-09-18): a real user's uploaded photo came back
    # as an unrecognizable room because this prompt used to lead with
    # "Redecorate this room in {style} style" — an instruction to restyle
    # everything, not just the actual recommended changes. See PLAN.md.
    fixture = FIXTURES["bedroom_small_scandinavian"]
    result = optimize_layout(fixture.room, SPECS[:1], iterations=200)
    all_items = [*fixture.room.existing_furniture, *result.placed_items]
    prompt = build_edit_prompt(fixture.room, all_items, style="Scandinavian")
    assert "redecorate" not in prompt.lower()
    assert "except" in prompt.lower()


def test_replace_wording_for_a_replaced_item():
    fixture = FIXTURES["bedroom_small_scandinavian"]
    result = optimize_layout(fixture.room, SPECS[:1], iterations=200)
    # fixture.room.existing_furniture no longer includes "Old Wardrobe" here —
    # simulating what pipeline_stages.py does once a category is replaced.
    remaining_existing = [f for f in fixture.room.existing_furniture if f.label != "Old Wardrobe"]
    new_item = result.placed_items[0]
    new_item.catalog_item_id = 999
    all_items = [*remaining_existing, new_item]
    prompt = build_edit_prompt(
        fixture.room, all_items, style="Industrial", replaces_by_catalog_id={999: ["Old Wardrobe"]}
    )
    assert "Replace the existing Old Wardrobe with" in prompt
    assert "Add a" not in prompt  # the replaced item must use "Replace", not "Add"


def test_wall_color_adds_explicit_instruction_and_excludes_walls_from_kept_list():
    fixture = FIXTURES["bedroom_small_scandinavian"]
    result = optimize_layout(fixture.room, SPECS[:1], iterations=200)
    all_items = [*fixture.room.existing_furniture, *result.placed_items]
    prompt = build_edit_prompt(fixture.room, all_items, style="Scandinavian", wall_color="red")
    assert "Paint the walls red" in prompt
    # The leading "keep everything unchanged" sentence must not also claim
    # walls stay the same color — that would directly contradict the
    # explicit instruction above.
    assert "same walls" not in prompt.lower()


def test_no_wall_color_instruction_when_not_requested():
    fixture = FIXTURES["bedroom_small_scandinavian"]
    result = optimize_layout(fixture.room, SPECS[:1], iterations=200)
    all_items = [*fixture.room.existing_furniture, *result.placed_items]
    prompt = build_edit_prompt(fixture.room, all_items, style="Scandinavian")
    assert "paint the walls" not in prompt.lower()


def test_palette_included_when_provided():
    fixture = FIXTURES["office_contemporary_empty"]
    result = optimize_layout(fixture.room, SPECS[:1], iterations=200)
    all_items = [*fixture.room.existing_furniture, *result.placed_items]
    prompt = build_edit_prompt(
        fixture.room, all_items, style="Contemporary", palette={"preferred_colors": ["charcoal", "white"]}
    )
    assert "charcoal" in prompt and "white" in prompt


@pytest.mark.parametrize(
    "label,expected",
    [("Arc Floor Lamp", "an"), ("Ottoman", "an"), ("Sofa", "a"), ("TV Console Unit", "a")],
)
def test_article_selection(label, expected):
    assert _article_for(label) == expected


# --- build_refinement_prompt (2026-10-28) — chains onto a previously
# generated image instead of re-describing the whole room every time ---


def test_refinement_prompt_omits_items_already_in_the_previous_image():
    fixture = FIXTURES["bedroom_small_scandinavian"]
    result = optimize_layout(fixture.room, SPECS, iterations=300)
    all_items = [*fixture.room.existing_furniture, *result.placed_items]
    previous_ids = {item.catalog_item_id for item in result.placed_items}  # everything already rendered once

    prompt = build_refinement_prompt(fixture.room, all_items, previous_ids, [], style="Scandinavian")

    for item in result.placed_items:
        assert f"add {_article_for(item.label)} {item.label.lower()}" not in prompt.lower()
    assert "already been edited once" in prompt.lower()


def test_refinement_prompt_describes_only_the_newly_added_item():
    fixture = FIXTURES["bedroom_small_scandinavian"]
    result = optimize_layout(fixture.room, SPECS, iterations=300)
    for i, item in enumerate(result.placed_items):
        item.catalog_item_id = 100 + i  # SPECS don't carry real catalog ids — give each a distinct one
    all_items = [*fixture.room.existing_furniture, *result.placed_items]
    # Everything except the first placed item was already in the previous image.
    previous_ids = {item.catalog_item_id for item in result.placed_items[1:]}

    prompt = build_refinement_prompt(fixture.room, all_items, previous_ids, [], style="Scandinavian")

    assert result.placed_items[0].label.lower() in prompt.lower()
    for item in result.placed_items[1:]:
        assert f"add {_article_for(item.label)} {item.label.lower()}" not in prompt.lower()


def test_refinement_prompt_mentions_removed_items():
    fixture = FIXTURES["bedroom_small_scandinavian"]
    result = optimize_layout(fixture.room, SPECS, iterations=300)
    all_items = [*fixture.room.existing_furniture, *result.placed_items]
    previous_ids = {item.catalog_item_id for item in result.placed_items}

    prompt = build_refinement_prompt(
        fixture.room, all_items, previous_ids, ["Old Floor Lamp"], style="Scandinavian"
    )

    assert "remove the old floor lamp" in prompt.lower()


def test_refinement_prompt_never_says_redecorate():
    fixture = FIXTURES["bedroom_small_scandinavian"]
    result = optimize_layout(fixture.room, SPECS, iterations=300)
    all_items = [*fixture.room.existing_furniture, *result.placed_items]
    prompt = build_refinement_prompt(fixture.room, all_items, set(), [], style="Scandinavian")
    assert "redecorate" not in prompt.lower()
    # Explicitly told NOT to restart from scratch — the opposite instruction
    # of a from-scratch prompt, not an absence of the phrase.
    assert "do not start over" in prompt.lower()
