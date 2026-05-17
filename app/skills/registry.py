from __future__ import annotations

from app.skills.types import SkillSpec


class SkillRegistry:
    def __init__(self, skills: list[SkillSpec]) -> None:
        self._skills = skills

    def all(self) -> list[SkillSpec]:
        return list(self._skills)

    def get(self, name: str) -> SkillSpec | None:
        normalized_name = name.strip().lower()
        for skill in self._skills:
            if skill.name.lower() == normalized_name:
                return skill

        return None
