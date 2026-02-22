"""Nebius AI (OpenAI-compatible) multimodal LLM service."""

import asyncio
import logging
from typing import AsyncGenerator, Optional

from openai import AsyncOpenAI

from app.config import settings
from app.models.conversation import MemoryContext

logger = logging.getLogger(__name__)


class NebiusLLM:
    """Multimodal reasoning with Nebius AI (Gemma 3) — text + image → streaming text."""

    def __init__(self):
        self._client: Optional[AsyncOpenAI] = None
        self._is_generating = False

    def initialize(self) -> None:
        """Initialize the OpenAI-compatible client."""
        if not settings.nebius_api_key or settings.nebius_api_key.startswith("your_"):
            logger.warning("Nebius API key not set — LLM will fail")
        
        self._client = AsyncOpenAI(
            base_url=settings.nebius_base_url,
            api_key=settings.nebius_api_key,
        )
        logger.info(f"Nebius LLM initialized with model: {settings.nebius_model}")

    async def generate_streaming(
        self,
        transcript: str,
        screenshot_b64: Optional[str] = None,
        memory: Optional[MemoryContext] = None,
    ) -> AsyncGenerator[str, None]:
        """Send multimodal request and stream response tokens via OpenAI API.

        Args:
            transcript: User's spoken text.
            screenshot_b64: Base64-encoded PNG of the active window.
            memory: Conversation context to inject.

        Yields:
            Response text chunks.
        """
        if not self._client:
            self.initialize()

        self._is_generating = True

        # System prompt with memory context
        system_content = settings.system_prompt
        if memory:
            memory_text = memory.to_prompt_text()
            if memory_text:
                system_content += f"\n\n{memory_text}"

        # Build the user message content
        content = []
        
        # Add text transcript
        content.append({
            "type": "text",
            "text": transcript
        })

        # Add screenshot if available
        if screenshot_b64:
            content.append({
                "type": "image_url",
                "image_url": {
                    "url": f"data:image/png;base64,{screenshot_b64}"
                }
            })

        messages = [
            {"role": "system", "content": system_content},
            {"role": "user", "content": content}
        ]

        try:
            stream = await self._client.chat.completions.create(
                model=settings.nebius_model,
                messages=messages,
                max_tokens=2048,
                temperature=0.7,
                stream=True,
                extra_body={
                    "top_k": 50
                }
            )

            async for chunk in stream:
                if not self._is_generating:
                    break
                
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content

        except Exception as e:
            logger.error(f"Nebius generation error: {e}")
            yield f"I encountered an error with the LLM service: {str(e)}"
        finally:
            self._is_generating = False

    def cancel(self) -> None:
        """Cancel the current generation."""
        self._is_generating = False
        logger.info("Nebius generation cancelled")
