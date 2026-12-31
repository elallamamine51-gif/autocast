
"""Final mux: combine video, narration, optional music and captions."""

from __future__ import annotations

from pathlib import Path


def _concat_quote(path: str | Path) -> str:
    """Escape a path for FFmpeg concat demuxer syntax."""
    value = str(Path(path).resolve())
    return "'" + value.replace("\\", "\\\\").replace("'", "'\\''") + "'"


def _filter_quote(path: str | Path) -> str:
    """Escape a path for FFmpeg filter arguments."""
    value = str(Path(path).resolve())
    value = value.replace("\\", "\\\\")
    value = value.replace(":", "\\:")
    value = value.replace("'", "\\'")
    value = value.replace(",", "\\,")
    value = value.replace("[", "\\[")
    value = value.replace("]", "\\]")
    return value


def write_concat_list(list_path: Path, clip_paths: list[str]) -> Path:
    """Write a safely quoted FFmpeg concat list."""
    if not clip_paths:
        raise ValueError("Cannot create a concat list without video clips")

    list_path.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        f"file {_concat_quote(path)}"
        for path in clip_paths
    ]

    list_path.write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
    )

    return list_path


def build_concat_cmd(
    *,
    concat_list_path: str,
    out_path: str,
) -> list[str]:
    """Join silent clips into one video reel."""
    return [
        "ffmpeg",
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", concat_list_path,
        "-c", "copy",
        out_path,
    ]


def build_mux_cmd(
    *,
    reel_path: str,
    voice_path: str,
    out_path: str,
    music_path: str | None = None,
    captions_path: str | None = None,
    music_gain_db: float = -18.0,
) -> list[str]:
    """Combine the reel, narration, optional background music and captions."""
    cmd = [
        "ffmpeg",
        "-y",
        "-i", reel_path,
        "-i", voice_path,
    ]

    filters: list[str] = []
    audio_map = "1:a"

    if music_path:
        cmd += ["-i", music_path]

        filters.append(
            f"[2:a]volume={music_gain_db}dB[bg];"
            "[1:a][bg]amix=inputs=2:duration=first:"
            "dropout_transition=2[aout]"
        )

        audio_map = "[aout]"

    video_map = "0:v"

    if captions_path:
        subtitle_path = _filter_quote(captions_path)

        filters.append(
            f"[0:v]subtitles=filename='{subtitle_path}'[vout]"
        )

        video_map = "[vout]"

    if filters:
        cmd += [
            "-filter_complex",
            ";".join(filters),
        ]

    cmd += [
        "-map", video_map,
        "-map", audio_map,
    ]

    if captions_path:
        cmd += [
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
        ]
    else:
        cmd += ["-c:v", "copy"]

    cmd += [
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        out_path,
    ]

    return cmd
