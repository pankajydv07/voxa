"""Tests for Deepgram TTS service."""

import re
import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.services.tts import DeepgramTTS, SENTENCE_BOUNDARY


class TestDeepgramTTS:
    """Unit tests for DeepgramTTS."""

    def test_initial_state(self):
        tts = DeepgramTTS()
        assert tts._session is None

    @pytest.mark.asyncio
    async def test_synthesize_empty_text(self):
        tts = DeepgramTTS()
        result = await tts.synthesize_chunk("")
        assert result is None

    @pytest.mark.asyncio
    async def test_synthesize_whitespace_text(self):
        tts = DeepgramTTS()
        result = await tts.synthesize_chunk("   ")
        assert result is None

    @pytest.mark.asyncio
    async def test_synthesize_none_text(self):
        tts = DeepgramTTS()
        result = await tts.synthesize_chunk(None)
        assert result is None

    @pytest.mark.asyncio
    async def test_synthesize_no_api_key(self):
        tts = DeepgramTTS()
        with patch("app.services.tts.settings") as mock_settings:
            mock_settings.deepgram_api_key = "your_placeholder"
            result = await tts.synthesize_chunk("Hello world")
            assert result is None

    @pytest.mark.asyncio
    async def test_close_without_init(self):
        tts = DeepgramTTS()
        await tts.close()  # Should not raise
        assert tts._session is None

    def test_sentence_boundary_regex(self):
        text = "Hello there. How are you? I am fine! Great."
        parts = SENTENCE_BOUNDARY.split(text)
        assert len(parts) == 4
        assert parts[0] == "Hello there."
        assert parts[1] == "How are you?"
        assert parts[2] == "I am fine!"
        assert parts[3] == "Great."

    def test_sentence_boundary_no_split(self):
        text = "Hello there"
        parts = SENTENCE_BOUNDARY.split(text)
        assert len(parts) == 1
        assert parts[0] == "Hello there"

    def test_sentence_boundary_abbreviation(self):
        text = "Dr. Smith said hello. Then left."
        parts = SENTENCE_BOUNDARY.split(text)
        assert len(parts) == 3
