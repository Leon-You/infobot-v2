import json
import asyncio

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.agent.graph import build_agent_graph
from app.scrapers.drafts import ScraperDraftStore
from app.scrapers.store import save_playwright_scraper
from app.skills.registry import SkillRegistry
from app.tools.registry import load_builtin_tools


def test_save_playwright_scraper_writes_script_and_notes(tmp_path):
    saved = save_playwright_scraper(
        name="Example Product Price!",
        script="async def scrape(url):\n    return {'price': '$10'}",
        fields="price: current product price",
        url="https://example.com/products/1",
        preconditions="Close cookie banner if present.",
        validation_sample='{"price": "$10"}',
        limitations="Requires public product page.",
        output_dir=tmp_path,
    )

    assert saved.name == "example_product_price"
    assert saved.script_path.read_text(encoding="utf-8").endswith("\n")
    notes = saved.notes_path.read_text(encoding="utf-8")
    assert "# Example Product Price!" in notes
    assert "price: current product price" in notes
    assert "https://example.com/products/1" in notes
    assert '{"price": "$10"}' in notes


def test_save_playwright_scraper_tool_returns_saved_paths(tmp_path):
    draft_store = ScraperDraftStore(tmp_path / "runs")
    draft_store.save_validation(
        script="def scrape():\n    return {}",
        response={"ok": True, "result": {}, "error": None, "pages": []},
    )
    tools = load_builtin_tools(
        SkillRegistry([]),
        scraper_dir=tmp_path / "scrapers",
        draft_store=draft_store,
    )

    class SavingModel:
        def __init__(self) -> None:
            self.calls = 0

        def bind_tools(self, tools):
            return self

        async def ainvoke(self, messages):
            self.calls += 1
            if self.calls == 1:
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "save_playwright_scraper",
                            "args": {
                                "name": "Demo Scraper",
                                "fields": "No fields.",
                                "url": "https://example.com",
                                "preconditions": "None.",
                            },
                            "id": "call-1",
                            "type": "tool_call",
                        }
                    ],
                )
            return AIMessage(content=str(messages[-1].content))

    graph = build_agent_graph(SavingModel(), SkillRegistry([]), tools, InMemorySaver())
    config = {"configurable": {"thread_id": "save-tool"}}

    interrupted = asyncio.run(graph.ainvoke({"messages": [], "skills": []}, config=config))
    assert "是否保存这个抓取脚本" in interrupted["__interrupt__"][0].value["message"]
    result = asyncio.run(
        graph.ainvoke(Command(resume={"type": "approve"}), config=config)
    )
    response = json.loads(result["messages"][-1].content)

    assert response["ok"] is True
    assert response["name"] == "demo_scraper"
    assert response["script_path"].endswith("demo_scraper.py")
    assert response["notes_path"].endswith("demo_scraper.md")


def test_save_playwright_scraper_tool_rejects_missing_validated_draft(tmp_path):
    tools = load_builtin_tools(
        SkillRegistry([]),
        scraper_dir=tmp_path / "scrapers",
        draft_store=ScraperDraftStore(tmp_path / "runs"),
    )
    save_tool = next(tool for tool in tools if tool.name == "save_playwright_scraper")

    raw_response = save_tool.invoke(
        {
            "name": "Demo Scraper",
            "fields": "No fields.",
            "url": "https://example.com",
            "preconditions": "None.",
        }
    )
    response = json.loads(raw_response)

    assert response["ok"] is False
    assert response["error"]["type"] == "NoValidatedScraperDraftError"
