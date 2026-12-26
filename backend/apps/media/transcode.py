"""ffmpeg: animated GIF to a web-friendly MP4 (Living Portrait uploads), video metadata removal.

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
from django.core.files.base import File


class TranscodeError(Exception):
    """The file could not be processed; the message is safe to show to the admin."""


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
    "-map_metadata", "-1",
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


def strip_video_metadata(src: Path, dst: Path) -> None:
    """Copy picture and sound as they are; leave tags, chapters and data tracks (GPS) behind."""
    binary = shutil.which(settings.FFMPEG_BINARY)
    if binary is None:
        raise TranscodeError("Video processing is not available on this server.")
    cmd = [
        binary, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(src),
        "-map", "0:v:0", "-map", "0:a?", "-c", "copy", "-map_metadata", "-1", "-map_chapters", "-1",
        *(("-movflags", "+faststart") if dst.suffix == ".mp4" else ()), str(dst),
    ]
    try:
        result = subprocess.run(  # noqa: S603 - fixed argv, no shell
            cmd, capture_output=True, timeout=settings.GIF_TRANSCODE_TIMEOUT_SECONDS, check=False
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise TranscodeError("This video could not be processed. Try again or use another file.") from exc
    if result.returncode != 0 or not dst.exists() or dst.stat().st_size == 0:
        raise TranscodeError("This video could not be processed. Export it again as MP4 (H.264).")


def clean_video(file_obj: IO[bytes], mime: str, name: str) -> File:
    """Return the video without metadata, in a temporary file that vanishes when closed."""
    suffix = ".webm" if mime == "video/webm" else ".mp4"
    with tempfile.TemporaryDirectory(prefix="video-") as tmp:
        src, dst = Path(tmp) / f"in{suffix}", Path(tmp) / f"out{suffix}"
        file_obj.seek(0)
        with src.open("wb") as out:
            shutil.copyfileobj(file_obj, out)
        strip_video_metadata(src, dst)
        result = tempfile.TemporaryFile()  # noqa: SIM115 - closed by the storage
        with dst.open("rb") as cleaned:
            shutil.copyfileobj(cleaned, result)
    size = result.tell()
    result.seek(0)
    prepared = File(result, name=name)
    prepared.size = size
    return prepared
