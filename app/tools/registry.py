from __future__ import annotations

from pathlib import Path

from langchain_core.tools import BaseTool

from app.browser.session import BrowserSession
from app.skills.registry import SkillRegistry
from app.tools.builtin import (
    make_load_skill_body_tool,
    make_run_playwright_script_tool,
    make_save_playwright_scraper_tool,
)


def load_builtin_tools(
    skill_registry: SkillRegistry,
    browser_session: BrowserSession | None = None,
    scraper_dir: Path | None = None,
) -> list[BaseTool]:
    tools = [
        make_load_skill_body_tool(skill_registry),
        make_save_playwright_scraper_tool()
        if scraper_dir is None
        else make_save_playwright_scraper_tool(scraper_dir),
    ]
    if browser_session is not None:
        tools.append(make_run_playwright_script_tool(browser_session))
    return tools
