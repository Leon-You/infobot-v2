from __future__ import annotations

from langchain_core.tools import BaseTool


def adapt_mcp_tools(server_tools: list[BaseTool]) -> list[BaseTool]:
    """Convert MCP tools into LangChain-compatible tools.

    This is a placeholder until concrete MCP servers are configured.
    """

    return server_tools
