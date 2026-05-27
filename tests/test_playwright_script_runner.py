import asyncio
import json

from app.browser.script_runner import run_playwright_script
from app.browser.session import BrowserPageInfo
from app.scrapers.drafts import ScraperDraftStore
from app.skills.registry import SkillRegistry
from app.tools.registry import load_builtin_tools


class FakeScriptPage:
    def __init__(self) -> None:
        self.url = "about:blank"

    async def title(self) -> str:
        return "Fake Title"

    async def goto(self, url: str) -> None:
        self.url = url

    async def slow(self) -> None:
        await asyncio.sleep(1)


class FakeScriptSession:
    def __init__(self) -> None:
        self.page = FakeScriptPage()
        self.calls = []
        self.cleared_groups = []

    async def select_page(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs.get("url"):
            await self.page.goto(kwargs["url"])
        return self.page

    async def clear_group(self, group):
        self.cleared_groups.append(group)

    async def page_infos(self):
        return [
            BrowserPageInfo(
                page_id="page_1",
                group="exploration",
                label="list",
                url=self.page.url,
                title=await self.page.title(),
                opener_page_id=None,
                is_current=True,
            )
        ]


async def _test_run_playwright_script_returns_result_and_pages():
    session = FakeScriptSession()

    response = await run_playwright_script(
        browser_session=session,
        group="exploration",
        target="fresh",
        url="https://example.com",
        label="list",
        script=(
            "title = await page.title()\n"
            "result = {'title': title, 'url': page.url}\n"
        ),
    )

    assert response["ok"] is True
    assert response["result"] == {
        "title": "Fake Title",
        "url": "https://example.com",
    }
    assert response["pages"][0]["page_id"] == "page_1"
    assert session.calls == [
        {
            "group": "exploration",
            "target": "fresh",
            "page_id": None,
            "url": "https://example.com",
            "label": "list",
        }
    ]


def test_run_playwright_script_returns_result_and_pages():
    asyncio.run(_test_run_playwright_script_returns_result_and_pages())


async def _test_run_playwright_script_rejects_dangerous_builtins():
    response = await run_playwright_script(
        browser_session=FakeScriptSession(),
        script="result = open('/tmp/example').read()",
    )

    assert response["ok"] is False
    assert response["error"]["type"] == "UnsafePlaywrightScriptError"
    assert "open" in response["error"]["message"]


def test_run_playwright_script_rejects_dangerous_builtins():
    asyncio.run(_test_run_playwright_script_rejects_dangerous_builtins())


async def _test_run_playwright_script_rejects_imports():
    response = await run_playwright_script(
        browser_session=FakeScriptSession(),
        script="import os\nresult = os.getcwd()",
    )

    assert response["ok"] is False
    assert response["error"]["type"] == "UnsafePlaywrightScriptError"
    assert "Import" in response["error"]["message"]


def test_run_playwright_script_rejects_imports():
    asyncio.run(_test_run_playwright_script_rejects_imports())


async def _test_run_playwright_script_times_out():
    response = await run_playwright_script(
        browser_session=FakeScriptSession(),
        script="await page.slow()",
        timeout_ms=1,
    )

    assert response["ok"] is False
    assert response["error"]["type"] == "TimeoutError"


def test_run_playwright_script_times_out():
    asyncio.run(_test_run_playwright_script_times_out())


async def _test_run_playwright_script_can_reset_validation_group():
    session = FakeScriptSession()

    response = await run_playwright_script(
        browser_session=session,
        group="validation",
        target="fresh",
        reset_validation_group=True,
        script="result = {'ok': True}",
    )

    assert response["ok"] is True
    assert session.cleared_groups == ["validation"]
    assert session.calls[0]["group"] == "validation"


def test_run_playwright_script_can_reset_validation_group():
    asyncio.run(_test_run_playwright_script_can_reset_validation_group())


async def _test_run_playwright_script_rejects_validation_reset_in_other_groups():
    session = FakeScriptSession()

    response = await run_playwright_script(
        browser_session=session,
        group="exploration",
        reset_validation_group=True,
        script="result = {'ok': True}",
    )

    assert response["ok"] is False
    assert response["error"]["type"] == "ValueError"
    assert session.cleared_groups == []
    assert session.calls == []


def test_run_playwright_script_rejects_validation_reset_in_other_groups():
    asyncio.run(_test_run_playwright_script_rejects_validation_reset_in_other_groups())


async def _test_run_playwright_script_tool_returns_json():
    session = FakeScriptSession()
    tools = load_builtin_tools(SkillRegistry([]), browser_session=session)
    script_tool = next(tool for tool in tools if tool.name == "run_playwright_script")

    raw_response = await script_tool.ainvoke(
        {
            "script": "result = {'title': await page.title()}",
            "target": "fresh",
            "url": "https://example.com/tool",
            "label": "tool_page",
        }
    )
    response = json.loads(raw_response)

    assert response["ok"] is True
    assert response["result"] == {"title": "Fake Title"}


def test_run_playwright_script_tool_returns_json():
    asyncio.run(_test_run_playwright_script_tool_returns_json())


async def _test_run_playwright_script_tool_saves_validation_draft(tmp_path):
    session = FakeScriptSession()
    draft_store = ScraperDraftStore(tmp_path)
    tools = load_builtin_tools(
        SkillRegistry([]),
        browser_session=session,
        draft_store=draft_store,
    )
    script_tool = next(tool for tool in tools if tool.name == "run_playwright_script")

    raw_response = await script_tool.ainvoke(
        {
            "script": "result = {'title': await page.title()}",
            "group": "validation",
            "target": "fresh",
            "url": "https://example.com/validation",
            "label": "validation_page",
        }
    )
    response = json.loads(raw_response)

    assert response["ok"] is True
    draft = draft_store.load_validated()
    assert draft.script == "result = {'title': await page.title()}\n"
    assert draft.result == {"title": "Fake Title"}
    assert draft.meta["url"] == "https://example.com/validation"


def test_run_playwright_script_tool_saves_validation_draft(tmp_path):
    asyncio.run(_test_run_playwright_script_tool_saves_validation_draft(tmp_path))


async def _test_run_playwright_script_tool_does_not_save_exploration_draft(tmp_path):
    session = FakeScriptSession()
    draft_store = ScraperDraftStore(tmp_path)
    tools = load_builtin_tools(
        SkillRegistry([]),
        browser_session=session,
        draft_store=draft_store,
    )
    script_tool = next(tool for tool in tools if tool.name == "run_playwright_script")

    await script_tool.ainvoke(
        {
            "script": "result = {'title': await page.title()}",
            "group": "exploration",
            "target": "fresh",
            "url": "https://example.com/exploration",
        }
    )

    assert not draft_store.script_path.exists()
    assert not draft_store.result_path.exists()
    assert not draft_store.meta_path.exists()


def test_run_playwright_script_tool_does_not_save_exploration_draft(tmp_path):
    asyncio.run(_test_run_playwright_script_tool_does_not_save_exploration_draft(tmp_path))


def test_run_playwright_script_tool_documents_arguments():
    tools = load_builtin_tools(SkillRegistry([]), browser_session=FakeScriptSession())
    script_tool = next(tool for tool in tools if tool.name == "run_playwright_script")
    description = script_tool.description

    assert "script:" in description
    assert "group:" in description
    assert "target:" in description
    assert "page_id:" in description
    assert "reset_validation_group:" in description
    assert "target=\"fresh\"" in description
    assert "`pages`" in description
