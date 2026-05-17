from __future__ import annotations

from typing import Annotated, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages

from app.skills.types import SkillSpec


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    skills: list[SkillSpec]
