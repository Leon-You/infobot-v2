from app.mcp.loader import load_mcp_servers


def test_load_mcp_servers_without_config():
    assert load_mcp_servers({"mcpServers": {}}) == []
