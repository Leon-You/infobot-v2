from __future__ import annotations

import logging
from collections.abc import Callable
from uuid import uuid4

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.agent.graph import build_agent_graph
from app.browser.session import BrowserSession
from app.config import Settings
from app.llm.factory import create_chat_model
from app.memory.store import InMemoryConversationStore
from app.mcp.loader import MCPToolSession, create_mcp_tool_session
from app.scrapers.drafts import ScraperDraftStore
from app.skills.loader import load_builtin_skills
from app.skills.registry import SkillRegistry
from app.tools.registry import load_builtin_tools

logger = logging.getLogger(__name__)


class AgentRuntime:
    def __init__(
        self,
        graph,
        memory: InMemoryConversationStore | None = None,
        mcp_session: MCPToolSession | None = None,
        browser_session: BrowserSession | None = None,
        progress_callback: Callable[[str], None] | None = None,
    ) -> None:
        self._graph = graph
        self._memory = memory or InMemoryConversationStore()
        self._mcp_session = mcp_session
        self._browser_session = browser_session
        self._progress_callback = progress_callback
        self._thread_id = uuid4().hex
        self._pending_interrupt = False

    @classmethod
    async def afrom_settings(
        cls,
        settings: Settings,
        progress_callback: Callable[[str], None] | None = None,
    ) -> "AgentRuntime":
        skills = load_builtin_skills(settings.skills_dir)
        skill_names = [skill.name for skill in skills]
        logger.info("Loaded skills: %s", ", ".join(skill_names) if skill_names else "none")

        skill_registry = SkillRegistry(skills)
        mcp_session = create_mcp_tool_session(settings.load_mcp_config())
        mcp_server_names = mcp_session.server_names
        logger.info(
            "Loaded MCP servers: %s",
            ", ".join(mcp_server_names) if mcp_server_names else "none",
        )
        mcp_tools = await mcp_session.open()
        mcp_tool_names = [tool.name for tool in mcp_tools]
        logger.info(
            "Loaded MCP tools: %s",
            ", ".join(mcp_tool_names) if mcp_tool_names else "none",
        )

        browser_session = BrowserSession()
        draft_store = ScraperDraftStore()
        builtin_tools = load_builtin_tools(skill_registry, browser_session, draft_store=draft_store)
        builtin_tool_names = [tool.name for tool in builtin_tools]
        logger.info(
            "Loaded builtin tools: %s",
            ", ".join(builtin_tool_names) if builtin_tool_names else "none",
        )
        tools = [*builtin_tools, *mcp_tools]

        try:
            llm = create_chat_model(settings)
            graph = build_agent_graph(llm, skill_registry, tools, InMemorySaver())
        except Exception:
            await browser_session.aclose()
            await mcp_session.aclose()
            raise

        return cls(
            graph,
            mcp_session=mcp_session,
            browser_session=browser_session,
            progress_callback=progress_callback,
        )

    async def aclose(self) -> None:
        if self._browser_session is not None:
            await self._browser_session.aclose()
        if self._mcp_session is not None:
            await self._mcp_session.aclose()

    async def ahandle_user_message(self, content: str) -> str:
        if self._pending_interrupt:
            self._pending_interrupt = False
            result = await self._invoke_graph_with_resume(content)
            interrupt_message = self._interrupt_message(result)
            if interrupt_message is not None:
                self._pending_interrupt = True
                return interrupt_message
            self._append_new_messages(result)
            return self._latest_ai_content(result)

        user_message = HumanMessage(content=content)
        prior_messages = self._memory.list()
        input_state = {"messages": [*prior_messages, user_message], "skills": []}
        config = self._graph_config()
        if self._progress_callback is None or not hasattr(self._graph, "astream"):
            result = await self._graph.ainvoke(input_state, config=config)
        else:
            result = await self._astream_with_progress(input_state, config)

        interrupt_message = self._interrupt_message(result)
        if interrupt_message is not None:
            self._pending_interrupt = True
            return interrupt_message

        self._append_new_messages(result, prior_messages_count=len(prior_messages))
        return self._latest_ai_content(result)

    async def _astream_with_progress(self, input_state: dict | Command, config: dict) -> dict:
        if isinstance(input_state, dict):
            messages: list[BaseMessage] = list(input_state["messages"])
            skills = input_state["skills"]
        else:
            messages = self._memory.list()
            skills = []

        async for update in self._graph.astream(input_state, config=config, stream_mode="updates"):
            if not isinstance(update, dict):
                continue
            interrupt_message = self._interrupt_message(update)
            if interrupt_message is not None:
                return {"messages": messages, "skills": skills, "__interrupt__": update["__interrupt__"]}
            for node_name, node_state in update.items():
                if not isinstance(node_state, dict):
                    continue

                node_messages = node_state.get("messages") or []
                if node_messages:
                    messages.extend(node_messages)

                if "skills" in node_state:
                    skills = node_state["skills"]

                if node_name == "reflect":
                    for message in node_messages:
                        if isinstance(message, AIMessage) and str(message.content).strip():
                            self._progress_callback(str(message.content))

        return {"messages": messages, "skills": skills}

    async def _invoke_graph_with_resume(self, content: str) -> dict:
        resume_payload = _resume_payload_from_user_input(content)
        command = Command(resume=resume_payload)
        config = self._graph_config()
        if self._progress_callback is None or not hasattr(self._graph, "astream"):
            return await self._graph.ainvoke(command, config=config)
        return await self._astream_with_progress(command, config)

    def _graph_config(self) -> dict:
        return {"configurable": {"thread_id": self._thread_id}}

    def _append_new_messages(
        self,
        result: dict,
        prior_messages_count: int | None = None,
    ) -> None:
        messages = result.get("messages") or []
        if prior_messages_count is None:
            prior_messages_count = len(self._memory.list())
        self._memory.append(messages[prior_messages_count:])

    def _latest_ai_content(self, result: dict) -> str:
        for message in reversed(result.get("messages") or []):
            if isinstance(message, AIMessage):
                return str(message.content)
        return ""

    def _interrupt_message(self, result: dict) -> str | None:
        interrupts = result.get("__interrupt__") if isinstance(result, dict) else None
        if not interrupts:
            return None
        value = getattr(interrupts[0], "value", None)
        if isinstance(value, dict):
            return str(value.get("message") or value)
        return str(value)


def _resume_payload_from_user_input(content: str) -> dict:
    normalized = content.strip().lower()
    if normalized in {"y", "yes", "确认", "确认保存", "保存", "保存吧", "可以保存", "同意"}:
        return {"type": "approve"}
    if normalized in {"n", "no", "取消", "不保存", "不要保存", "拒绝"}:
        return {"type": "reject"}
    return {"type": "edit", "feedback": content}
