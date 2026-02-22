"""Pytest configuration and fixtures.

Sets environment variables before any app modules are imported.
"""

import os

# Set dummy env vars BEFORE anything imports app.config
os.environ.setdefault("VOXA_DEEPGRAM_API_KEY", "test_key")
os.environ.setdefault("VOXA_GEMINI_API_KEY", "test_key")
os.environ.setdefault("GOOGLE_APPLICATION_CREDENTIALS", "")

import pytest


@pytest.fixture
def tmp_data_dir(tmp_path):
    """Provide a temporary data directory for tests."""
    return tmp_path
