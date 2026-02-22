"""Deepgram Aura Text-to-Speech streaming service.

Uses the same Deepgram API key as STT — no separate Google Cloud billing needed.
Endpoint: POST https://api.deepgram.com/v1/speak?model=aura-2-thalia-en
Returns streamed audio (linear16 PCM at 24kHz by default, or mp3).
"""

import asyncio
import io
import logging
import re
from typing import AsyncGenerator, Optional

import aiohttp

from app.config import settings

logger = logging.getLogger(__name__)

# Sentence boundary for chunking streaming text into natural phrases
SENTENCE_BOUNDARY = re.compile(r'(?<=[.!?])\s+')

DEEPGRAM_TTS_URL = "https://api.deepgram.com/v1/speak"


class DeepgramTTS:
    """Converts streaming text to audio via Deepgram Aura TTS."""

    def __init__(self):
        self._session: Optional[aiohttp.ClientSession] = None

    async def initialize(self) -> None:
        """Initialize the HTTP session."""
        self._session = aiohttp.ClientSession()
        logger.info("Deepgram TTS initialized")

    async def synthesize_chunk(self, text: str) -> Optional[bytes]:
        """Synthesize a single text chunk into LINEAR16 PCM audio bytes."""
        if not text or not text.strip():
            return None

        api_key = settings.deepgram_api_key
        if not api_key or api_key.startswith("your_"):
            logger.warning("Deepgram API key not set — TTS unavailable")
            return None

        if not self._session:
            await self.initialize()

        try:
            headers = {
                "Authorization": f"Token {api_key}",
                "Content-Type": "application/json",
            }

            # Request linear16 PCM at our sample rate for direct playback
            params = {
                "model": settings.tts_voice,
                "encoding": "linear16",
                "sample_rate": str(settings.sample_rate),
            }

            payload = {"text": text.strip()}

            async with self._session.post(
                DEEPGRAM_TTS_URL,
                headers=headers,
                params=params,
                json=payload,
            ) as resp:
                if resp.status != 200:
                    error_text = await resp.text()
                    logger.error(f"TTS error {resp.status}: {error_text[:200]}")
                    return None

                audio_data = await resp.read()
                return audio_data if audio_data else None

        except Exception as e:
            logger.error(f"TTS synthesis error: {e}")
            return None

    async def stream_text_to_audio(
        self, text_stream: AsyncGenerator[str, None]
    ) -> AsyncGenerator[bytes, None]:
        """Buffer streaming text into sentences, synthesize each to audio."""
        buffer = ""

        async for text_chunk in text_stream:
            buffer += text_chunk
            sentences = SENTENCE_BOUNDARY.split(buffer)

            if len(sentences) > 1:
                for sentence in sentences[:-1]:
                    sentence = sentence.strip()
                    if sentence:
                        audio = await self.synthesize_chunk(sentence)
                        if audio:
                            yield audio
                buffer = sentences[-1]

        # Flush remaining buffer
        remaining = buffer.strip()
        if remaining:
            audio = await self.synthesize_chunk(remaining)
            if audio:
                yield audio

    async def close(self) -> None:
        """Close the HTTP session."""
        if self._session:
            await self._session.close()
            self._session = None
        logger.info("Deepgram TTS closed")
