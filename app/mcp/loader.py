from __future__ import annotations

import logging
from collections.abc import Mapping
from contextlib import AsyncExitStack
from typing import Any

from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools

logger = logging.getLogger(__name__)


def _normalize_server_config(server_config: Mapping[str, Any]) -> dict[str, Any]:
    normalized = dict(server_config)
    if "command" in normalized and "url" not in normalized:
        normalized.setdefault("transport", "stdio")
    if "url" in normalized and "command" not in normalized:
        normalized.setdefault("transport", "http")
    return normalized


def _normalize_mcp_servers(config: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    servers = config.get("mcpServers", {})
    if not isinstance(servers, Mapping):
        raise ValueError("MCP config field 'mcpServers' must be an object")

    normalized_servers: dict[str, dict[str, Any]] = {}
    for name, server_config in servers.items():
        if not isinstance(name, str):
            raise ValueError("MCP server names must be strings")
        if not isinstance(server_config, Mapping):
            raise ValueError(f"MCP server '{name}' config must be an object")

        enabled = server_config.get("enabled", True)
        if not isinstance(enabled, bool):
            raise ValueError(f"MCP server '{name}' field 'enabled' must be a boolean")
        if not enabled:
            logger.info("MCP server disabled: %s", name)
            continue

        client_config = dict(server_config)
        client_config.pop("enabled", None)
        normalized_servers[name] = _normalize_server_config(client_config)

    return normalized_servers


class MCPToolSession:
    def __init__(self, config: Mapping[str, Any]) -> None:
        self._servers = _normalize_mcp_servers(config)
        self._client = MultiServerMCPClient(self._servers)
        self._exit_stack = AsyncExitStack()
        self._tools: list[BaseTool] = []
        self._opened = False

    @property
    def tools(self) -> list[BaseTool]:
        return self._tools

    @property
    def server_names(self) -> list[str]:
        return list(self._servers)

    async def open(self) -> list[BaseTool]:
        if self._opened:
            return self._tools

        self._opened = True
        if not self._servers:
            return []

        logger.info("MCP servers configured: %s", ", ".join(sorted(self._servers)))
        try:
            for name in self._servers:
                session = await self._exit_stack.enter_async_context(
                    self._client.session(name)
                )
                server_tools = await load_mcp_tools(session, server_name=name)
                tool_names = [tool.name for tool in server_tools]
                logger.info(
                    "Loaded MCP server '%s' tools: %s",
                    name,
                    ", ".join(tool_names) if tool_names else "none",
                )
                self._tools.extend(server_tools)
        except Exception:
            await self.aclose()
            raise

        return self._tools

    async def aclose(self) -> None:
        await self._exit_stack.aclose()
        self._tools = []
        self._opened = False


def create_mcp_tool_session(config: Mapping[str, Any]) -> MCPToolSession:
    return MCPToolSession(config)
