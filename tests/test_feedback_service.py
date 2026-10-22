"""
Feedback text-parsing tests (decision D024). Exercises the rule-based path
directly (no Gemini key needed) since that's the guaranteed-available
default; Gemini is exercised (if at all) only when GEMINI_API_KEY is set —
see test_parse_feedback_falls_back_when_no_key_configured.
"""
from __future__ import annotations

import backend.services.feedback_service as feedback_service
from backend.services.feedback_service import parse_feedback

ITEMS = [
    {"catalog_item": {"id": 1, "name": "Platform Bed Frame (Queen)"}},
    {"catalog_item": {"id": 2, "name": "Paper Lantern Pendant Light"}},
    {"catalog_item": {"id": 3, "name": "Monstera Plant + Ceramic Pot"}},
]


def test_keep_and_remove_in_the_same_sentence():
    deltas = parse_feedback("Keep the bed frame but remove the lantern light", ITEMS, current_budget=60000)
    assert deltas["keep_item_ids"] == [1]
    assert deltas["remove_item_ids"] == [2]


def test_style_shift_detected():
    deltas = parse_feedback("I don't like this style, make it more minimalist", ITEMS, current_budget=60000)
    assert deltas["style_shift"] == "Minimalist"


def test_cheaper_reduces_budget_by_fixed_fraction():
    deltas = parse_feedback("reduce cost please", ITEMS, current_budget=60000)
    assert deltas["budget_delta"] == -9000.0  # 15% of 60000, documented fixed heuristic


def test_pricier_increases_budget():
    deltas = parse_feedback("I want a bigger budget", ITEMS, current_budget=40000)
    assert deltas["budget_delta"] == 6000.0


def test_crowding_shift_less():
    deltas = parse_feedback("make the room less crowded", ITEMS, current_budget=50000)
    assert deltas["crowding_shift"] == "less"


def test_crowding_shift_more():
    deltas = parse_feedback("add more furniture please", ITEMS, current_budget=50000)
    assert deltas["crowding_shift"] == "more"


def test_unrecognized_feedback_returns_empty_deltas_not_a_crash():
    deltas = parse_feedback("I prefer design 2", ITEMS, current_budget=50000)
    assert deltas["keep_item_ids"] == []
    assert deltas["remove_item_ids"] == []
    assert deltas["style_shift"] is None
    assert deltas["budget_delta"] is None


def test_parse_feedback_falls_back_when_no_key_configured():
    # gemini_api_key=None must never raise or hang — falls straight to rules.
    deltas = parse_feedback("remove the plant", ITEMS, current_budget=50000, gemini_api_key=None)
    assert deltas["remove_item_ids"] == [3]


def test_item_name_with_parenthetical_qualifier_still_matches():
    # Regression guard: "(Queen)" must not become the match keyword.
    deltas = parse_feedback("please keep the bed", ITEMS, current_budget=50000)
    assert 1 in deltas["keep_item_ids"]


def test_wall_color_detected():
    deltas = parse_feedback("change the wall paint to red", ITEMS, current_budget=50000)
    assert deltas["wall_color"] == "red"


def test_wall_color_none_without_the_word_wall():
    # "red" alone isn't enough — must be paired with "wall" to be unambiguous.
    deltas = parse_feedback("I want a red sofa", ITEMS, current_budget=50000)
    assert deltas["wall_color"] is None


def test_wall_color_none_when_no_recognized_color_word():
    deltas = parse_feedback("make the walls look nicer", ITEMS, current_budget=50000)
    assert deltas["wall_color"] is None


def test_requested_category_storage_synonyms_map_to_cabinet():
    assert parse_feedback("i require storage space", ITEMS, current_budget=50000)["requested_categories"] == ["cabinet"]
    assert parse_feedback("I need a wardrobe", ITEMS, current_budget=50000)["requested_categories"] == ["cabinet"]
    assert parse_feedback("more closet space please", ITEMS, current_budget=50000)["requested_categories"] == ["cabinet"]


def test_requested_category_bed():
    # The gap that surfaced the need to generalize storage_requested into a
    # general mechanism (2026-10-14): "I need a bed" previously matched
    # nothing at all.
    deltas = parse_feedback("I need a bed", ITEMS, current_budget=50000)
    assert deltas["requested_categories"] == ["bed"]


def test_requested_categories_false_by_default():
    deltas = parse_feedback("make it more industrial", ITEMS, current_budget=50000)
    assert deltas["requested_categories"] == []


def test_like_an_existing_item_does_not_trigger_a_request():
    # "like" is deliberately not a request verb — "I like the X" is a
    # remark about an already-recommended item, not a request for another.
    deltas = parse_feedback("I like the lantern light", ITEMS, current_budget=50000)
    assert deltas["requested_categories"] == []


def test_storage_request_does_not_also_trigger_generic_crowding_more():
    # Regression guard (2026-10-14): "add more storage space" matches the
    # generic \badd more\b crowding pattern too, but that phrase is
    # specifically about storage, not a second, unrelated signal.
    deltas = parse_feedback("add more storage space", ITEMS, current_budget=50000)
    assert deltas["requested_categories"] == ["cabinet"]
    assert deltas["crowding_shift"] is None


def test_crowding_shift_more_still_works_without_a_specific_category():
    deltas = parse_feedback("add more furniture please", ITEMS, current_budget=50000)
    assert deltas["crowding_shift"] == "more"
    assert deltas["requested_categories"] == []


# --- Broadened phrasing coverage (2026-10-22): the parser's existing fields,
# just recognizing more of the ways a person actually phrases the same
# requests, found via the user reporting the feedback box missed too much.

def test_style_shift_without_more_like_or_prefer():
    # "make it more industrial" already worked; "make it industrial" (no
    # "more") previously did not match at all.
    assert parse_feedback("make it industrial", ITEMS, current_budget=50000)["style_shift"] == "Industrial"
    assert parse_feedback("switch to minimalist", ITEMS, current_budget=50000)["style_shift"] == "Minimalist"
    assert parse_feedback("change this to modern", ITEMS, current_budget=50000)["style_shift"] == "Modern"


def test_budget_phrasings_without_the_word_cheaper_or_expensive():
    assert parse_feedback("this is way too pricey", ITEMS, current_budget=60000)["budget_delta"] == -9000.0
    assert parse_feedback("I can't afford this", ITEMS, current_budget=60000)["budget_delta"] == -9000.0
    assert parse_feedback("let's splurge a bit", ITEMS, current_budget=40000)["budget_delta"] == 6000.0


def test_crowding_phrasings_without_the_word_crowded_or_furniture():
    assert parse_feedback("it feels so cramped in here", ITEMS, current_budget=50000)["crowding_shift"] == "less"
    assert parse_feedback("the room feels empty", ITEMS, current_budget=50000)["crowding_shift"] == "more"


def test_requested_category_without_need_want_or_more():
    assert parse_feedback("there's no chair in here", ITEMS, current_budget=50000)["requested_categories"] == ["chair"]
    assert parse_feedback("missing a rug in here", ITEMS, current_budget=50000)["requested_categories"] == ["rug"]


def test_requested_category_put_phrasing():
    # Reported live (2026-10-22): "put a rug on floor" went unrecognized —
    # only "put in" was covered, not bare "put".
    assert parse_feedback("put a rug on floor", ITEMS, current_budget=50000)["requested_categories"] == ["rug"]
    assert parse_feedback("put a rug down", ITEMS, current_budget=50000)["requested_categories"] == ["rug"]


# --- LLM fallback chain (2026-10-22): Gemini first (free), OpenAI second
# (paid, only when Gemini is unavailable), rules last. These monkeypatch the
# parse functions themselves — never a real network call, paid or not.

def test_openai_used_only_when_gemini_is_unavailable(monkeypatch):
    monkeypatch.setattr(feedback_service, "_gemini_parse", lambda *a, **k: None)
    monkeypatch.setattr(
        feedback_service, "_openai_parse", lambda *a, **k: {**feedback_service._empty_deltas(), "notes": "from openai"}
    )
    deltas = parse_feedback("anything", ITEMS, 50000, gemini_api_key="g", openai_api_key="o")
    assert deltas["notes"] == "from openai"


def test_openai_not_called_when_gemini_succeeds(monkeypatch):
    monkeypatch.setattr(
        feedback_service, "_gemini_parse", lambda *a, **k: {**feedback_service._empty_deltas(), "notes": "from gemini"}
    )
    called = []
    monkeypatch.setattr(feedback_service, "_openai_parse", lambda *a, **k: called.append(1))
    deltas = parse_feedback("anything", ITEMS, 50000, gemini_api_key="g", openai_api_key="o")
    assert deltas["notes"] == "from gemini"
    assert called == []


def test_rule_based_fallback_when_both_llms_unavailable(monkeypatch):
    monkeypatch.setattr(feedback_service, "_gemini_parse", lambda *a, **k: None)
    monkeypatch.setattr(feedback_service, "_openai_parse", lambda *a, **k: None)
    deltas = parse_feedback("reduce cost please", ITEMS, 60000, gemini_api_key="g", openai_api_key="o")
    assert deltas["budget_delta"] == -9000.0


def test_keep_and_remove_without_the_bare_verb():
    deltas = parse_feedback("retain the bed frame but take out the lantern light", ITEMS, current_budget=50000)
    assert deltas["keep_item_ids"] == [1]
    assert deltas["remove_item_ids"] == [2]
