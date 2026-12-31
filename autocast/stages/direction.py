
"""Stage: direction — script -> the shot list.

Creates cinematic vertical scenes for MISTERIX YouTube Shorts.
"""

from __future__ import annotations

import json
import logging
import re

from autocast.config import Config
from autocast.providers.llm import build_llm_providers, try_llm
from autocast.seeds import TEMPLATE_SEED, generic_shots, seed_for_title
from autocast.spine import Run, Shot

log = logging.getLogger("autocast.stages.direction")

STAGE = "direction"

_MOTIONS = ("zoom_in", "zoom_out", "pan_left", "pan_right")
_MIN_SHOTS = 3
_MAX_SHOTS = 8


def _template_shots(title: str) -> tuple[list[dict], str]:
    """Return topic-specific shots or generic fallback shots."""
    seed = seed_for_title(title)

    if seed is not None:
        return [dict(s) for s in seed.shots], TEMPLATE_SEED

    return list(generic_shots(title)), "template-fallback"


def _direction_prompt(script: str) -> str:
    return (
        "You are a professional visual director for MISTERIX, "
        "an Italian mystery and documentary YouTube Shorts channel.\n\n"
        "Break the complete narration into 4-6 cinematic shots.\n"
        "Return ONLY a valid JSON array, without markdown or explanations.\n\n"
        "Each element must contain:\n"
        '{"narration": "exact spoken words", '
        '"image_prompt": "visual description", '
        '"motion": "zoom_in, zoom_out, pan_left or pan_right", '
        '"caption": "short on-screen text"}\n\n'
        "VISUAL RULES:\n"
        "- Every image must be composed for a vertical 9:16 video.\n"
        "- Use cinematic, realistic, high-quality photographic visuals.\n"
        "- Create one clear visual subject for each scene.\n"
        "- Use atmospheric lighting and strong visual composition.\n"
        "- Match every image to the exact moment in the narration.\n"
        "- Do not request text, subtitles, logos or watermarks inside images.\n"
        "- Keep captions short, ideally 2-5 words.\n\n"
        "NARRATION RULES:\n"
        "- Preserve every spoken word in its original order.\n"
        "- Do not invent, remove or rewrite narration.\n"
        "- Divide the narration naturally between the shots.\n"
        "- Each shot must contain non-empty narration and image_prompt.\n\n"
        f"NARRATION:\n{script}"
    )


def _extract_json_array(text: str) -> list:
    """Extract a JSON array from an LLM response."""
    fenced = re.search(r"```(?:json)?\s*(\[.*?\])\s*```", text, re.DOTALL)
    candidate = fenced.group(1) if fenced else None

    if candidate is None:
        start, end = text.find("["), text.rfind("]")

        if start == -1 or end <= start:
            raise ValueError("no JSON array found in LLM output")

        candidate = text[start : end + 1]

    data = json.loads(candidate)

    if not isinstance(data, list) or not data:
        raise ValueError("parsed JSON is not a non-empty array")

    return data


def _coerce_shots(raw: list) -> list[dict]:
    """Validate and normalize shot data."""
    shots: list[dict] = []

    for item in raw[:_MAX_SHOTS]:
        if not isinstance(item, dict):
            continue

        narration = str(item.get("narration", "")).strip()
        image_prompt = str(item.get("image_prompt", "")).strip()

        if not narration or not image_prompt:
            continue

        motion = str(item.get("motion", "zoom_in")).strip().lower()

        if motion not in _MOTIONS:
            motion = _MOTIONS[len(shots) % len(_MOTIONS)]

        shots.append(
            {
                "narration": narration,
                "image_prompt": image_prompt,
                "motion": motion,
                "caption": str(item.get("caption", "")).strip()[:60],
                "duration_s": float(item.get("duration_s", 5.0)) or 5.0,
            }
        )

    if len(shots) < _MIN_SHOTS:
        raise ValueError(
            f"only {len(shots)} valid shots parsed (need >= {_MIN_SHOTS})"
        )

    return shots


def run(spine: Run, cfg: Config, *, dry_run: bool = False) -> Run:
    if spine.script is None:
        raise ValueError("direction stage: spine.script missing (run script first)")

    title = spine.topic.title if spine.topic else ""
    prompt = _direction_prompt(spine.script.full_text)

    providers = build_llm_providers(
        cfg,
        prompt=prompt,
        kind="direction",
        allow_cerebras=False,
        dry_run=dry_run,
    )

    llm_text, provider = try_llm(providers)

    if dry_run or not llm_text:
        raw_shots, provider = _template_shots(title)
    else:
        try:
            raw_shots = _coerce_shots(_extract_json_array(llm_text))
            log.info(
                "direction: parsed %d shots from %s",
                len(raw_shots),
                provider,
            )
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "direction: shot-list parse failed (%s); using template shots",
                exc,
            )
            raw_shots, provider = _template_shots(title)

    spine.shots = [
        Shot(
            idx=i,
            narration=s["narration"],
            image_prompt=s["image_prompt"],
            duration_s=float(s["duration_s"]),
            motion=s["motion"],
            caption=s["caption"],
        )
        for i, s in enumerate(raw_shots)
    ]

    spine.stage(STAGE).provider_used = provider

    log.info(
        "direction: %d shots via %s",
        len(spine.shots),
        provider,
    )

    return spine
