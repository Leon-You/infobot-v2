import asyncio

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.agent.graph import build_agent_graph
from app.scrapers.drafts import ScraperDraftStore
from app.skills.loader import load_builtin_skills
from app.skills.registry import SkillRegistry
from app.tools.builtin import make_load_skill_body_tool, make_save_playwright_scraper_tool


def test_graph_returns_ai_message():
    async def answer(messages):
        return AIMessage(content="ok")

    llm = RunnableLambda(answer)
    graph = build_agent_graph(llm, SkillRegistry([]))

    result = asyncio.run(graph.ainvoke({"messages": [], "skills": []}))

    assert result["messages"][-1].content == "ok"


def test_graph_executes_tool_calls():
    @tool
    def echo_tool(value: str) -> str:
        """Echo a value."""

        return value

    class ToolCallingModel:
        def __init__(self) -> None:
            self.calls = 0
            self.bound_tools = []

        def bind_tools(self, tools):
            self.bound_tools = tools
            return self

        async def ainvoke(self, messages):
            self.calls += 1
            if self.calls == 1:
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "echo_tool",
                            "args": {"value": "from-tool"},
                            "id": "call-1",
                            "type": "tool_call",
                        }
                    ],
                )

            return AIMessage(content=f"done after {messages[-1].content}")

    llm = ToolCallingModel()
    graph = build_agent_graph(llm, SkillRegistry([]), [echo_tool])

    result = asyncio.run(graph.ainvoke({"messages": [], "skills": []}))

    assert llm.bound_tools == [echo_tool]
    assert result["messages"][-1].content == "done after from-tool"


def test_graph_allows_model_to_load_skill_body(tmp_path):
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
    skill_registry = SkillRegistry(load_builtin_skills(tmp_path))
    load_skill_body = make_load_skill_body_tool(skill_registry)

    class SkillLoadingModel:
        def __init__(self) -> None:
            self.calls = 0
            self.bound_tools = []
            self.first_messages = []
            self.second_messages = []

        def bind_tools(self, tools):
            self.bound_tools = tools
            return self

        async def ainvoke(self, messages):
            self.calls += 1
            if self.calls == 1:
                self.first_messages = messages
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "load_skill_body",
                            "args": {"skill_name": "demo"},
                            "id": "call-1",
                            "type": "tool_call",
                        }
                    ],
                )

            self.second_messages = messages
            return AIMessage(content=f"loaded {messages[-1].content}")

    llm = SkillLoadingModel()
    graph = build_agent_graph(llm, skill_registry, [load_skill_body])

    result = asyncio.run(graph.ainvoke({"messages": [], "skills": []}))

    first_system_prompt = llm.first_messages[0].content
    assert "- demo: Useful demo skill." in first_system_prompt
    assert "Follow these steps." not in first_system_prompt
    assert "load_skill_body" in first_system_prompt
    assert llm.bound_tools == [load_skill_body]
    assert "Follow these steps." in llm.second_messages[-1].content
    assert result["messages"][-1].content.startswith("loaded Skill: demo")


def test_graph_reflects_after_failed_playwright_script():
    @tool("run_playwright_script")
    def run_playwright_script() -> str:
        """Run a script."""

        return '{"ok": false, "error": {"type": "TimeoutError", "message": ""}}'

    class ReflectingModel:
        def __init__(self) -> None:
            self.calls = []
            self.bound_tools = []

        def bind_tools(self, tools):
            self.bound_tools = tools
            return self

        async def ainvoke(self, messages):
            self.calls.append(messages)
            system_content = messages[0].content
            if "调试一次失败的 run_playwright_script" in system_content:
                return AIMessage(content="反思：页面等待超时。下一步改用更稳定的等待条件。")

            if len(self.calls) == 1:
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

            return AIMessage(content="done after reflection")

    llm = ReflectingModel()
    graph = build_agent_graph(llm, SkillRegistry([]), [run_playwright_script])

    result = asyncio.run(graph.ainvoke({"messages": [], "skills": []}))
    contents = [message.content for message in result["messages"]]

    assert "反思：页面等待超时。下一步改用更稳定的等待条件。" in contents
    assert result["messages"][-1].content == "done after reflection"


def test_graph_interrupts_save_tool_for_user_approval(tmp_path):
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

            return AIMessage(content="waiting for approval")

    graph = build_agent_graph(
        SavingModel(),
        SkillRegistry([]),
        [save_tool],
        InMemorySaver(),
    )
    config = {"configurable": {"thread_id": "save-approval"}}

    interrupted = asyncio.run(graph.ainvoke({"messages": [], "skills": []}, config=config))

    interrupt_value = interrupted["__interrupt__"][0].value
    assert "最新抓取结果例子" in interrupt_value["message"]
    assert '"price": "$10"' in interrupt_value["message"]

    resumed = asyncio.run(
        graph.ainvoke(Command(resume={"type": "approve"}), config=config)
    )

    assert resumed["messages"][-1].content == "waiting for approval"
    assert (tmp_path / "scrapers" / "price_scraper.py").exists()
