"""Voxa Backend — FastAPI WebSocket orchestrator.

Orchestrates the STT → LLM → TTS pipeline via a single WebSocket connection.
"""

import asyncio
import base64
import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.models.conversation import ConversationTurn, Role
from app.services.llm import NebiusLLM
from app.services.memory import MemoryManager
from app.services.stt import DeepgramSTT
from app.services.tts import DeepgramTTS
from app.services.screen import ScreenDiffDetector
from app.utils.audio import base64_to_pcm, pcm_to_base64

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


# Shared services
memory = MemoryManager()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """App startup/shutdown lifecycle."""
    await memory.initialize()
    logger.info(f"Voxa backend started on {settings.host}:{settings.port}")
    yield
    await memory.close()
    logger.info("Voxa backend shut down")


app = FastAPI(title="Voxa", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class VoiceSession:
    """Manages a single voice conversation session over WebSocket."""

    def __init__(self, ws: WebSocket):
        self.ws = ws
        self.stt = DeepgramSTT()
        self.llm = NebiusLLM()
        self.tts = DeepgramTTS()
        self.screen_detector = ScreenDiffDetector()
        self._current_transcript = ""
        self._latest_screenshot: Optional[str] = None
        self._generation_task: Optional[asyncio.Task] = None
        self._is_generating = False

    async def initialize(self) -> None:
        """Set up all services."""
        self.llm.initialize()
        await self.tts.initialize()
        await self.stt.connect(on_transcript=self._on_transcript)

    async def _on_transcript(
        self, transcript: str, is_final: bool, speech_final: bool
    ) -> None:
        """Handle STT transcript events."""
        if not transcript and speech_final:
            # Utterance ended — trigger LLM generation
            if self._current_transcript.strip():
                await self._handle_query(self._current_transcript.strip())
                self._current_transcript = ""
            return

        if is_final:
            self._current_transcript += " " + transcript
        
        # Send interim/final transcript to frontend
        await self._send({
            "type": "transcript",
            "text": transcript,
            "is_final": is_final,
            "speech_final": speech_final,
            "accumulated": self._current_transcript.strip(),
        })

    async def _handle_query(self, query: str) -> None:
        """Process a complete user query through LLM → TTS."""
        # Cancel any ongoing generation
        await self._interrupt()
        self._is_generating = True

        try:
            # Store user turn
            user_turn = ConversationTurn(
                role=Role.USER,
                content=query,
                has_screenshot=self._latest_screenshot is not None,
            )
            await memory.store(user_turn)

            # Build memory context
            context = await memory.build_context(query)

            # Notify frontend that we're thinking
            await self._send({"type": "state", "state": "thinking"})

            # Stream LLM response
            full_response = ""
            
            async def text_stream():
                nonlocal full_response
                async for chunk in self.llm.generate_streaming(
                    transcript=query,
                    screenshot_b64=self._latest_screenshot,
                    memory=context,
                ):
                    if not self._is_generating:
                        break
                    full_response += chunk
                    await self._send({
                        "type": "response_text",
                        "text": chunk,
                        "accumulated": full_response,
                    })
                    yield chunk

            # Notify frontend that we're speaking
            await self._send({"type": "state", "state": "speaking"})

            # Stream TTS audio
            async for audio_bytes in self.tts.stream_text_to_audio(text_stream()):
                if not self._is_generating:
                    break
                await self._send({
                    "type": "response_audio",
                    "audio": pcm_to_base64(audio_bytes),
                })

            # Store assistant turn
            if full_response:
                assistant_turn = ConversationTurn(
                    role=Role.ASSISTANT,
                    content=full_response,
                )
                await memory.store(assistant_turn)

            await self._send({"type": "state", "state": "idle"})
            await self._send({"type": "response_done"})

        except asyncio.CancelledError:
            logger.info("Generation cancelled")
        except Exception as e:
            logger.error(f"Query handling error: {e}")
            await self._send({"type": "error", "message": str(e)})
        finally:
            self._is_generating = False

    async def _interrupt(self) -> None:
        """Stop any ongoing generation."""
        self._is_generating = False
        self.llm.cancel()
        if self._generation_task and not self._generation_task.done():
            self._generation_task.cancel()
            try:
                await self._generation_task
            except asyncio.CancelledError:
                pass
        await self._send({"type": "interrupted"})

    async def handle_message(self, data: dict) -> None:
        """Route incoming WebSocket messages."""
        msg_type = data.get("type", "")

        if msg_type == "audio_chunk":
            audio_b64 = data.get("audio", "")
            if audio_b64:
                audio_bytes = base64_to_pcm(audio_b64)
                await self.stt.send_audio(audio_bytes)

        elif msg_type == "screenshot":
            image_b64 = data.get("image")
            if image_b64 and self.screen_detector.has_changed(image_b64):
                self._latest_screenshot = image_b64
                await self._send({"type": "screenshot_received"})

        elif msg_type == "text_query":
            # Direct text input (fallback for non-voice)
            query = data.get("text", "").strip()
            if query:
                self._generation_task = asyncio.create_task(
                    self._handle_query(query)
                )

        elif msg_type == "interrupt":
            await self._interrupt()

        elif msg_type == "new_session":
            session_id = memory.new_session()
            await self._send({"type": "session_started", "session_id": session_id})

        elif msg_type == "ping":
            await self._send({"type": "pong"})

    async def _send(self, data: dict) -> None:
        """Send JSON message to the frontend."""
        try:
            await self.ws.send_json(data)
        except Exception as e:
            logger.error(f"WebSocket send error: {e}")

    async def close(self) -> None:
        """Clean up session resources."""
        self._is_generating = False
        await self.stt.close()
        await self.tts.close()


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    """Main WebSocket endpoint — one session per connection."""
    await ws.accept()
    session = VoiceSession(ws)

    try:
        await session.initialize()
        await session._send({"type": "connected", "version": "0.1.0"})

        while True:
            raw = await ws.receive_text()
            data = json.loads(raw)
            await session.handle_message(data)

    except WebSocketDisconnect:
        logger.info("Client disconnected")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
    finally:
        await session.close()


@app.get("/health")
async def health():
    return {"status": "ok", "version": "0.1.0"}
