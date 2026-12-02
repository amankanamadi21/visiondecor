"""
Render orchestration (decision D003): tries each configured provider in
order, falling back to the next on RenderUnavailableError, with the cache
checked first (and populated after a successful render) so an identical
request never spends a provider's quota twice.

If every provider fails or none are configured (the default — no API key
set), this returns None. That is not an error condition for the caller: the
deterministic floor plan (ai/visualization/floorplan.py) is always available
regardless, and the UI must treat a photorealistic render as optional, an
enhancement on top of the floor plan, never a requirement for the design to
be considered complete (brief PART 15 — no feature should be a hard blocker
when a graceful degraded path exists).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

from ai.visualization.cache import RenderCache, cache_key
from ai.visualization.providers.base import RenderProvider, RenderUnavailableError
from ai.visualization.similarity import structural_similarity

logger = logging.getLogger("visiondecor.visualization")

# See ai/visualization/similarity.py's docstring for what this score is and
# isn't — a heuristic gate on the `structure_preserving` claim, not an
# empirically calibrated threshold.
STRUCTURE_SIMILARITY_THRESHOLD = 0.45


@dataclass
class RenderResult:
    image_bytes: bytes
    provider_name: str
    structure_preserving: bool
    structure_similarity: float | None
    cache_hit: bool
    # True when the original photo's pixels were restored wherever the
    # generated frame still matches it (ai/visualization/masking.composite).
    masked: bool = False


def _resolve_structure_preserving(
    provider: RenderProvider, room_photo_bytes: bytes, image_bytes: bytes
) -> tuple[bool, float | None]:
    """A provider's API shape (does it accept the photo as an edit input?)
    only tells us it ATTEMPTED structure-preserving editing — diffusion/
    generative edit models can still produce a substantially different room.
    Only let the claim through once the output is actually measured as
    similar enough to the input."""
    if not provider.structure_preserving:
        return False, None
    try:
        score = structural_similarity(room_photo_bytes, image_bytes)
    except Exception:
        logger.exception(
            "Structure-similarity check failed for provider %s; not claiming structure preserved", provider.name
        )
        return False, None
    return score >= STRUCTURE_SIMILARITY_THRESHOLD, score


def render_with_fallback(
    room_photo_bytes: bytes,
    prompt: str,
    providers: list[RenderProvider],
    cache: RenderCache,
    *,
    bypass_cache: bool = False,
    edit_mask=None,
    keep_outside_mask: bool = False,
) -> RenderResult | None:
    """`bypass_cache` is for a user-requested "try again" — skips the cache
    lookup (so a provider is actually called again instead of handing back
    the same cached image) but still writes the new result to the cache.

    A result that claimed editing capability but failed the structure check
    is NOT returned immediately — the next configured provider is tried
    instead, on the chance it does better. The first such result is kept as
    a fallback in case nothing better comes along.

    Bug fixed 2026-10-28: a non-editing (pure text-to-image) provider used to
    be accepted unconditionally the moment it was reached — so an editing
    provider's imperfect-but-real edit of the user's actual photo (failed the
    similarity check, but still their room) was getting silently thrown away
    in favor of a text-to-image provider's guaranteed-unrelated room, which
    is strictly worse. A non-editing provider is now only used as the
    genuine last resort — when no editing provider produced any attempt at
    all (all unavailable) — never to override an editing attempt already in
    hand, however imperfect.

    `edit_mask` (2026-11-11, ai/visualization/masking.py): when given, a
    provider that `supports_mask` is asked to repaint only the masked floor
    zone, and every editing provider's output gets the original photo's own
    pixels restored wherever it still matches the photo (masking.composite).
    Non-editing providers are never composited: their image is a different
    room, and pasting real walls around it would be a collage."""
    fallback_result: RenderResult | None = None

    for provider in providers:
        if not provider.structure_preserving and fallback_result is not None:
            # An editing provider already produced a real (if imperfect) edit
            # of the user's own photo — never downgrade to a non-editing
            # provider's unrelated room instead.
            continue

        suffix = ("|masked" if edit_mask is not None else "") + ("|strict" if keep_outside_mask else "")
        key = cache_key(room_photo_bytes, prompt + suffix, provider.name)
        cached = None if bypass_cache else cache.get(key)
        if cached is not None:
            masked = edit_mask is not None and provider.structure_preserving
            preserved, score = _resolve_structure_preserving(provider, room_photo_bytes, cached)
            result = RenderResult(
                image_bytes=cached, provider_name=provider.name,
                structure_preserving=preserved, structure_similarity=score, cache_hit=True, masked=masked,
            )
        else:
            try:
                if edit_mask is not None and getattr(provider, "supports_mask", False):
                    image_bytes = provider.render(room_photo_bytes, prompt, mask=edit_mask)
                else:
                    image_bytes = provider.render(room_photo_bytes, prompt)
            except RenderUnavailableError as exc:
                logger.info("Provider %s unavailable, trying next: %s", provider.name, exc)
                continue

            masked = False
            if edit_mask is not None and provider.structure_preserving:
                from ai.visualization.masking import composite

                cache.put(key + "_raw", image_bytes)  # the model's own frame, to re-tune the paste-back offline
                try:
                    image_bytes = composite(room_photo_bytes, image_bytes, edit_mask)
                    if keep_outside_mask:
                        # Chat-style change (2026-12-02): nothing outside the
                        # requested change may differ from the previous image.
                        from ai.visualization.masking import keep_outside

                        image_bytes = keep_outside(room_photo_bytes, image_bytes, edit_mask)
                    masked = True
                except Exception:  # noqa: BLE001 — an undecodable result is judged by the check below
                    logger.exception("Could not composite %s's result onto the original photo", provider.name)

            cache.put(key, image_bytes)
            preserved, score = _resolve_structure_preserving(provider, room_photo_bytes, image_bytes)
            # The composite keeps the model's frame wherever it differs from
            # the photo (masking.composite), so a moved door is possible and
            # the structure claim stays with the measured check.
            result = RenderResult(
                image_bytes=image_bytes, provider_name=provider.name,
                structure_preserving=preserved, structure_similarity=score, cache_hit=False, masked=masked,
            )

        if result.structure_preserving or not provider.structure_preserving:
            return result
        logger.info(
            "Provider %s claimed editing capability but failed the structure check (score=%s); trying next",
            provider.name, score,
        )
        fallback_result = fallback_result or result

    return fallback_result


def build_default_providers(
    gemini_api_key: str | None,
    cloudflare_account_id: str | None = None,
    cloudflare_api_token: str | None = None,
    huggingface_api_token: str | None = None,
    openai_api_key: str | None = None,
) -> list[RenderProvider]:
    """Free structure-preserving options first — Gemini (genuine image
    editing, but its free tier currently grants 0 quota, so in practice it
    always fails over), then the free Hugging Face Kontext provider (also
    genuine image-to-image editing, live-verified 2026-09-18 — see
    HuggingFaceKontextProvider's docstring). Next, OpenAI's image edit model
    (also genuine editing, structure-preserving, live-verified 2026-09-18 —
    see OpenAIImageEditProvider's docstring) — paid but cheap, added because
    the user had a key and both free options above were exhausted. Only
    after all three structure-preserving options fail do we drop to the two
    text-to-image-only providers (Cloudflare, then the plain Hugging Face
    FLUX provider) which invent an unrelated room — verified NOT
    structure-preserving, see each provider's own docstring. The chain
    degrades to 'no photorealistic render, floor plan only' gracefully when
    nothing is configured or every configured provider fails."""
    providers: list[RenderProvider] = []
    if gemini_api_key:
        from ai.visualization.providers.gemini import GeminiImageProvider

        providers.append(GeminiImageProvider(gemini_api_key))
    if huggingface_api_token:
        from ai.visualization.providers.huggingface_kontext import HuggingFaceKontextProvider

        providers.append(HuggingFaceKontextProvider(huggingface_api_token))
    if openai_api_key:
        from ai.visualization.providers.openai_edit import OpenAIImageEditProvider

        providers.append(OpenAIImageEditProvider(openai_api_key))
    if cloudflare_account_id and cloudflare_api_token:
        from ai.visualization.providers.cloudflare import CloudflareImageProvider

        providers.append(CloudflareImageProvider(cloudflare_account_id, cloudflare_api_token))
    if huggingface_api_token:
        from ai.visualization.providers.huggingface import HuggingFaceImageProvider

        providers.append(HuggingFaceImageProvider(huggingface_api_token))
    return providers
