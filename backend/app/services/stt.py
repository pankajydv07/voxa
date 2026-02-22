"""Deepgram streaming Speech-to-Text service."""

import asyncio
import json
import logging
from typing import Callable, Optional

import websockets
from websockets.protocol import State

from app.config import settings

logger = logging.getLogger(__name__)

DEEPGRAM_WS_URL = "wss://api.deepgram.com/v1/listen"


def _ws_is_open(ws) -> bool:
    """Check if a websocket connection is open (compatible with all websockets versions)."""
    try:
        return ws.state == State.OPEN
    except Exception:
        return False


class DeepgramSTT:
    """Streams raw audio to Deepgram and yields transcript events."""

    def __init__(self):
        self._ws = None
        self._running = False
        self._on_transcript: Optional[Callable] = None

    @property
    def is_connected(self) -> bool:
        return self._ws is not None and _ws_is_open(self._ws)

    async def connect(self, on_transcript: Callable) -> None:
        """Open streaming connection to Deepgram. Non-fatal on failure."""
        self._on_transcript = on_transcript

        # Skip connection if API key is missing or placeholder
        api_key = settings.deepgram_api_key
        if not api_key or api_key.startswith("your_"):
            logger.warning("Deepgram API key not set — voice input disabled, text input still works")
            return

        params = (
            f"?encoding=linear16"
            f"&sample_rate={settings.sample_rate}"
            f"&channels={settings.channels}"
            f"&model=nova-2"
            f"&punctuate=true"
            f"&interim_results=true"
            f"&endpointing=500"
            f"&utterance_end_ms=1000"
            f"&smart_format=true"
        )

        headers = {"Authorization": f"Token {api_key}"}

        try:
            self._ws = await websockets.connect(
                f"{DEEPGRAM_WS_URL}{params}",
                additional_headers=headers,
                ping_interval=20,
                ping_timeout=10,
            )
            self._running = True
            logger.info("Connected to Deepgram STT")
            asyncio.create_task(self._receive_loop())
        except Exception as e:
            logger.warning(f"Deepgram STT unavailable ({e}) — voice input disabled, text input still works")
            self._ws = None

    async def send_audio(self, audio_bytes: bytes) -> None:
        """Send raw audio chunk to Deepgram."""
        if self._ws and _ws_is_open(self._ws):
            try:
                await self._ws.send(audio_bytes)
            except Exception as e:
                logger.error(f"Error sending audio: {e}")

    async def _receive_loop(self) -> None:
        """Listen for transcript events from Deepgram."""
        if not self._ws:
            return

        try:
            async for message in self._ws:
                data = json.loads(message)

                if data.get("type") == "Results":
                    channel = data.get("channel", {})
                    alternatives = channel.get("alternatives", [])
                    if not alternatives:
                        continue

                    transcript = alternatives[0].get("transcript", "").strip()
                    is_final = data.get("is_final", False)
                    speech_final = data.get("speech_final", False)

                    if transcript and self._on_transcript:
                        await self._on_transcript(
                            transcript=transcript,
                            is_final=is_final,
                            speech_final=speech_final,
                        )

                elif data.get("type") == "UtteranceEnd":
                    if self._on_transcript:
                        await self._on_transcript(
                            transcript="",
                            is_final=True,
                            speech_final=True,
                        )

        except websockets.exceptions.ConnectionClosed:
            logger.info("Deepgram connection closed")
        except Exception as e:
            logger.error(f"Error in Deepgram receive loop: {e}")
        finally:
            self._running = False

    async def close(self) -> None:
        """Close the Deepgram connection."""
        self._running = False
        if self._ws:
            try:
                if _ws_is_open(self._ws):
                    await self._ws.send(json.dumps({"type": "CloseStream"}))
                    await self._ws.close()
            except Exception:
                pass
            finally:
                self._ws = None
        logger.info("Deepgram STT closed")
