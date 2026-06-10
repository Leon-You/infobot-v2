import asyncio

from langchain_core.messages import AIMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver

from app.agent.graph import build_agent_graph
from app.agent.runtime import AgentRuntime
from app.scrapers.drafts import ScraperDraftStore
from app.skills.registry import SkillRegistry
from app.tools.builtin import make_save_playwright_scraper_tool


async def _handle_messages(runtime: AgentRuntime) -> None:
    assert await runtime.ahandle_user_message("first") == "response-1"
    assert await runtime.ahandle_user_message("second") == "response-2"


def test_runtime_reuses_checkpoint_conversation_state():
    seen_messages = []

    class RecordingModel:
        async def ainvoke(self, messages):
            seen_messages.append(messages)
            return AIMessage(content=f"response-{len(seen_messages)}")

    graph = build_agent_graph(RecordingModel(), SkillRegistry([]), checkpointer=InMemorySaver())
    runtime = AgentRuntime(graph)

    asyncio.run(_handle_messages(runtime))

    second_call_contents = [message.content for message in seen_messages[1]]

    assert "first" in second_call_contents
    assert "response-1" in second_call_contents
    assert "second" in second_call_contents


def test_runtime_closes_browser_session():
    class FakeBrowserSession:
        def __init__(self) -> None:
            self.closed = False

        async def aclose(self) -> None:
            self.closed = True

    async def run_test():
        class AnswerModel:
            async def ainvoke(self, messages):
                return AIMessage(content="ok")

        browser_session = FakeBrowserSession()
        graph = build_agent_graph(AnswerModel(), SkillRegistry([]))
        runtime = AgentRuntime(graph, browser_session=browser_session)

        await runtime.aclose()

        assert browser_session.closed is True

    asyncio.run(run_test())


def test_runtime_emits_reflection_progress():
    @tool("run_playwright_script")
    def run_playwright_script() -> str:
        """Run a script."""

        return '{"ok": false, "error": {"type": "TimeoutError", "message": "slow"}}'

    class ReflectingModel:
        def __init__(self) -> None:
            self.calls = 0

        def bind_tools(self, tools):
            return self

        async def ainvoke(self, messages):
            if "调试一次失败的 run_playwright_script" in messages[0].content:
                return AIMessage(content="反思：等待条件不稳定，下一步改用 DOM 标记。")

            self.calls += 1
            if self.calls == 1:
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "run_playwright_script",
                            "args": {},
                            "id": "call-1",
                            "type": "tool_call",
                        }
                    ],
                )

            return AIMessage(content="done")

    progress_messages = []
    graph = build_agent_graph(ReflectingModel(), SkillRegistry([]), [run_playwright_script])
    runtime = AgentRuntime(graph, progress_callback=progress_messages.append)

    response = asyncio.run(runtime.ahandle_user_message("抓取页面"))

    assert response == "done"
    assert progress_messages == ["反思：等待条件不稳定，下一步改用 DOM 标记。"]


def test_runtime_returns_save_approval_prompt_and_executes_on_confirmation(tmp_path):
    draft_store = ScraperDraftStore(tmp_path)
    draft_store.save_validation(
        script="result = {'price': '$10'}",
        response={"ok": True, "result": {"price": "$10"}, "error": None, "pages": []},
    )
    save_tool = make_save_playwright_scraper_tool(tmp_path / "scrapers", draft_store)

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
                                "name": "Price Scraper",
                                "fields": "price",
                                "url": "https://example.com",
                                "preconditions": "None",
                            },
                            "id": "call-1",
                            "type": "tool_call",
                        }
                    ],
                )

            return AIMessage(content="waiting")

    tools = [save_tool]
    graph = build_agent_graph(SavingModel(), SkillRegistry([]), tools, InMemorySaver())
    runtime = AgentRuntime(graph)

    prompt = asyncio.run(runtime.ahandle_user_message("保存脚本"))
    saved = asyncio.run(runtime.ahandle_user_message("y"))

    assert "是否保存这个抓取脚本" in prompt
    assert '"price": "$10"' in prompt
    assert saved == "waiting"
    assert (tmp_path / "scrapers" / "price_scraper.py").exists()


def test_runtime_cancels_pending_save_on_rejection(tmp_path):
    draft_store = ScraperDraftStore(tmp_path)
    draft_store.save_validation(
        script="result = {'price': '$10'}",
        response={"ok": True, "result": {"price": "$10"}, "error": None, "pages": []},
    )
    save_tool = make_save_playwright_scraper_tool(tmp_path / "scrapers", draft_store)

    seen_messages = []

    class SavingModel:
        def __init__(self) -> None:
            self.calls = 0

        def bind_tools(self, tools):
            return self

        async def ainvoke(self, messages):
            seen_messages.append(messages)
            self.calls += 1
            if self.calls == 1:
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "save_playwright_scraper",
                            "args": {
                                "name": "Price Scraper",
                                "fields": "price",
                                "url": "https://example.com",
                                "preconditions": "None",
                            },
                            "id": "call-1",
                            "type": "tool_call",
                        }
                    ],
                )
            return AIMessage(content="已根据用户拒绝保存继续处理。")

    graph = build_agent_graph(
        SavingModel(),
        SkillRegistry([]),
        [save_tool],
        InMemorySaver(),
    )
    runtime = AgentRuntime(graph)

    prompt = asyncio.run(runtime.ahandle_user_message("保存脚本"))
    response = asyncio.run(runtime.ahandle_user_message("n"))

    assert "是否保存这个抓取脚本" in prompt
    assert response == "已根据用户拒绝保存继续处理。"
    assert not (tmp_path / "scrapers" / "price_scraper.py").exists()
