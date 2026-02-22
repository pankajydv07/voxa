"""Tests for the memory service and screen diff detector."""

import pytest
import tempfile
from pathlib import Path
from unittest.mock import patch

from app.services.memory import MemoryManager
from app.services.screen import ScreenDiffDetector
from app.models.conversation import ConversationTurn, Role


class TestMemoryManager:
    """Tests for SQLite-based memory manager."""

    @pytest.mark.asyncio
    async def test_initialize_creates_db(self, tmp_path):
        with patch("app.services.memory.settings") as mock_settings:
            mock_settings.data_dir = tmp_path
            mock_settings.sqlite_db = "test.db"
            mock_settings.recent_turns = 5
            mock_settings.max_memory_results = 5

            mm = MemoryManager()
            await mm.initialize()

            assert (tmp_path / "test.db").exists()
            await mm.close()

    @pytest.mark.asyncio
    async def test_store_and_retrieve(self, tmp_path):
        with patch("app.services.memory.settings") as mock_settings:
            mock_settings.data_dir = tmp_path
            mock_settings.sqlite_db = "test.db"
            mock_settings.recent_turns = 5
            mock_settings.max_memory_results = 5

            mm = MemoryManager()
            await mm.initialize()

            turn = ConversationTurn(
                role=Role.USER,
                content="What is Python?",
            )
            await mm.store(turn)

            recent = await mm.get_recent(5)
            assert len(recent) == 1
            assert recent[0].content == "What is Python?"
            assert recent[0].role == Role.USER

            await mm.close()

    @pytest.mark.asyncio
    async def test_search(self, tmp_path):
        with patch("app.services.memory.settings") as mock_settings:
            mock_settings.data_dir = tmp_path
            mock_settings.sqlite_db = "test.db"
            mock_settings.recent_turns = 5
            mock_settings.max_memory_results = 5

            mm = MemoryManager()
            await mm.initialize()

            await mm.store(ConversationTurn(role=Role.USER, content="I love Python programming"))
            await mm.store(ConversationTurn(role=Role.USER, content="JavaScript is also good"))

            results = await mm.search("Python")
            assert len(results) == 1
            assert "Python" in results[0].content

            await mm.close()

    @pytest.mark.asyncio
    async def test_new_session(self, tmp_path):
        with patch("app.services.memory.settings") as mock_settings:
            mock_settings.data_dir = tmp_path
            mock_settings.sqlite_db = "test.db"
            mock_settings.recent_turns = 5
            mock_settings.max_memory_results = 5

            mm = MemoryManager()
            await mm.initialize()

            old_id = mm._session_id
            new_id = mm.new_session()
            assert old_id != new_id

            await mm.close()

    @pytest.mark.asyncio
    async def test_build_context(self, tmp_path):
        with patch("app.services.memory.settings") as mock_settings:
            mock_settings.data_dir = tmp_path
            mock_settings.sqlite_db = "test.db"
            mock_settings.recent_turns = 5
            mock_settings.max_memory_results = 5

            mm = MemoryManager()
            await mm.initialize()

            await mm.store(ConversationTurn(role=Role.USER, content="Hello"))
            await mm.store(ConversationTurn(role=Role.ASSISTANT, content="Hi there!"))

            context = await mm.build_context("Hello")
            assert len(context.recent_turns) == 2
            await mm.close()


class TestScreenDiffDetector:
    """Tests for screen diff detection."""

    def test_first_screenshot_always_changed(self):
        detector = ScreenDiffDetector()
        assert detector.has_changed("abc123")

    def test_identical_screenshot_not_changed(self):
        detector = ScreenDiffDetector()
        detector.has_changed("screenshot_data_1")
        assert not detector.has_changed("screenshot_data_1")

    def test_different_screenshot_changed(self):
        detector = ScreenDiffDetector()
        detector.has_changed("screenshot_data_1")
        assert detector.has_changed("screenshot_data_2")

    def test_reset(self):
        detector = ScreenDiffDetector()
        detector.has_changed("screenshot_data_1")
        detector.reset()
        # After reset, next screenshot should be treated as first
        assert detector.has_changed("screenshot_data_1")
