import asyncio
from contextlib import asynccontextmanager

import pytest
from langchain_core.tools import tool

from app.mcp.loader import create_mcp_tool_session


def test_mcp_tool_session_without_config():
    async def open_session():
        mcp_session = create_mcp_tool_session({"mcpServers": {}})
        return await mcp_session.open()

    assert asyncio.run(open_session()) == []


def test_mcp_tool_session_normalizes_stdio_config(monkeypatch):
    @tool
    def echo(value: str) -> str:
        """Return the provided value."""

        return value

    captured_connections = None

    class FakeMCPClient:
        def __init__(self, connections):
            nonlocal captured_connections
            captured_connections = connections

        @asynccontextmanager
        async def session(self, server_name):
            yield f"session:{server_name}"

    async def fake_load_mcp_tools(session, server_name=None):
        return [echo]

    monkeypatch.setattr("app.mcp.loader.MultiServerMCPClient", FakeMCPClient)
    monkeypatch.setattr("app.mcp.loader.load_mcp_tools", fake_load_mcp_tools)

    async def open_session():
        mcp_session = create_mcp_tool_session(
            {
                "mcpServers": {
                    "playwright": {
                        "command": "npx",
                        "args": ["-y", "@playwright/mcp@latest"],
                    }
                }
            }
        )
        return await mcp_session.open()

    tools = asyncio.run(open_session())

    assert tools == [echo]
    assert captured_connections == {
        "playwright": {
            "transport": "stdio",
            "command": "npx",
            "args": ["-y", "@playwright/mcp@latest"],
        }
    }


def test_mcp_tool_session_normalizes_http_config(monkeypatch):
    @tool
    def echo(value: str) -> str:
        """Return the provided value."""

        return value

    captured_connections = None

    class FakeMCPClient:
        def __init__(self, connections):
            nonlocal captured_connections
            captured_connections = connections

        @asynccontextmanager
        async def session(self, server_name):
            yield f"session:{server_name}"

    async def fake_load_mcp_tools(session, server_name=None):
        return [echo]

    monkeypatch.setattr("app.mcp.loader.MultiServerMCPClient", FakeMCPClient)
    monkeypatch.setattr("app.mcp.loader.load_mcp_tools", fake_load_mcp_tools)

    async def open_session():
        mcp_session = create_mcp_tool_session(
            {
                "mcpServers": {
                    "playwright": {
                        "url": "http://localhost:8931/mcp",
                    }
                }
            }
        )
        return await mcp_session.open()

    tools = asyncio.run(open_session())

    assert tools == [echo]
    assert captured_connections == {
        "playwright": {
            "transport": "http",
            "url": "http://localhost:8931/mcp",
        }
    }


def test_mcp_tool_session_skips_disabled_servers(monkeypatch):
    captured_connections = None

    class FakeMCPClient:
        def __init__(self, connections):
            nonlocal captured_connections
            captured_connections = connections

        @asynccontextmanager
        async def session(self, server_name):
            raise AssertionError("disabled MCP server should not be opened")

    monkeypatch.setattr("app.mcp.loader.MultiServerMCPClient", FakeMCPClient)

    async def open_session():
        mcp_session = create_mcp_tool_session(
            {
                "mcpServers": {
                    "playwright": {
                        "enabled": False,
                        "url": "http://localhost:8931/mcp",
                    }
                }
            }
        )
        return await mcp_session.open()

    assert asyncio.run(open_session()) == []
    assert captured_connections == {}


def test_mcp_tool_session_removes_enabled_from_client_config(monkeypatch):
    @tool
    def echo(value: str) -> str:
        """Return the provided value."""

        return value

    captured_connections = None

    class FakeMCPClient:
        def __init__(self, connections):
            nonlocal captured_connections
            captured_connections = connections

        @asynccontextmanager
        async def session(self, server_name):
            yield f"session:{server_name}"

    async def fake_load_mcp_tools(session, server_name=None):
        return [echo]

    monkeypatch.setattr("app.mcp.loader.MultiServerMCPClient", FakeMCPClient)
    monkeypatch.setattr("app.mcp.loader.load_mcp_tools", fake_load_mcp_tools)

    async def open_session():
        mcp_session = create_mcp_tool_session(
            {
                "mcpServers": {
                    "playwright": {
                        "enabled": True,
                        "url": "http://localhost:8931/mcp",
                    }
                }
            }
        )
        return await mcp_session.open()

    tools = asyncio.run(open_session())

    assert tools == [echo]
    assert captured_connections == {
        "playwright": {
            "transport": "http",
            "url": "http://localhost:8931/mcp",
        }
    }


def test_mcp_tool_session_keeps_client_session_open(monkeypatch):
    @tool
    def echo(value: str) -> str:
        """Return the provided value."""

        return value

    events = []

    class FakeMCPClient:
        def __init__(self, connections):
            self.connections = connections

        @asynccontextmanager
        async def session(self, server_name):
            events.append(f"open:{server_name}")
            try:
                yield f"session:{server_name}"
            finally:
                events.append(f"close:{server_name}")

    async def fake_load_mcp_tools(session, server_name=None):
        events.append(f"load:{session}:{server_name}")
        return [echo]

    async def run_session():
        monkeypatch.setattr("app.mcp.loader.MultiServerMCPClient", FakeMCPClient)
        monkeypatch.setattr("app.mcp.loader.load_mcp_tools", fake_load_mcp_tools)

        mcp_session = create_mcp_tool_session(
            {
                "mcpServers": {
                    "playwright": {
                        "url": "http://localhost:8931/mcp",
                    }
                }
            }
        )
        tools = await mcp_session.open()

        assert tools == [echo]
        assert events == ["open:playwright", "load:session:playwright:playwright"]

        await mcp_session.aclose()

    asyncio.run(run_session())

    assert events == [
        "open:playwright",
        "load:session:playwright:playwright",
        "close:playwright",
    ]


def test_mcp_tool_session_rejects_invalid_config():
    with pytest.raises(ValueError, match="mcpServers"):
        create_mcp_tool_session({"mcpServers": []})


def test_mcp_tool_session_rejects_invalid_enabled_value():
    with pytest.raises(ValueError, match="enabled"):
        create_mcp_tool_session(
            {
                "mcpServers": {
                    "playwright": {
                        "enabled": "false",
                        "url": "http://localhost:8931/mcp",
                    }
                }
            }
        )
