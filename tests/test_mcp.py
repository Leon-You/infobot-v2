import pytest
from langchain_core.tools import tool

from app.mcp.loader import load_mcp_servers


def test_load_mcp_servers_without_config():
    assert load_mcp_servers({"mcpServers": {}}) == []


def test_load_mcp_servers_normalizes_stdio_config(monkeypatch):
    @tool
    def echo(value: str) -> str:
        """Return the provided value."""

        return value

    captured_connections = None

    class FakeMCPClient:
        def __init__(self, connections):
            nonlocal captured_connections
            captured_connections = connections

        async def get_tools(self):
            return [echo]

    monkeypatch.setattr("app.mcp.loader.MultiServerMCPClient", FakeMCPClient)

    tools = load_mcp_servers(
        {
            "mcpServers": {
                "playwright": {
                    "command": "npx",
                    "args": ["-y", "@playwright/mcp@latest"],
                }
            }
        }
    )

    assert tools == [echo]
    assert captured_connections == {
        "playwright": {
            "transport": "stdio",
            "command": "npx",
            "args": ["-y", "@playwright/mcp@latest"],
        }
    }


def test_load_mcp_servers_rejects_invalid_config():
    with pytest.raises(ValueError, match="mcpServers"):
        load_mcp_servers({"mcpServers": []})
