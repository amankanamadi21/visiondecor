"""
Tiny empirical provider-reliability tracker (2026-10-28) — NOT a trained
model or any kind of learning system, just a persisted frequency count of
how often each editing-capable provider's output has actually passed the
structure-similarity check (ai/visualization/similarity.py). Used to try
the provider that has empirically been working best for this deployment's
configured keys first, instead of a fixed hardcoded order that can't react
to a provider's real output quality drifting or varying by account.

ponytail: a flat JSON file, no file locking — fine at this app's
single-worker dev/demo scale (a lost count under concurrent writes is not a
real risk here). Upgrade to a DB table with real transactions if this ever
runs with concurrent workers.
"""
from __future__ import annotations

import json
import os


def _stats_path(generated_dir: str) -> str:
    return os.path.join(generated_dir, "provider_stats.json")


def _load(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    try:
        with open(path) as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}


def record_attempt(generated_dir: str, provider_name: str, structure_preserved: bool) -> None:
    path = _stats_path(generated_dir)
    stats = _load(path)
    entry = stats.setdefault(provider_name, {"attempts": 0, "preserved": 0})
    entry["attempts"] += 1
    if structure_preserved:
        entry["preserved"] += 1
    os.makedirs(generated_dir, exist_ok=True)
    with open(path, "w") as f:
        json.dump(stats, f)


def success_rate(generated_dir: str, provider_name: str) -> float | None:
    """None when there's no data yet for this provider — callers should
    treat that as neutral, not as a failure."""
    entry = _load(_stats_path(generated_dir)).get(provider_name)
    if not entry or entry["attempts"] == 0:
        return None
    return entry["preserved"] / entry["attempts"]


def order_by_reliability(providers: list, generated_dir: str) -> list:
    """Stable-sorts the subset of `providers` that claim editing capability
    (`structure_preserving = True`) by descending measured success rate,
    treating a provider with no data yet as neutral (0.5) so it keeps its
    original position relative to other undata'd providers — this only
    reorders once real evidence exists, it doesn't start from a blank
    ranking. Non-editing providers keep their existing trailing position."""
    editing = [p for p in providers if p.structure_preserving]
    non_editing = [p for p in providers if not p.structure_preserving]

    def rate(p) -> float:
        r = success_rate(generated_dir, p.name)
        return 0.5 if r is None else r

    return sorted(editing, key=rate, reverse=True) + non_editing
