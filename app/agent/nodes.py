from __future__ import annotations

import asyncio

from langchain_core.messages import SystemMessage
from langchain_core.runnables import Runnable, RunnableLambda

from app.agent.prompts import build_system_prompt
from app.agent.state import AgentState
from app.skills.registry import SkillRegistry


def make_load_context_node(skill_registry: SkillRegistry):
    def load_context(state: AgentState) -> AgentState:
        return {
            **state,
            "skills": skill_registry.all(),
        }

    return load_context


def make_llm_node(llm: Runnable):
    def call_llm(state: AgentState) -> AgentState:
        system_message = SystemMessage(content=build_system_prompt(state["skills"]))
        response = llm.invoke([system_message, *state["messages"]])
        return {"messages": [response], "skills": state["skills"]}

    async def acall_llm(state: AgentState) -> AgentState:
        system_message = SystemMessage(content=build_system_prompt(state["skills"]))
        messages = [system_message, *state["messages"]]
        if hasattr(llm, "ainvoke"):
            response = await llm.ainvoke(messages)
        else:
            response = await asyncio.to_thread(llm.invoke, messages)
        return {"messages": [response], "skills": state["skills"]}

    return RunnableLambda(call_llm, afunc=acall_llm)
