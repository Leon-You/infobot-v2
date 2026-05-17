from __future__ import annotations

import logging

from langchain_core.tools import BaseTool

logger = logging.getLogger(__name__)


def load_mcp_servers(config: dict) -> list[BaseTool]:
    servers = config.get("mcpServers", {})
    if servers:
        logger.info("MCP servers configured: %s", ", ".join(sorted(servers)))

    return []
