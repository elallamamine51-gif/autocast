
"""TTS provider cascade: Italian Kokoro -> Italian Edge TTS -> macOS say."""

from __future__ import annotations

import logging
import platform
import shutil
import subprocess
from pathlib import Path

from autocast.config import Config
from autocast.providers.cascade import Provider

log = logging.getLogger("autocast.providers.tts")

SynthResult = tuple[str, list[dict] | None]

# Voce italiana maschile per Edge TTS.
_EDGE_VOICE = "it-IT-DiegoNeural"

# Voce italiana maschile per Kokoro.
_KOKORO_VOICE = "im_nicola"


def _dry_synth(text: str, out_wav: str, *, target_len_s: float) -> SynthResult:
    """Touch an empty wav and fabricate evenly-spaced word timings."""
    Path(out_wav).parent.mkdir(parents=True, exist_ok=True)
    Path(out_wav).touch()

    words = text.split()
    if not words:
        return out_wav, []

    per = target_len_s / len(words)
    timings = [
        {"word": w, "start": round(i * per, 3), "end": round((i + 1) * per, 3)}
        for i, w in enumerate(words)
    ]
    return out_wav, timings


def build_tts_providers(
    cfg: Config,
    *,
    text: str,
    out_wav: str,
    target_len_s: float,
    dry_run: bool = False,
) -> list[Provider[SynthResult]]:
    """Dry-run provider used by the test pipeline."""
    return [
        Provider("dry-tts", lambda: _dry_synth(text, out_wav, target_len_s=target_len_s)),
    ]


def _synth_kokoro(text: str, base: str, voice: str) -> str:
    """Kokoro Italian voice -> WAV."""
    try:
        import numpy as np  # type: ignore
        import soundfile as sf  # type: ignore
        from kokoro import KPipeline  # type: ignore
    except Exception as exc:
        raise RuntimeError(f"kokoro unavailable: {exc}") from exc

    pipe = KPipeline(lang_code="i")
    chunks = [audio for _gs, _ps, audio in pipe(text, voice=voice)]

    if not chunks:
        raise RuntimeError("kokoro produced no audio")

    out = f"{base}.wav"
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    sf.write(out, np.concatenate(chunks), 24000)
    return out


def _synth_edge(text: str, base: str, voice: str) -> str:
    """Italian Edge TTS voice -> MP3."""
    try:
        import asyncio
        import edge_tts
    except Exception as exc:
        raise RuntimeError(f"edge-tts unavailable: {exc}") from exc

    out = f"{base}.mp3"
    Path(out).parent.mkdir(parents=True, exist_ok=True)

    async def _go() -> None:
        await edge_tts.Communicate(text, voice).save(out)

    asyncio.run(_go())

    if not Path(out).exists() or Path(out).stat().st_size == 0:
        raise RuntimeError("edge-tts wrote no audio")

    return out


def _synth_say(text: str, base: str) -> str:
    """macOS system voice -> AIFF."""
    if platform.system() != "Darwin" or not shutil.which("say"):
        raise RuntimeError("macOS say unavailable on this platform")

    out = f"{base}.aiff"
    Path(out).parent.mkdir(parents=True, exist_ok=True)

    proc = subprocess.run(
        ["say", "-o", out, text],
        capture_output=True,
        text=True,
    )

    if proc.returncode != 0:
        raise RuntimeError(f"say failed: {proc.stderr.strip()}")

    return out


def build_synth_providers(cfg: Config, *, text: str, base: str) -> list[Provider[str]]:
    """Try Italian Kokoro first, then Italian Edge TTS, then macOS say."""
    return [
        Provider(
            "kokoro-82m-it",
            lambda: _synth_kokoro(text, base, _KOKORO_VOICE),
        ),
        Provider(
            "edge-tts-it",
            lambda: _synth_edge(text, base, _EDGE_VOICE),
        ),
        Provider("macos-say", lambda: _synth_say(text, base)),
    ]
