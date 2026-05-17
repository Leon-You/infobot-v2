from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from typing import Any

from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient

logger = logging.getLogger(__name__)


def _normalize_server_config(server_config: Mapping[str, Any]) -> dict[str, Any]:
    normalized = dict(server_config)
    if "command" in normalized and "url" not in normalized:
        normalized.setdefault("transport", "stdio")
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
        normalized_servers[name] = _normalize_server_config(server_config)

    return normalized_servers


async def aload_mcp_servers(config: Mapping[str, Any]) -> list[BaseTool]:
    servers = _normalize_mcp_servers(config)
    if not servers:
        return []

    logger.info("MCP servers configured: %s", ", ".join(sorted(servers)))
    client = MultiServerMCPClient(servers)
    return await client.get_tools()


def load_mcp_servers(config: Mapping[str, Any]) -> list[BaseTool]:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(aload_mcp_servers(config))

    raise RuntimeError("load_mcp_servers cannot be called from a running event loop; use aload_mcp_servers instead")
