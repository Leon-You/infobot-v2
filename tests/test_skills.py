from pathlib import Path

from app.skills.loader import load_builtin_skills
from app.skills.registry import SkillRegistry
from app.tools.builtin import make_load_skill_body_tool
from app.tools.registry import load_builtin_tools


def test_load_builtin_skills(tmp_path: Path):
    skill_dir = tmp_path / "demo"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text(
        "---\n"
        "name: demo\n"
        "description: Useful demo skill.\n"
        "---\n\n"
        "# Demo\n\n"
        "Follow these steps.",
        encoding="utf-8",
    )

    skills = load_builtin_skills(tmp_path)

    assert skills[0].name == "demo"
    assert skills[0].description == "Useful demo skill."
    assert skills[0].body == "# Demo\n\nFollow these steps."


def test_load_skill_body_tool_returns_skill_body(tmp_path: Path):
    skill_dir = tmp_path / "demo"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text(
        "---\n"
        "name: demo\n"
        "description: Useful demo skill.\n"
        "---\n\n"
        "# Demo\n\n"
        "Follow these steps.",
        encoding="utf-8",
    )
    registry = SkillRegistry(load_builtin_skills(tmp_path))
    tool = make_load_skill_body_tool(registry)

    result = tool.invoke({"skill_name": "demo"})

    assert "Skill: demo" in result
    assert "Follow these steps." in result


def test_load_skill_body_tool_reports_available_skills(tmp_path: Path):
    skill_dir = tmp_path / "demo"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text(
        "---\n"
        "name: demo\n"
        "description: Useful demo skill.\n"
        "---\n\n"
        "# Demo\n\n"
        "Follow these steps.",
        encoding="utf-8",
    )
    registry = SkillRegistry(load_builtin_skills(tmp_path))
    tool = make_load_skill_body_tool(registry)

    result = tool.invoke({"skill_name": "missing"})

    assert "Skill not found: missing" in result
    assert "Available skills: demo" in result


def test_builtin_tools_include_core_tools():
    tools = load_builtin_tools(SkillRegistry([]))

    assert [tool.name for tool in tools] == [
        "load_skill_body",
        "save_playwright_scraper",
    ]


def test_load_builtin_skills_requires_frontmatter(tmp_path: Path):
    skill_dir = tmp_path / "demo"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text("# Demo\n\nUseful demo skill.", encoding="utf-8")

    try:
        load_builtin_skills(tmp_path)
    except ValueError as error:
        assert "must start with YAML frontmatter" in str(error)
    else:
        raise AssertionError("Expected missing frontmatter to fail")


def test_load_builtin_skills_parses_yaml_frontmatter(tmp_path: Path):
    skill_dir = tmp_path / "demo"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text(
        "---\n"
        "name: demo\n"
        'description: "Use when input includes YAML-style values: key: value."\n'
        "---\n\n"
        "# Demo\n\n"
        "Follow these steps.",
        encoding="utf-8",
    )

    skills = load_builtin_skills(tmp_path)

    assert skills[0].description == "Use when input includes YAML-style values: key: value."
