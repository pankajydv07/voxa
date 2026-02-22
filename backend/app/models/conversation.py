"""Conversation data models."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class Role(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


@dataclass
class ConversationTurn:
    role: Role
    content: str
    timestamp: datetime = field(default_factory=datetime.utcnow)
    session_id: str = ""
    has_screenshot: bool = False
    screenshot_summary: Optional[str] = None


@dataclass
class MemoryContext:
    """Retrieved memories injected into the LLM prompt."""
    recent_turns: list[ConversationTurn] = field(default_factory=list)
    relevant_memories: list[ConversationTurn] = field(default_factory=list)

    def to_prompt_text(self) -> str:
        parts = []
        if self.relevant_memories:
            parts.append("=== Relevant Past Context ===")
            for m in self.relevant_memories:
                parts.append(f"[{m.role.value}] {m.content}")
            parts.append("")

        if self.recent_turns:
            parts.append("=== Recent Conversation ===")
            for t in self.recent_turns:
                parts.append(f"[{t.role.value}] {t.content}")

        return "\n".join(parts)
