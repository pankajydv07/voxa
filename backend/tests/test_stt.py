"""Tests for the STT service module."""

import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.stt import DeepgramSTT


class TestDeepgramSTT:
    """Tests for Deepgram STT service."""

    def test_initial_state(self):
        stt = DeepgramSTT()
        assert not stt.is_connected
        assert stt._ws is None
        assert stt._running is False

    @pytest.mark.asyncio
    async def test_close_when_not_connected(self):
        stt = DeepgramSTT()
        await stt.close()
        assert not stt.is_connected

    @pytest.mark.asyncio
    async def test_send_audio_when_not_connected(self):
        stt = DeepgramSTT()
        # Should not raise when not connected
        await stt.send_audio(b"\x00" * 1024)

    def test_ws_url_format(self):
        from app.services.stt import DEEPGRAM_WS_URL
        assert "deepgram.com" in DEEPGRAM_WS_URL
        assert DEEPGRAM_WS_URL.startswith("wss://")
