
"""Image provider: Pollinations Flux, with safe dry-run placeholders.

Pollinations is keyless but its availability and free usage are not guaranteed.
No paid fallback is enabled.
"""

from __future__ import annotations

import logging
import struct
import zlib
from pathlib import Path
from urllib.parse import quote

from autocast.config import Config
from autocast.providers.cascade import Provider
from autocast.util.net import get_bytes

log = logging.getLogger("autocast.providers.image")

_POLLINATIONS = "https://image.pollinations.ai/prompt/{prompt}"
_MIN_IMAGE_BYTES = 2000
_IMAGE_MAGIC = (
    b"\xff\xd8\xff",
    b"\x89PNG\r\n\x1a\n",
    b"RIFF",
    b"GIF8",
)


def _write_solid_png(
    path: Path,
    *,
    width: int,
    height: int,
    rgb: tuple[int, int, int],
) -> None:
    """Write a valid solid-color PNG using only the standard library."""

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    path.parent.mkdir(parents=True, exist_ok=True)

    signature = b"\x89PNG\r\n\x1a\n"
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    row = b"\x00" + bytes(rgb) * width
    image_data = zlib.compress(row * height, 9)

    path.write_bytes(
        signature
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", image_data)
        + chunk(b"IEND", b"")
    )


def _dry_image(
    out_path: str,
    *,
    width: int,
    height: int,
    idx: int,
) -> str:
    """Create a placeholder image for safe dry-runs."""
    palette = [
        (40, 44, 52),
        (60, 40, 70),
        (30, 60, 60),
        (70, 55, 30),
    ]

    _write_solid_png(
        Path(out_path),
        width=width,
        height=height,
        rgb=palette[idx % len(palette)],
    )
    return out_path


def _looks_like_image(data: bytes) -> bool:
    return (
        len(data) >= _MIN_IMAGE_BYTES
        and any(data.startswith(magic) for magic in _IMAGE_MAGIC)
    )


def _pollinations(
    prompt: str,
    out_path: str,
    *,
    idx: int,
    width: int,
    height: int,
) -> str:
    """Download and validate one generated image."""
    url = _POLLINATIONS.format(prompt=quote(prompt))

    data = get_bytes(
        url,
        timeout=60.0,
        retries=2,
        params={
            "width": width,
            "height": height,
            "nologo": "true",
            "model": "flux",
            "seed": 1000 + idx,
        },
    )

    if not _looks_like_image(data):
        raise ValueError(
            f"Pollinations returned invalid image data ({len(data)} bytes)"
        )

    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)

    log.info("image: Pollinations wrote %s (%d bytes)", path.name, len(data))
    return out_path


def build_image_providers(
    cfg: Config,
    *,
    prompt: str,
    out_path: str,
    idx: int,
    width: int,
    height: int,
    dry_run: bool = False,
) -> list[Provider[str]]:
    """Build the available image-provider list."""
    if dry_run:
        return [
            Provider(
                "dry-solid-png",
                lambda: _dry_image(
                    out_path,
                    width=width,
                    height=height,
                    idx=idx,
                ),
            )
        ]

    return [
        Provider(
            "pollinations-flux",
            lambda: _pollinations(
                prompt,
                out_path,
                idx=idx,
                width=width,
                height=height,
            ),
        )
    ]
