from __future__ import annotations

from langchain_core.tools import BaseTool
from langchain_core.runnables import Runnable
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import tools_condition

from app.agent.nodes import (
    make_llm_node,
    make_load_context_node,
    make_reflection_node,
    make_tool_node,
    should_reflect_after_tools,
)
from app.agent.state import AgentState
from app.skills.registry import SkillRegistry


def build_agent_graph(
    llm: Runnable,
    skill_registry: SkillRegistry,
    tools: list[BaseTool] | None = None,
    checkpointer: BaseCheckpointSaver | None = None,
):
    tools = tools or []
    llm_with_tools = llm.bind_tools(tools) if tools and hasattr(llm, "bind_tools") else llm

    graph = StateGraph(AgentState)

    graph.add_node("load_context", make_load_context_node(skill_registry))
    graph.add_node("llm", make_llm_node(llm_with_tools))

    if tools:
        graph.add_node("tools", make_tool_node(tools))
        graph.add_node("reflect", make_reflection_node(llm))

    graph.add_edge(START, "load_context")
    graph.add_edge("load_context", "llm")

    if tools:
        graph.add_conditional_edges("llm", tools_condition)
        graph.add_conditional_edges(
            "tools",
            should_reflect_after_tools,
            {"reflect": "reflect", "llm": "llm"},
        )
        graph.add_edge("reflect", "llm")
    else:
        graph.add_edge("llm", END)

    return graph.compile(checkpointer=checkpointer)
