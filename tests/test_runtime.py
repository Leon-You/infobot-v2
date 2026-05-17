import asyncio

from langchain_core.messages import AIMessage

from app.agent.graph import build_agent_graph
from app.agent.runtime import AgentRuntime
from app.skills.registry import SkillRegistry


def test_runtime_reuses_conversation_memory():
    seen_messages = []

    class RecordingModel:
        def invoke(self, messages):
            seen_messages.append(messages)
            return AIMessage(content=f"response-{len(seen_messages)}")

    graph = build_agent_graph(RecordingModel(), SkillRegistry([]))
    runtime = AgentRuntime(graph)

    assert runtime.handle_user_message("first") == "response-1"
    assert runtime.handle_user_message("second") == "response-2"

    second_call_contents = [message.content for message in seen_messages[1]]

    assert "first" in second_call_contents
    assert "response-1" in second_call_contents
    assert "second" in second_call_contents


def test_runtime_reuses_conversation_memory_async():
    seen_messages = []

    class RecordingModel:
        async def ainvoke(self, messages):
            seen_messages.append(messages)
            return AIMessage(content=f"response-{len(seen_messages)}")

    graph = build_agent_graph(RecordingModel(), SkillRegistry([]))
    runtime = AgentRuntime(graph)

    assert asyncio.run(runtime.ahandle_user_message("first")) == "response-1"
    assert asyncio.run(runtime.ahandle_user_message("second")) == "response-2"

    second_call_contents = [message.content for message in seen_messages[1]]

    assert "first" in second_call_contents
    assert "response-1" in second_call_contents
    assert "second" in second_call_contents
