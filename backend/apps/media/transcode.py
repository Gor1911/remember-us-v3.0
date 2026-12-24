"""Convert an animated GIF to a web-friendly MP4 with ffmpeg (Living Portrait uploads).

GIFs are heavy, limited to 256 colours and cannot be paused, so they are never served:
the admin may upload one and the page always gets an H.264 MP4 that the player can pause.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import IO

from django.conf import settings


class TranscodeError(Exception):
    """The GIF could not be converted; the message is safe to show to the admin."""


# H.264 in yuv420p plays everywhere; even width/height are required by the encoder;
# +faststart lets playback begin before the whole file has arrived.
_FFMPEG_ARGS: tuple[str, ...] = (
    "-c:v", "libx264",
    "-preset", "medium",
    "-crf", "20",
    "-pix_fmt", "yuv420p",
    "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
    "-movflags", "+faststart",
    "-an",
)


def gif_to_mp4(file_obj: IO[bytes]) -> bytes:
    """Return MP4 bytes for an animated GIF, or raise TranscodeError."""
    binary = shutil.which(settings.FFMPEG_BINARY)
    if binary is None:
        raise TranscodeError("GIF conversion is not available on this server. Upload an MP4 instead.")

    with tempfile.TemporaryDirectory(prefix="lp-gif-") as tmp:
        src = Path(tmp) / "in.gif"
        dst = Path(tmp) / "out.mp4"
        file_obj.seek(0)
        with src.open("wb") as out:
            shutil.copyfileobj(file_obj, out)
        file_obj.seek(0)

        cmd = [
            binary, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-f", "gif", "-i", str(src), *_FFMPEG_ARGS, str(dst),
        ]
        try:
            result = subprocess.run(  # noqa: S603 - fixed argv, no shell
                cmd,
                capture_output=True,
                timeout=settings.GIF_TRANSCODE_TIMEOUT_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise TranscodeError("The GIF took too long to convert. Try a shorter or smaller one.") from exc
        except OSError as exc:
            raise TranscodeError("GIF conversion failed to start. Upload an MP4 instead.") from exc

        if result.returncode != 0 or not dst.exists() or dst.stat().st_size == 0:
            raise TranscodeError("This GIF could not be converted. Try another file or upload an MP4.")
        return dst.read_bytes()
