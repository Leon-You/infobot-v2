from pathlib import Path

from app.config import Settings
from app.llm.factory import create_chat_model


def test_create_chat_model_uses_proxy_without_defaults():
    llm = create_chat_model(
        Settings(
            model="openai/gpt-5.2",
            api_key="test-key",
            base_url="https://openrouter.ai/api/v1",
            proxy_url="http://127.0.0.1:7890",
            skills_dir=Path("skills"),
            mcp_config_path=Path("mcp.json"),
        )
    )

    assert llm.model_name == "openai/gpt-5.2"
    assert llm.temperature is None
    assert llm.default_headers is None
    assert llm.openai_proxy == "http://127.0.0.1:7890"
