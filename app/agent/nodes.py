from __future__ import annotations

import asyncio
import logging

from langchain_core.messages import AIMessage, SystemMessage
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from langgraph.prebuilt import ToolNode

from app.agent.prompts import build_system_prompt
from app.agent.state import AgentState
from app.skills.registry import SkillRegistry

logger = logging.getLogger(__name__)


def make_load_context_node(skill_registry: SkillRegistry):
    def load_context(state: AgentState) -> AgentState:
        return {
            **state,
            "skills": skill_registry.all(),
        }

    return load_context


def make_llm_node(llm: Runnable):
    async def acall_llm(state: AgentState) -> AgentState:
        system_message = SystemMessage(content=build_system_prompt(state["skills"]))
        messages = [system_message, *state["messages"]]
        if hasattr(llm, "ainvoke"):
            response = await llm.ainvoke(messages)
        else:
            response = await asyncio.to_thread(llm.invoke, messages)
        if isinstance(response, AIMessage):
            tool_names = [
                str(tool_call.get("name"))
                for tool_call in response.tool_calls
                if tool_call.get("name")
            ]
            if tool_names:
                logger.info("Tool calls requested: %s", ", ".join(tool_names))
        return {"messages": [response], "skills": state["skills"]}

    return acall_llm


def make_tool_node(tools: list[BaseTool]):
    tool_node = ToolNode(tools)

    async def acall_tools(state: AgentState) -> AgentState:
        last_message = state["messages"][-1] if state["messages"] else None
        if isinstance(last_message, AIMessage):
            tool_names = [
                str(tool_call.get("name"))
                for tool_call in last_message.tool_calls
                if tool_call.get("name")
            ]
            for tool_name in tool_names:
                logger.info("Calling tool: %s", tool_name)

        result = await tool_node.ainvoke(state)
        messages = result.get("messages", []) if isinstance(result, dict) else []
        logger.info("Tool calls completed: %s", len(messages))
        return result

    return acall_tools
