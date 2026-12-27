
"""Maintains conversation history for repository Q&A."""
import re
from collections import defaultdict
from typing import Any


class ConversationContext:
    """Manage recent conversation history for multiple sessions."""

    @staticmethod
    def is_followup_question(question: str) -> bool:
        """Detect questions that depend on previous conversation."""

        question = question.lower().strip()

        patterns = [
            r"\bthis\b",
            r"\bthat\b",
            r"\bthese\b",
            r"\bthose\b",
            r"\bit\b",
            r"\bthey\b",
            r"\bits\b",
            r"\btheir\b",
            r"\babove\b",
            r"\bprevious\b",
            r"^and\b",
            r"^what about\b",
            r"^why\??$",
            r"^how\??$",
            r"^explain more\b",
            r"^tell me more\b",
            r"^continue\b",
            r"^give an example\b",
        ]

        return any(
            re.search(pattern, question)
            for pattern in patterns
        )

    def __init__(self, max_turns: int = 5):
        if max_turns < 1:
            raise ValueError("max_turns must be at least 1.")

        self.max_turns = max_turns
        self._sessions: dict[str, list[dict[str, str]]] = defaultdict(list)

    def add_turn(
        self,
        session_id: str,
        question: str,
        answer: str,
    ) -> None:
        """Store one user question and assistant answer."""

        if not session_id or not session_id.strip():
            raise ValueError("Session ID cannot be empty.")

        if not question or not question.strip():
            raise ValueError("Question cannot be empty.")

        if not answer or not answer.strip():
            raise ValueError("Answer cannot be empty.")

        history = self._sessions[session_id]

        history.append({
            "role": "user",
            "content": question.strip(),
        })

        history.append({
            "role": "assistant",
            "content": answer.strip(),
        })

        # Keep only the most recent complete conversation turns.
       

    def get_history(
        self,
        session_id: str,
    ) -> list[dict[str, str]]:

        history = self._sessions.get(session_id, [])

        return list(
            history[-(self.max_turns * 2):]
        )
    def get_full_history(
        self,
        session_id: str,
    ) -> list[dict[str, str]]:

        return list(
            self._sessions.get(session_id, [])
        )

    def build_retrieval_query(
        self,
        session_id: str,
        question: str,
    ) -> str:
        """
        Enrich a follow-up question with recent conversation context.

        This is a lightweight context-enrichment strategy.
        It does not perform LLM-based query rewriting.
        """

        if not question or not question.strip():
            raise ValueError("Question cannot be empty.")

        history = self.get_history(session_id)

        if not history:
            return question.strip()

        recent_history = history[-4:]

        context_parts = []

        for message in recent_history:
            role = message["role"].upper()
            content = message["content"]

            context_parts.append(f"{role}: {content}")

        context_text = "\n".join(context_parts)

        return (
            f"Previous conversation:\n{context_text}\n\n"
            f"Current question: {question.strip()}"
        )

    def clear_history(self, session_id: str) -> None:
        """Clear conversation history for a session."""

        self._sessions.pop(session_id, None)

    def get_session_count(self) -> int:
        """Return the number of active conversation sessions."""

        return len(self._sessions)
