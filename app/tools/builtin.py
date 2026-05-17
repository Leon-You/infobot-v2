from __future__ import annotations

from langchain_core.tools import BaseTool, tool

from app.skills.registry import SkillRegistry


def make_load_skill_body_tool(skill_registry: SkillRegistry) -> BaseTool:
    @tool("load_skill_body")
    def load_skill_body(skill_name: str) -> str:
        """Load the full SKILL.md body for a project skill.

        Use this before applying a listed skill's workflow or instructions.
        The input must be the skill name shown in the available project skills catalog.
        """

        skill = skill_registry.get(skill_name)
        if skill is None:
            available = ", ".join(skill.name for skill in skill_registry.all()) or "none"
            return f"Skill not found: {skill_name}. Available skills: {available}"

        return f"Skill: {skill.name}\nPath: {skill.path}\n\n{skill.body}"

    return load_skill_body
