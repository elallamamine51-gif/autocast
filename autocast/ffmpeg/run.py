
"""FFmpeg/ffprobe helpers for running commands and inspecting media."""

from __future__ import annotations

import functools
import logging
import math
import re
import subprocess
from pathlib import Path

log = logging.getLogger("autocast.ffmpeg")


class FFmpegError(RuntimeError):
    """FFmpeg or ffprobe command failed."""


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    """Run a command and convert execution errors into FFmpegError."""
    log.info("media command: %s", " ".join(cmd))

    try:
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError as exc:
        raise FFmpegError(f"Required program not found: {cmd[0]}") from exc
    except OSError as exc:
        raise FFmpegError(f"Could not run {cmd[0]}: {exc}") from exc


def run_ffmpeg(cmd: list[str]) -> None:
    """Run FFmpeg and raise an informative error on failure."""
    proc = _run(cmd)

    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-12:])
        raise FFmpegError(
            f"{cmd[0]} exited {proc.returncode}:\n{tail}"
        )


def probe_duration(path: str | Path) -> float:
    """Return media duration in seconds, or 0.0 if unavailable."""
    proc = _run([
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=nokey=1:noprint_wrappers=1",
        str(path),
    ])

    if proc.returncode != 0:
        return 0.0

    try:
        duration = float(proc.stdout.strip())
    except ValueError:
        return 0.0

    return duration if math.isfinite(duration) and duration > 0 else 0.0


_VOL_RE = re.compile(r"(mean|max)_volume:\s*(-?\d+(?:\.\d+)?) dB")


def detect_volume(path: str | Path) -> tuple[float, float]:
    """Return mean and maximum audio volume in dB."""
    proc = _run([
        "ffmpeg",
        "-hide_banner",
        "-i", str(path),
        "-af", "volumedetect",
        "-f", "null",
        "-",
    ])

    if proc.returncode != 0:
        return float("-inf"), float("-inf")

    readings: dict[str, float] = {}

    for kind, value in _VOL_RE.findall(proc.stderr):
        readings[kind] = float(value)

    return (
        readings.get("mean", float("-inf")),
        readings.get("max", float("-inf")),
    )


@functools.lru_cache(maxsize=None)
def has_filter(name: str) -> bool:
    """Check whether the installed FFmpeg supports a filter."""
    try:
        proc = _run(["ffmpeg", "-hide_banner", "-filters"])
    except FFmpegError:
        return False

    if proc.returncode != 0:
        return False

    for line in proc.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] == name:
            return True

    return False


_A_RATE = "24000"
_A_CH = "1"


def pad_audio_to(
    in_path: str | Path,
    out_path: str | Path,
    duration_s: float,
) -> None:
    """Convert audio to mono 24 kHz WAV and pad it to the requested duration."""
    if duration_s <= 0 or not math.isfinite(duration_s):
        raise ValueError("Audio duration must be a positive finite number")

    run_ffmpeg([
        "ffmpeg",
        "-y",
        "-i", str(in_path),
        "-af", "apad",
        "-t", f"{duration_s:.3f}",
        "-ar", _A_RATE,
        "-ac", _A_CH,
        "-c:a", "pcm_s16le",
        str(out_path),
    ])

    if probe_duration(out_path) <= 0:
        raise FFmpegError(f"Audio output is empty or invalid: {out_path}")


def _concat_quote(path: str | Path) -> str:
    """Escape a path for FFmpeg concat demuxer syntax."""
    value = str(Path(path).resolve())
    return "'" + value.replace("\\", "\\\\").replace("'", "'\\''") + "'"


def concat_audio(
    wav_paths: list[str],
    out_path: str | Path,
    list_path: str | Path,
) -> None:
    """Concatenate normalized WAV files into one voice track."""
    if not wav_paths:
        raise ValueError("Cannot concatenate an empty audio list")

    lp = Path(list_path)
    lp.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        f"file {_concat_quote(path)}"
        for path in wav_paths
    ]

    lp.write_text("\n".join(lines) + "\n", encoding="utf-8")

    run_ffmpeg([
        "ffmpeg",
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(lp),
        "-ar", _A_RATE,
        "-ac", _A_CH,
        "-c:a", "pcm_s16le",
        str(out_path),
    ])

    if probe_duration(out_path) <= 0:
        raise FFmpegError(f"Concatenated audio is empty or invalid: {out_path}")
