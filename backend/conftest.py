"""Pytest configuration — shared fixtures."""
from __future__ import annotations

import shutil

import pytest
from django.core.cache import cache

from apps.media import transcode

# Settings are loaded via pytest.ini DJANGO_SETTINGS_MODULE


@pytest.fixture(autouse=True)
def fast_password_hashing(settings):
    """The production hasher is slow on purpose, and most tests create users."""
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture(autouse=True)
def clear_cache():
    """Reset the cache (DRF throttle counters) around every test."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def no_ffmpeg_for_stub_videos(request, monkeypatch):
    """Most tests upload a few bytes that only look like a video; ffmpeg would refuse them."""
    if "real_ffmpeg" not in request.keywords:
        monkeypatch.setattr(transcode, "strip_video_metadata", shutil.copyfile)
