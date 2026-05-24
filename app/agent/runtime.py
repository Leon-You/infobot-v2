from __future__ import annotations

import logging

from langchain_core.messages import AIMessage, HumanMessage

from app.agent.graph import build_agent_graph
from app.browser.session import BrowserSession
from app.config import Settings
from app.llm.factory import create_chat_model
from app.memory.store import InMemoryConversationStore
from app.mcp.loader import MCPToolSession, create_mcp_tool_session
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
    ) -> None:
        self._graph = graph
        self._memory = memory or InMemoryConversationStore()
        self._mcp_session = mcp_session
        self._browser_session = browser_session

    @classmethod
    async def afrom_settings(cls, settings: Settings) -> "AgentRuntime":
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
        builtin_tools = load_builtin_tools(skill_registry, browser_session)
        builtin_tool_names = [tool.name for tool in builtin_tools]
        logger.info(
            "Loaded builtin tools: %s",
            ", ".join(builtin_tool_names) if builtin_tool_names else "none",
        )
        tools = [*builtin_tools, *mcp_tools]

        try:
            llm = create_chat_model(settings)
            graph = build_agent_graph(llm, skill_registry, tools)
        except Exception:
            await browser_session.aclose()
            await mcp_session.aclose()
            raise

        return cls(graph, mcp_session=mcp_session, browser_session=browser_session)

    async def aclose(self) -> None:
        if self._browser_session is not None:
            await self._browser_session.aclose()
        if self._mcp_session is not None:
            await self._mcp_session.aclose()

    async def ahandle_user_message(self, content: str) -> str:
        user_message = HumanMessage(content=content)
        prior_messages = self._memory.list()
        result = await self._graph.ainvoke(
            {"messages": [*prior_messages, user_message], "skills": []}
        )
        new_messages = result["messages"][len(prior_messages) :]
        self._memory.append(new_messages)

        for message in reversed(result["messages"]):
            if isinstance(message, AIMessage):
                return str(message.content)

        return ""
