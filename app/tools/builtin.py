from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from langchain_core.tools import BaseTool, tool

from app.browser.script_runner import run_playwright_script as execute_playwright_script
from app.browser.session import BrowserSession
from app.scrapers.store import DEFAULT_SCRAPER_DIR
from app.scrapers.store import save_playwright_scraper as write_playwright_scraper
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


def make_run_playwright_script_tool(browser_session: BrowserSession) -> BaseTool:
    @tool("run_playwright_script")
    async def run_playwright_script(
        script: str,
        group: Literal["exploration", "validation"] = "exploration",
        target: Literal["current", "fresh", "page_id"] = "current",
        page_id: str | None = None,
        url: str | None = None,
        label: str | None = None,
        reset_validation_group: bool = False,
        timeout_ms: int = 10_000,
        max_payload_chars: int = 20_000,
    ) -> str:
        """Run a constrained async Python Playwright script on a managed browser page.

        Use this for both page exploration and scraper validation.

        Args:
            script: Async Python code to run. A Playwright `page` variable is
                available. Assign the value you want returned to `result`, for
                example `result = await page.locator("h1").inner_text()`.
                Prefer `page.evaluate(...)` for bulk DOM analysis.
            group: Page group to operate in. Use "exploration" while locating
                fields and understanding the page. Use "validation" when
                running a generated scraper or checking its output.
            target: Page selection mode. "current" reuses the current page in
                the group, creating one if missing. "fresh" creates a new page
                in the group. "page_id" selects an existing managed page by
                `page_id`.
            page_id: Required only when target is "page_id". Use a page_id
                returned in this tool's `pages` list.
            url: Optional URL to open on the selected page. With target="fresh"
                this URL is opened in the new page. With target="current" it
                navigates the current page.
            label: Optional human-readable label for the selected or new page,
                such as "list_page", "product_detail", or "validation_page".
                Labels help planning but page_id is the stable handle.
            reset_validation_group: Set to true only with group="validation"
                when starting a fresh validation attempt. This closes old
                validation pages before running the script.
            timeout_ms: Maximum script runtime in milliseconds.
            max_payload_chars: Maximum JSON response size before the result is
                replaced by a truncated preview.

        Returns:
            A JSON string with `ok`, `result`, `error`, and `pages`. `pages`
            lists managed pages with page_id, group, label, url, title,
            opener_page_id, and is_current.
        """

        response = await execute_playwright_script(
            browser_session=browser_session,
            script=script,
            group=group,
            target=target,
            page_id=page_id,
            url=url,
            label=label,
            reset_validation_group=reset_validation_group,
            timeout_ms=timeout_ms,
            max_payload_chars=max_payload_chars,
        )
        return json.dumps(response, ensure_ascii=False, default=str)

    return run_playwright_script


def make_save_playwright_scraper_tool(
    scraper_dir: Path = DEFAULT_SCRAPER_DIR,
) -> BaseTool:
    @tool("save_playwright_scraper")
    def save_playwright_scraper(
        name: str,
        script: str,
        fields: str,
        url: str,
        preconditions: str,
        validation_sample: str,
        limitations: str = "",
    ) -> str:
        """Save a validated Playwright scraper and its extraction notes.

        Use this only after the scraper has run successfully and the returned
        data matches the user's requested information.

        Args:
            name: Short scraper name. It is normalized into a safe file name.
            script: Final Playwright scraper source code to save.
            fields: Field definitions and meanings confirmed with the user.
            url: Source URL, URL pattern, or page set this scraper targets.
            preconditions: Required setup or page actions, such as closing a
                cookie banner, selecting a region, logging in, or opening a tab.
            validation_sample: Latest successful validation output or summary.
            limitations: Known limits, assumptions, login requirements,
                locale dependencies, or page structure risks.

        Returns:
            A JSON string with `ok`, normalized `name`, `script_path`, and
            `notes_path`, or an `error` object when saving fails.
        """

        try:
            saved = write_playwright_scraper(
                name=name,
                script=script,
                fields=fields,
                url=url,
                preconditions=preconditions,
                validation_sample=validation_sample,
                limitations=limitations,
                output_dir=scraper_dir,
            )
            response = {
                "ok": True,
                "name": saved.name,
                "script_path": str(saved.script_path),
                "notes_path": str(saved.notes_path),
            }
        except Exception as exc:
            response = {
                "ok": False,
                "error": {
                    "type": type(exc).__name__,
                    "message": str(exc),
                },
            }

        return json.dumps(response, ensure_ascii=False, default=str)

    return save_playwright_scraper
