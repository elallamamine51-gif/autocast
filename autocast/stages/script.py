
"""Stage: script — topic -> narration text.

Reads `spine.topic`, writes `spine.script`.
Creates concise narration suitable for MISTERIX YouTube Shorts.
"""

from __future__ import annotations

import logging

from autocast.config import Config
from autocast.providers.llm import build_llm_providers, try_llm
from autocast.seeds import TEMPLATE_SEED, generic_script, seed_for_title
from autocast.spine import Run, Script

log = logging.getLogger("autocast.stages.script")

STAGE = "script"


def _script_prompt(title: str, target_len_s: int) -> str:
    min_words = round(target_len_s * 1.8)
    max_words = round(target_len_s * 2.6)
    paragraphs = max(1, round(target_len_s / 15))

    return (
        f"Write a {target_len_s}-second YouTube Shorts narration about: {title}\n\n"
        f"Target length: {min_words}-{max_words} words.\n"
        f"Use approximately {paragraphs} short paragraphs.\n\n"
        "Rules:\n"
        "- Write in natural, fluent Italian.\n"
        "- Return ONLY the spoken narration.\n"
        "- Start with a powerful hook that grabs attention immediately.\n"
        "- Use a mysterious, fascinating documentary tone.\n"
        "- Keep sentences short, clear and easy to narrate.\n"
        "- Build curiosity throughout the story.\n"
        "- End with a surprising or memorable line.\n"
        "- No headings, markdown, speaker labels or production directions.\n"
    )


def _clean_script(text: str) -> str:
    """Remove formatting and production cues from generated narration."""
    lines = []

    for raw in text.splitlines():
        line = raw.strip().lstrip("#").strip().replace("*", "")
        low = line.lower()

        if low.startswith("["):
            continue

        if low.startswith(("title:", "script:", "narration:")):
            line = line.split(":", 1)[-1].strip()

        if line:
            lines.append(line)

    return " ".join(lines).strip()


def run(spine: Run, cfg: Config, *, dry_run: bool = False) -> Run:
    if spine.topic is None:
        raise ValueError("script stage: spine.topic missing (run topic first)")

    title = spine.topic.title
    prompt = _script_prompt(title, cfg.target_len_s)

    providers = build_llm_providers(
        cfg,
        prompt=prompt,
        kind="script",
        dry_run=dry_run,
    )

    llm_text, provider = try_llm(providers)

    if dry_run or not llm_text:
        seed = seed_for_title(title)

        if seed is not None:
            text = seed.script
            provider = TEMPLATE_SEED
        else:
            text = generic_script(title)
    else:
        text = _clean_script(llm_text)

        min_words = round(cfg.target_len_s * 1.8)
        max_words = round(cfg.target_len_s * 2.6)

        word_count = len(text.split())

        if word_count < min_words:
            log.warning(
                "script: LLM output too short (%d words); using template",
                word_count,
            )
            text = generic_script(title)

        elif word_count > max_words:
            words = text.split()
            text = " ".join(words[:max_words]).rstrip(" ,;:")
            if text and text[-1] not in ".!?":
                text += "."

    spine.script = Script(
        full_text=text,
        word_count=len(text.split()),
        provider=provider,
    )

    spine.stage(STAGE).provider_used = provider

    log.info(
        "script: %d words via %s",
        spine.script.word_count,
        provider,
    )

    return spine
