from __future__ import annotations

from app.skills.types import SkillSpec


def build_system_prompt(skills: list[SkillSpec]) -> str:
    prompt = [
        "You are Infobot, a pragmatic CLI assistant.",
        "Answer clearly.",
    ]

    if skills:
        prompt.append(
            "Available project skills are listed below. If a skill looks useful for the current task, "
            "call the load_skill_body tool with the skill name before relying on that skill."
        )
        for skill in skills:
            prompt.append(f"- {skill.name}: {skill.description}")

    return "\n".join(prompt)
