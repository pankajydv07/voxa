"""Tests for the Nebius AI LLM service module."""

import pytest
from unittest.mock import MagicMock, patch

from app.services.llm import NebiusLLM
from app.models.conversation import ConversationTurn, MemoryContext, Role


class TestNebiusLLM:
    """Tests for Nebius LLM service."""

    def test_initial_state(self):
        llm = NebiusLLM()
        assert llm._client is None
        assert llm._is_generating is False

    def test_cancel_when_no_task(self):
        llm = NebiusLLM()
        # Should not raise
        llm.cancel()
        assert llm._is_generating is False

    def test_memory_context_formatting(self):
        """Test that MemoryContext produces correct LLM prompt text."""
        context = MemoryContext(
            recent_turns=[
                ConversationTurn(role=Role.USER, content="Hello"),
                ConversationTurn(role=Role.ASSISTANT, content="Hi there!"),
            ],
            relevant_memories=[
                ConversationTurn(role=Role.USER, content="My name is Alex"),
            ],
        )

        prompt_text = context.to_prompt_text()
        assert "Relevant Past Context" in prompt_text
        assert "My name is Alex" in prompt_text
        assert "Recent Conversation" in prompt_text
        assert "Hello" in prompt_text
        assert "Hi there!" in prompt_text

    def test_empty_memory_context(self):
        context = MemoryContext()
        assert context.to_prompt_text() == ""
