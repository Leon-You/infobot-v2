from __future__ import annotations

from langchain_core.messages import BaseMessage


class InMemoryConversationStore:
    def __init__(self) -> None:
        self._messages: list[BaseMessage] = []

    def append(self, messages: list[BaseMessage]) -> None:
        self._messages.extend(messages)

    def list(self) -> list[BaseMessage]:
        return list(self._messages)
