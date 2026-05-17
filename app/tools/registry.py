from __future__ import annotations

from langchain_core.tools import BaseTool

from app.skills.registry import SkillRegistry
from app.tools.builtin import make_load_skill_body_tool


def load_builtin_tools(skill_registry: SkillRegistry) -> list[BaseTool]:
    return [make_load_skill_body_tool(skill_registry)]
