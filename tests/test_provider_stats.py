"""ai/visualization/provider_stats.py — a plain frequency counter (NOT a
trained model) used to try the empirically-best-performing editing-capable
provider first."""
from __future__ import annotations

from ai.visualization.provider_stats import order_by_reliability, record_attempt, success_rate


class _Provider:
    def __init__(self, name: str, structure_preserving: bool):
        self.name = name
        self.structure_preserving = structure_preserving


def test_success_rate_is_none_with_no_data(tmp_path):
    assert success_rate(str(tmp_path), "gemini") is None


def test_record_attempt_updates_success_rate(tmp_path):
    record_attempt(str(tmp_path), "gemini", True)
    record_attempt(str(tmp_path), "gemini", True)
    record_attempt(str(tmp_path), "gemini", False)
    assert success_rate(str(tmp_path), "gemini") == 2 / 3


def test_record_attempt_persists_across_calls(tmp_path):
    record_attempt(str(tmp_path), "openai", True)
    assert success_rate(str(tmp_path), "openai") == 1.0
    record_attempt(str(tmp_path), "openai", False)
    assert success_rate(str(tmp_path), "openai") == 0.5


def test_order_by_reliability_puts_the_better_provider_first(tmp_path):
    gemini = _Provider("gemini", structure_preserving=True)
    openai = _Provider("openai", structure_preserving=True)
    cloudflare = _Provider("cloudflare", structure_preserving=False)

    record_attempt(str(tmp_path), "gemini", False)
    record_attempt(str(tmp_path), "gemini", False)
    record_attempt(str(tmp_path), "openai", True)
    record_attempt(str(tmp_path), "openai", True)

    ordered = order_by_reliability([gemini, openai, cloudflare], str(tmp_path))

    assert [p.name for p in ordered] == ["openai", "gemini", "cloudflare"]


def test_order_by_reliability_keeps_default_order_with_no_data(tmp_path):
    gemini = _Provider("gemini", structure_preserving=True)
    openai = _Provider("openai", structure_preserving=True)

    ordered = order_by_reliability([gemini, openai], str(tmp_path))

    assert [p.name for p in ordered] == ["gemini", "openai"]


def test_order_by_reliability_never_reorders_non_editing_providers():
    gemini = _Provider("gemini", structure_preserving=True)
    cloudflare = _Provider("cloudflare", structure_preserving=False)
    hf_plain = _Provider("hf-flux", structure_preserving=False)

    ordered = order_by_reliability([cloudflare, gemini, hf_plain], "/tmp/does-not-matter-no-data")

    # Non-editing providers always trail, in their original relative order.
    assert [p.name for p in ordered] == ["gemini", "cloudflare", "hf-flux"]
