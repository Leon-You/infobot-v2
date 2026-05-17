from __future__ import annotations

from pathlib import Path

import yaml

from app.skills.types import SkillSpec


def load_builtin_skills(skills_dir: Path) -> list[SkillSpec]:
    if not skills_dir.exists():
        return []

    skills: list[SkillSpec] = []
    for skill_file in sorted(skills_dir.glob("*/SKILL.md")):
        skills.append(_load_skill_file(skill_file))

    return skills


def _load_skill_file(skill_file: Path) -> SkillSpec:
    content = skill_file.read_text(encoding="utf-8")
    metadata, body = _parse_frontmatter(content, skill_file)

    return SkillSpec(
        name=metadata["name"],
        description=metadata["description"],
        path=skill_file,
        body=body,
    )


def _parse_frontmatter(content: str, skill_file: Path) -> tuple[dict[str, str], str]:
    lines = content.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError(f"{skill_file} must start with YAML frontmatter")

    closing_index: int | None = None
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            closing_index = index
            break

    if closing_index is None:
        raise ValueError(f"{skill_file} frontmatter is missing a closing ---")

    metadata = yaml.safe_load("\n".join(lines[1:closing_index])) or {}
    if not isinstance(metadata, dict):
        raise ValueError(f"{skill_file} frontmatter must be a YAML mapping")

    for required_key in ("name", "description"):
        value = metadata.get(required_key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{skill_file} frontmatter must include {required_key}")

    body = "\n".join(lines[closing_index + 1 :]).strip()
    if not body:
        raise ValueError(f"{skill_file} must include Markdown instructions after frontmatter")

    return {"name": metadata["name"].strip(), "description": metadata["description"].strip()}, body
