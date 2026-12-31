
"""TTS provider cascade: Italian Diego (Edge TTS) -> Kokoro -> macOS say."""

from __future__ import annotations

import asyncio
import logging
import platform
import shutil
import subprocess
from pathlib import Path

from autocast.config import Config
from autocast.providers.cascade import Provider

log = logging.getLogger("autocast.providers.tts")

SynthResult = tuple[str, list[dict] | None]

# Voce principale: maschile italiana Diego.
_EDGE_VOICE = "it-IT-DiegoNeural"

# Voce alternativa: maschile italiana Kokoro.
_KOKORO_VOICE = "im_nicola"


def _check_audio(path: str) -> str:
    """Check that a provider actually created a non-empty audio file."""
    audio = Path(path)

    if not audio.is_file() or audio.stat().st_size == 0:
        raise RuntimeError(f"TTS produced no audio file: {path}")

    return str(audio)


def _dry_synth(
    text: str,
    out_wav: str,
    *,
    target_len_s: float,
) -> SynthResult:
    """Create a placeholder WAV and simulated word timings for dry-run."""
    path = Path(out_wav)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()

    words = text.split()

    if not words:
        return str(path), []

    per = max(0.0, target_len_s) / len(words)

    timings = [
        {
            "word": word,
            "start": round(i * per, 3),
            "end": round((i + 1) * per, 3),
        }
        for i, word in enumerate(words)
    ]

    return str(path), timings


def build_tts_providers(
    cfg: Config,
    *,
    text: str,
    out_wav: str,
    target_len_s: float,
    dry_run: bool = False,
) -> list[Provider[SynthResult]]:
    """Build the placeholder provider used by dry-run."""
    return [
        Provider(
            "dry-tts",
            lambda: _dry_synth(
                text,
                out_wav,
                target_len_s=target_len_s,
            ),
        )
    ]


def _synth_edge(text: str, base: str, voice: str) -> str:
    """Generate Italian narration using Edge TTS."""
    try:
        import edge_tts
    except ImportError as exc:
        raise RuntimeError("edge-tts is not installed") from exc

    out = f"{base}.mp3"
    Path(out).parent.mkdir(parents=True, exist_ok=True)

    async def synthesize() -> None:
        communicate = edge_tts.Communicate(text, voice)
        await communicate.save(out)

    try:
        asyncio.run(synthesize())
    except Exception as exc:
        raise RuntimeError(f"Edge TTS failed: {exc}") from exc

    return _check_audio(out)


def _synth_kokoro(text: str, base: str, voice: str) -> str:
    """Generate Italian narration using Kokoro."""
    try:
        import numpy as np
        import soundfile as sf
        from kokoro import KPipeline
    except ImportError as exc:
        raise RuntimeError(f"Kokoro dependencies unavailable: {exc}") from exc

    out = f"{base}.wav"
    Path(out).parent.mkdir(parents=True, exist_ok=True)

    try:
        pipeline = KPipeline(lang_code="i")
        chunks = [
            audio
            for _graphemes, _phonemes, audio in pipeline(text, voice=voice)
        ]

        if not chunks:
            raise RuntimeError("Kokoro produced no audio")

        audio_data = np.concatenate(chunks)
        sf.write(out, audio_data, 24000)

    except Exception as exc:
        raise RuntimeError(f"Kokoro synthesis failed: {exc}") from exc

    return _check_audio(out)


def _synth_say(text: str, base: str) -> str:
    """Last-resort macOS system voice."""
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
        raise RuntimeError(f"macOS say failed: {proc.stderr.strip()}")

    return _check_audio(out)


def build_synth_providers(
    cfg: Config,
    *,
    text: str,
    base: str,
) -> list[Provider[str]]:
    """Try Diego first, Kokoro second, and macOS say last."""
    edge_voice = cfg.voice or _EDGE_VOICE

    return [
        Provider(
            "edge-tts-diego-it",
            lambda: _synth_edge(text, base, edge_voice),
        ),
        Provider(
            "kokoro-nicola-it",
            lambda: _synth_kokoro(text, base, _KOKORO_VOICE),
        ),
        Provider(
            "macos-say",
            lambda: _synth_say(text, base),
        ),
    ]
