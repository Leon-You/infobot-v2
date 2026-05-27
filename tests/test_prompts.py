from pathlib import Path

from app.agent.prompts import build_system_prompt
from app.skills.types import SkillSpec


def test_system_prompt_describes_playwright_scraping_workflow():
    prompt = build_system_prompt([])

    assert "Playwright 抓取工作流：" in prompt
    assert "run_playwright_script" in prompt
    assert "group='exploration'" in prompt
    assert "group='validation'" in prompt
    assert "reset_validation_group=True" in prompt
    assert "只有当验证成功且返回数据符合用户需求后" in prompt
    assert "不要传脚本源码或 validation_sample" in prompt
    assert "保存前系统会要求用户确认" in prompt
    assert "save_playwright_scraper" in prompt


def test_system_prompt_lets_agent_choose_selector_strategy():
    prompt = build_system_prompt([])

    assert "不要使用固定 selector 优先级" in prompt
    assert "根据实际页面分析" in prompt
    assert "语义贴合度" in prompt
    assert "data-testid >" not in prompt
    assert "ARIA >" not in prompt


def test_system_prompt_preserves_skill_loading_instructions():
    prompt = build_system_prompt(
        [
            SkillSpec(
                name="demo",
                description="Demo skill.",
                path=Path("demo/SKILL.md"),
                body="Full body.",
            )
        ]
    )

    assert "load_skill_body" in prompt
    assert "- demo: Demo skill." in prompt
