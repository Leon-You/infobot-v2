from __future__ import annotations

import asyncio

from langchain_core.messages import AIMessage, HumanMessage

from app.agent.graph import build_agent_graph
from app.config import Settings
from app.llm.factory import create_chat_model
from app.memory.store import InMemoryConversationStore
from app.mcp.loader import load_mcp_servers
from app.skills.loader import load_builtin_skills
from app.skills.registry import SkillRegistry
from app.tools.registry import load_builtin_tools


class AgentRuntime:
    def __init__(self, graph, memory: InMemoryConversationStore | None = None) -> None:
        self._graph = graph
        self._memory = memory or InMemoryConversationStore()

    @classmethod
    def from_settings(cls, settings: Settings) -> "AgentRuntime":
        skills = load_builtin_skills(settings.skills_dir)
        skill_registry = SkillRegistry(skills)
        mcp_tools = load_mcp_servers(settings.load_mcp_config())
        tools = [*load_builtin_tools(skill_registry), *mcp_tools]

        llm = create_chat_model(settings)
        graph = build_agent_graph(llm, skill_registry, tools)
        return cls(graph)

    def handle_user_message(self, content: str) -> str:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.ahandle_user_message(content))

        raise RuntimeError("handle_user_message cannot be called from a running event loop; use ahandle_user_message instead")

    async def ahandle_user_message(self, content: str) -> str:
        user_message = HumanMessage(content=content)
        prior_messages = self._memory.list()
        result = await self._graph.ainvoke({"messages": [*prior_messages, user_message], "skills": []})
        new_messages = result["messages"][len(prior_messages) :]
        self._memory.append(new_messages)

        for message in reversed(result["messages"]):
            if isinstance(message, AIMessage):
                return str(message.content)

        return ""
