"""
Feedback text parsing (decision D024): Gemini-primary, OpenAI-secondary
(paid, only when Gemini's free tier is unavailable), rule-based last resort.

Both paths produce the SAME structured schema:
    {
      "keep_item_ids": [int, ...],      # catalog_item_id the user wants kept next iteration
      "remove_item_ids": [int, ...],    # catalog_item_id the user wants excluded next iteration
      "style_shift": "<FR-3 style name>" | None,
      "budget_delta": float | None,     # added to (or subtracted from) the current budget
      "crowding_shift": "less" | "more" | None,
      "wall_color": str | None,         # e.g. "red" — only ever affects the visualization prompt
                                         # (ai/visualization/prompt_builder.py); there is no "wall"
                                         # catalog item, so this has no effect on recommendation/
                                         # layout scoring at all — added 2026-09-18 after a user's
                                         # "change the wall paint to red" feedback correctly, but
                                         # unhelpfully, produced "no specific change was detected."
      "requested_categories": [str, ...],  # e.g. ["bed"] — categories explicitly asked for
                                         # ("I need a bed", "I need storage space"), forced into
                                         # the recommendation even if the category already exists
                                         # (see generate_recommendation's forced_categories) — a
                                         # direct ask is a real, standalone request, not a gap to
                                         # silently treat as already satisfied. Added 2026-10-14,
                                         # first as a narrow storage_requested bool (after "I need
                                         # storage space" went unrecognized), generalized the same
                                         # day after "I need a bed" hit the identical gap — reuses
                                         # ai.recommendation.needs.CATEGORY_KEYWORDS so every
                                         # catalog category can be requested this way, not just one.
      "notes": str,                     # anything the parser recognized but didn't structure
    }

Hard boundary (unchanged from D007a/D024): neither path ever decides prices,
never invents a catalog item that wasn't already recommended, and never
touches any model weights. This function only produces DELTAS; applying
them (backend/services/pipeline_stages.py) is separate, deterministic code.
"""
from __future__ import annotations

import json
import logging
import re

from ai.recommendation.needs import CATEGORY_KEYWORDS

logger = logging.getLogger("visiondecor.feedback")

FR3_STYLES = ["Modern", "Minimalist", "Contemporary", "Traditional", "Industrial", "Scandinavian"]

_CHEAPER_PATTERNS = [
    r"\bcheaper\b", r"\breduce (the )?cost\b", r"\blower (the )?budget\b", r"\bless expensive\b",
    r"\bspend less\b", r"\btoo (expensive|pricey|costly)\b", r"\bcan'?t afford\b", r"\bcut (the|my) budget\b",
    r"\btrim (the|my) budget\b", r"\bbring down the (price|cost)\b", r"\bsave (some )?money\b",
    r"\bmore budget.?friendly\b", r"\bcost less\b",
]
_PRICIER_PATTERNS = [
    r"\bmore expensive\b", r"\bincrease (the )?budget\b", r"\bbigger budget\b", r"\bspend more\b",
    r"\bsplurge\b", r"\bgo all out\b", r"\bhigher(-| )end\b", r"\bnicer (stuff|furniture|pieces)\b",
    r"\bI (can|could) afford more\b",
]
_LESS_CROWDED_PATTERNS = [
    r"\bless crowded\b", r"\bmore open\b", r"\bmore space\b", r"\btoo (much|many)\b", r"\bless cluttered\b",
    r"\bfeels?\b.{0,15}\b(cramped|packed|tight|cluttered)\b", r"\btoo (cramped|packed|tight|cluttered)\b",
    r"\bsimplify\b", r"\bminimi[sz]e clutter\b", r"\bremove some (furniture|items|clutter)\b",
    r"\bdeclutter\b",
]
_MORE_FULL_PATTERNS = [
    r"\bmore furniture\b", r"\bmore items\b", r"\badd more\b", r"\bneeds? more stuff\b",
    r"\bfeels?\b.{0,15}\b(empty|bare|sparse)\b", r"\btoo (empty|bare|sparse)\b", r"\bfill (the|this) room\b",
    r"\badd some furniture\b",
]

# Deliberately a small, fixed word list (not free-text color matching like
# ai/recommendation/color.py) — an image-editing prompt needs one concrete
# color word, not a fuzzy "warm neutrals"-style preference.
_WALL_COLOR_WORDS = [
    "red", "blue", "green", "yellow", "orange", "purple", "pink", "black", "white",
    "gray", "grey", "brown", "beige", "cream", "navy", "teal", "maroon", "olive",
    "turquoise", "gold", "silver", "charcoal", "lavender", "mint",
]

# A category is "requested" when one of its keywords (the same
# ai.recommendation.needs.CATEGORY_KEYWORDS used to detect existing
# furniture) appears near one of these request verbs — deliberately a
# small, fixed verb list, not "like"/"prefer" style words, which would
# false-positive on "I like the chair" (a remark about an already-
# recommended item, not a request for a second one).
_CATEGORY_REQUEST_VERBS = [
    "need", "want", "require", "more", "add", "get", "could use", "missing", "lacking",
    "include", "put", "there'?s no",
]


def _extract_wall_color(text: str) -> str | None:
    if "wall" not in text:
        return None
    for color in _WALL_COLOR_WORDS:
        if re.search(rf"\b{color}\b", text):
            return color
    return None


def _extract_requested_categories(text: str) -> list[str]:
    found = []
    for category, keywords in CATEGORY_KEYWORDS.items():
        # "a TV stand" is a cabinet, not a TV.
        scan = re.sub(r"\btv (stand|unit|cabinet)\b", "", text) if category == "tv" else text
        for kw in keywords:
            pattern = rf"\b({'|'.join(_CATEGORY_REQUEST_VERBS)})\b.{{0,20}}\b{re.escape(kw)}\b"
            if re.search(pattern, scan):
                found.append(category)
                break
    return found


# Picture-only requests (2026-12-02): things the catalog doesn't sell ("add a
# fireplace") or things in the picture that aren't recommended products
# ("remove the flower pots"). The phrase runs until a preposition or the end.
_PHRASE_END = r"(?=\s+(?:to|in|on|near|next|by|for|beside|behind|opposite|from|against|and|but|please)\b|\s*[.,!?]|\s*$)"
_ADD_PHRASE = re.compile(rf"\b(?:add|put|place|include|bring in|install|hang)\s+(?:a |an |some |the )?([a-z][a-z' -]{{1,30}}?){_PHRASE_END}")
_REMOVE_PHRASE = re.compile(rf"\b(?:remove|take out|take away|get rid of|clear|delete)\s+(?:the |those |that |these |this |all the )?([a-z][a-z' -]{{1,30}}?){_PHRASE_END}")


def _mentions_category(phrase: str) -> bool:
    return any(re.search(rf"\b{re.escape(kw)}s?\b", phrase) for kws in CATEGORY_KEYWORDS.values() for kw in kws)


def has_changes(deltas: dict) -> bool:
    """True when the parsed feedback asks for something to actually change."""
    return bool(
        deltas.get("remove_item_ids") or deltas.get("style_shift") or deltas.get("budget_delta")
        or deltas.get("crowding_shift") or deltas.get("wall_color") or deltas.get("requested_categories")
        or deltas.get("custom_additions") or deltas.get("picture_removals")
    )

BUDGET_DELTA_FRACTION = 0.15  # a fixed, documented heuristic — not user-tunable, not a model weight


def _empty_deltas() -> dict:
    return {
        "keep_item_ids": [], "remove_item_ids": [], "style_shift": None,
        "budget_delta": None, "crowding_shift": None, "wall_color": None,
        "requested_categories": [], "custom_additions": [], "picture_removals": [], "notes": "",
    }


_NAME_STOPWORDS = {"the", "a", "an", "with", "and", "of", "for", "in", "on", "to"}


def _significant_words(name: str) -> list[str]:
    """Every meaningful word in a catalog name, not just the last one — a
    user is as likely to say 'remove the plant' as 'remove the pot' for
    'Monstera Plant + Ceramic Pot', and as likely to say 'keep the bed' as
    'keep the bed frame' for 'Platform Bed Frame (Queen)'. Parenthetical
    qualifiers are stripped entirely (wherever they appear, not just at the
    end) since they're rarely how a person refers to the item in feedback."""
    name = re.sub(r"\([^)]*\)", "", name.lower())
    words = re.findall(r"[a-z]+", name)
    return [w for w in words if w not in _NAME_STOPWORDS and len(w) >= 3]


def _rule_based_parse(raw_text: str, current_items: list[dict], current_budget: float) -> dict:
    text = raw_text.lower()
    deltas = _empty_deltas()

    for item in current_items:
        name = item["catalog_item"]["name"].lower()
        sig_words = _significant_words(name)
        matched_words = [w for w in sig_words if re.search(rf"\b{re.escape(w)}\b", text)]
        if not matched_words:
            continue

        # The verb closest BEFORE the item's word decides (2026-12-02 bug:
        # "keep the sofa but remove the lamp" kept the lamp, because "keep"
        # was within 25 characters of "lamp" too). A keep verb right after the
        # word ("the sofa can stay") still counts when no verb precedes it.
        verbs = [(m.end(), "keep") for m in re.finditer(r"\b(keep|retain|hold ?onto|stick with|leave)\b", text)]
        verbs += [(m.end(), "remove") for m in re.finditer(
            r"\b(remove|don'?t like|not (a fan of|keen on)|get rid of|discard|take out|take away|swap out|delete|drop)\b", text)]
        decision = None
        for w in matched_words:
            for wm in re.finditer(rf"\b{re.escape(w)}\b", text):
                before = [v for v in verbs if v[0] <= wm.start() and wm.start() - v[0] <= 30]
                if before:
                    decision = max(before)[1]
                elif re.search(r"\b(stays?|can stay|is fine|is good)\b", text[wm.end():wm.end() + 20]):
                    decision = decision or "keep"
        if decision == "keep":
            deltas["keep_item_ids"].append(item["catalog_item"]["id"])
        elif decision == "remove":
            deltas["remove_item_ids"].append(item["catalog_item"]["id"])

    if re.search(r"\bkeep (the )?existing furniture\b", text):
        deltas["notes"] += "User asked to keep all existing furniture. "

    _STYLE_SHIFT_VERBS = r"(more|like|prefer|make (it|this)|go(ing)? for|switch(ing)? to|change (it |this )?to|want|turn (it|this) into)"
    for style in FR3_STYLES:
        if style.lower() in text and re.search(rf"\b{_STYLE_SHIFT_VERBS}\b.{{0,20}}{style.lower()}", text):
            deltas["style_shift"] = style
            break

    if any(re.search(p, text) for p in _CHEAPER_PATTERNS):
        deltas["budget_delta"] = -round(current_budget * BUDGET_DELTA_FRACTION, 2)
    elif any(re.search(p, text) for p in _PRICIER_PATTERNS):
        deltas["budget_delta"] = round(current_budget * BUDGET_DELTA_FRACTION, 2)

    deltas["requested_categories"] = _extract_requested_categories(text)

    if any(re.search(p, text) for p in _LESS_CROWDED_PATTERNS):
        deltas["crowding_shift"] = "less"
    elif not deltas["requested_categories"] and any(re.search(p, text) for p in _MORE_FULL_PATTERNS):
        # Skipped when a specific category was already requested: "add more
        # storage space"/"I need more X" matches \badd more\b too, but that
        # phrase is specifically about X, not a second, unrelated signal to
        # also pull in an extra, unrelated category on top of the forced one.
        deltas["crowding_shift"] = "more"

    deltas["wall_color"] = _extract_wall_color(text)

    item_words = {w for item in current_items for w in _significant_words(item["catalog_item"]["name"])}
    for m in _ADD_PHRASE.finditer(text):
        phrase = m.group(1).strip()
        if not _mentions_category(phrase) and not re.search(r"\b(more|some|furniture|items?|stuff|color|colour|paint)\b", phrase):
            deltas["custom_additions"].append(f"a {phrase}" if not phrase.startswith(("a ", "an ")) else phrase)
    for m in _REMOVE_PHRASE.finditer(text):
        phrase = m.group(1).strip()
        if not (set(re.findall(r"[a-z]+", phrase)) & item_words) and not _mentions_category(phrase):
            deltas["picture_removals"].append(f"the {phrase}")

    return deltas


_GEMINI_EXTRACTION_PROMPT_TEMPLATE = """Extract structured preferences from this interior design feedback.
Current recommended items: {items_desc}
Feedback: "{raw_text}"

Respond with ONLY a JSON object with these exact keys:
- keep_item_ids: array of integers (item ids from the list above the user wants kept)
- remove_item_ids: array of integers (item ids the user wants removed)
- style_shift: one of {styles} or null
- budget_delta: a number (positive or negative) or null
- crowding_shift: "less", "more", or null
- wall_color: a single color word (e.g. "red") if the feedback asks to change the wall color/paint, or null
- requested_categories: array of strings, each one of [sofa, bed, table, chair, cabinet, shelf, lighting, rug, curtain, decor, tv] — every category the feedback explicitly asks to add (e.g. "I need a bed" -> ["bed"], "add a television" -> ["tv"]), or an empty array
- custom_additions: array of short phrases (e.g. "a fireplace") for things the feedback asks to add that are NOT in that category list. Never map such a thing onto an unrelated category.
- picture_removals: array of short phrases (e.g. "the flower pots") for things the feedback asks to remove that are NOT in the item list above
- notes: a short string for anything else relevant

Interpret paraphrases and indirect phrasing generously (e.g. "this is too pricey" -> budget_delta
negative, "feels empty in here" -> crowding_shift "more", "switch to industrial" -> style_shift
"Industrial", "there's nowhere to sit" -> requested_categories includes "chair"), as long as the
intent clearly maps to one of the fields above. Do not invent a change the feedback doesn't support.

Do not include any text other than the JSON object."""


# This call happens synchronously inside the feedback HTTP request, before
# the response is even sent (see backend/api/feedback.py) — a slow or
# retried Gemini call would make the user's browser hang on that request,
# not just a background job. Bounded with no retries: the rule-based
# fallback below is fast and good enough, so there's no reason to let this
# path eat the request's whole latency budget waiting on Gemini's own
# retry/backoff for a non-critical path. Found live (2026-09-18): fixing
# this model's deprecated name (see module history) made Gemini actually
# get called instead of 404-ing instantly, and a full test suite run went
# from ~2 minutes to ~13 minutes as a direct result.
#
# 12000, not 8000: found live (2026-10-14) that the original 8000 value —
# which worked when first set — now gets rejected outright by the API
# ("Manually set deadline 8s is too short. Minimum allowed deadline is
# 10s."), apparently a server-side minimum added since then. Every Gemini
# feedback call had been silently failing over to the rule-based parser as
# a result. A real call at the bare 10000ms minimum measured 10.17s
# end-to-end — right at the edge, likely to time out intermittently on
# normal latency variance — so set a bit above the floor, not exactly on it.
_GEMINI_TIMEOUT_MS = 12000


def _gemini_parse(raw_text: str, current_items: list[dict], current_budget: float, api_key: str) -> dict | None:
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        return None

    items_desc = ", ".join(f"{i['catalog_item']['id']}={i['catalog_item']['name']}" for i in current_items)
    prompt = _GEMINI_EXTRACTION_PROMPT_TEMPLATE.format(items_desc=items_desc, raw_text=raw_text, styles=FR3_STYLES)

    try:
        client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=_GEMINI_TIMEOUT_MS, retry_options=types.HttpRetryOptions(attempts=1)
            ),
        )
        response = client.models.generate_content(model="gemini-3.6-flash", contents=[prompt])
        text = response.text.strip()
        if text.startswith("```"):
            text = text.strip("`").removeprefix("json").strip()
        parsed = json.loads(text)
        deltas = _empty_deltas()
        deltas.update({k: v for k, v in parsed.items() if k in deltas})
        return deltas
    except Exception as exc:  # noqa: BLE001 — any failure here means "fall back to rules"
        logger.info("Gemini feedback parse failed, falling back to rules: %s", exc)
        return None


# OpenAI is PAID — only ever attempted after Gemini (free) has already
# failed/is unavailable, never as the primary path. Same cost-discipline
# rule already applied to the OpenAI image provider (D003, "usage of key is
# as minimal as possible, and is not overused"): cheap model, no retries, a
# short timeout, low max_tokens, temperature=0. Added 2026-10-22 because
# Gemini's free-tier feedback-parsing quota is only 20 requests/day and was
# already exhausted — the rule-based fallback is meant for "no LLM available
# at all", not for "the free one ran out and there's a paid one sitting
# unused."
_OPENAI_MODEL = "gpt-4o-mini"
_OPENAI_TIMEOUT_S = 10


def _openai_parse(raw_text: str, current_items: list[dict], current_budget: float, api_key: str) -> dict | None:
    import requests

    items_desc = ", ".join(f"{i['catalog_item']['id']}={i['catalog_item']['name']}" for i in current_items)
    prompt = _GEMINI_EXTRACTION_PROMPT_TEMPLATE.format(items_desc=items_desc, raw_text=raw_text, styles=FR3_STYLES)

    try:
        response = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={
                "model": _OPENAI_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0,
                "max_tokens": 300,
                "response_format": {"type": "json_object"},
            },
            timeout=_OPENAI_TIMEOUT_S,
        )
        response.raise_for_status()
        text = response.json()["choices"][0]["message"]["content"]
        parsed = json.loads(text)
        deltas = _empty_deltas()
        deltas.update({k: v for k, v in parsed.items() if k in deltas})
        return deltas
    except Exception as exc:  # noqa: BLE001 — any failure here means "fall back to rules"
        logger.info("OpenAI feedback parse failed, falling back to rules: %s", exc)
        return None


def parse_feedback(
    raw_text: str,
    current_items: list[dict],
    current_budget: float,
    gemini_api_key: str | None = None,
    openai_api_key: str | None = None,
) -> dict:
    if gemini_api_key:
        result = _gemini_parse(raw_text, current_items, current_budget, gemini_api_key)
        if result is not None:
            return result
    if openai_api_key:
        result = _openai_parse(raw_text, current_items, current_budget, openai_api_key)
        if result is not None:
            return result
    return _rule_based_parse(raw_text, current_items, current_budget)
