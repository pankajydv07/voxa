"""Memory manager — SQLite for structured storage, LanceDB for semantic search."""

import asyncio
import json
import logging
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from app.config import settings
from app.models.conversation import ConversationTurn, MemoryContext, Role

logger = logging.getLogger(__name__)


class MemoryManager:
    """Manages conversation memory with SQLite + optional semantic search."""

    def __init__(self):
        self._db_path: Optional[Path] = None
        self._conn: Optional[sqlite3.Connection] = None
        self._session_id: str = str(uuid.uuid4())

    async def initialize(self) -> None:
        """Set up the database."""
        self._db_path = settings.data_dir / settings.sqlite_db
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self._db_path))
        self._conn.row_factory = sqlite3.Row
        self._create_tables()
        logger.info(f"Memory initialized at {self._db_path}")

    def _create_tables(self) -> None:
        """Create conversation storage tables."""
        if not self._conn:
            return

        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS turns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                has_screenshot INTEGER DEFAULT 0,
                screenshot_summary TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        self._conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_turns_session
            ON turns(session_id)
        """)
        self._conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_turns_timestamp
            ON turns(timestamp DESC)
        """)
        self._conn.commit()

    async def store(self, turn: ConversationTurn) -> None:
        """Save a conversation turn."""
        if not self._conn:
            return

        turn.session_id = self._session_id

        self._conn.execute(
            """
            INSERT INTO turns (session_id, role, content, has_screenshot, screenshot_summary, timestamp)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                turn.session_id,
                turn.role.value,
                turn.content,
                1 if turn.has_screenshot else 0,
                turn.screenshot_summary,
                turn.timestamp.isoformat(),
            ),
        )
        self._conn.commit()

    async def get_recent(self, n: Optional[int] = None) -> list[ConversationTurn]:
        """Get the N most recent turns from the current session."""
        if not self._conn:
            return []

        n = n or settings.recent_turns
        cursor = self._conn.execute(
            """
            SELECT role, content, has_screenshot, screenshot_summary, timestamp
            FROM turns
            WHERE session_id = ?
            ORDER BY timestamp DESC
            LIMIT ?
            """,
            (self._session_id, n),
        )

        turns = []
        for row in reversed(cursor.fetchall()):
            turns.append(
                ConversationTurn(
                    role=Role(row["role"]),
                    content=row["content"],
                    has_screenshot=bool(row["has_screenshot"]),
                    screenshot_summary=row["screenshot_summary"],
                    timestamp=datetime.fromisoformat(row["timestamp"]),
                    session_id=self._session_id,
                )
            )
        return turns

    async def search(self, query: str, k: Optional[int] = None) -> list[ConversationTurn]:
        """Search conversation history (basic keyword search for MVP).

        TODO: Replace with LanceDB vector search in Phase 4.
        """
        if not self._conn:
            return []

        k = k or settings.max_memory_results
        # Simple LIKE-based search for MVP
        cursor = self._conn.execute(
            """
            SELECT role, content, has_screenshot, screenshot_summary, timestamp, session_id
            FROM turns
            WHERE content LIKE ?
            ORDER BY timestamp DESC
            LIMIT ?
            """,
            (f"%{query}%", k),
        )

        return [
            ConversationTurn(
                role=Role(row["role"]),
                content=row["content"],
                has_screenshot=bool(row["has_screenshot"]),
                screenshot_summary=row["screenshot_summary"],
                timestamp=datetime.fromisoformat(row["timestamp"]),
                session_id=row["session_id"],
            )
            for row in cursor.fetchall()
        ]

    async def build_context(self, query: str) -> MemoryContext:
        """Build a MemoryContext for the LLM with recent turns + relevant history."""
        recent = await self.get_recent()
        relevant = await self.search(query)

        # Deduplicate: remove recent turns from relevant results
        recent_contents = {t.content for t in recent}
        relevant = [r for r in relevant if r.content not in recent_contents]

        return MemoryContext(
            recent_turns=recent,
            relevant_memories=relevant,
        )

    def new_session(self) -> str:
        """Start a new conversation session."""
        self._session_id = str(uuid.uuid4())
        logger.info(f"New session: {self._session_id}")
        return self._session_id

    async def close(self) -> None:
        """Close the database connection."""
        if self._conn:
            self._conn.close()
            self._conn = None
        logger.info("Memory manager closed")
