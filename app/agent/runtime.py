from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage

from app.agent.graph import build_agent_graph
from app.config import Settings
from app.llm.factory import create_chat_model
from app.memory.store import InMemoryConversationStore
from app.mcp.loader import MCPToolSession, create_mcp_tool_session
from app.skills.loader import load_builtin_skills
from app.skills.registry import SkillRegistry
from app.tools.registry import load_builtin_tools


class AgentRuntime:
    def __init__(
        self,
        graph,
        memory: InMemoryConversationStore | None = None,
        mcp_session: MCPToolSession | None = None,
    ) -> None:
        self._graph = graph
        self._memory = memory or InMemoryConversationStore()
        self._mcp_session = mcp_session

    @classmethod
    async def afrom_settings(cls, settings: Settings) -> "AgentRuntime":
        skills = load_builtin_skills(settings.skills_dir)
        skill_registry = SkillRegistry(skills)
        mcp_session = create_mcp_tool_session(settings.load_mcp_config())
        mcp_tools = await mcp_session.open()
        tools = [*load_builtin_tools(skill_registry), *mcp_tools]

        try:
            llm = create_chat_model(settings)
            graph = build_agent_graph(llm, skill_registry, tools)
        except Exception:
            await mcp_session.aclose()
            raise

        return cls(graph, mcp_session=mcp_session)

    async def aclose(self) -> None:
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
