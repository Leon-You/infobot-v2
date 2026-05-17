from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    model: str
    api_key: str | None
    base_url: str | None
    proxy_url: str | None
    skills_dir: Path
    mcp_config_path: Path

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv(PROJECT_ROOT / ".env")

        return cls(
            model=os.getenv("INFOBOT_MODEL"),
            api_key=os.getenv("OPENROUTER_API_KEY") or os.getenv("OPENAI_API_KEY"),
            base_url=os.getenv("OPENROUTER_BASE_URL"),
            proxy_url=os.getenv("OPENROUTER_PROXY_URL") or os.getenv("OPNEEOUTER_PROXY_URL"),
            skills_dir=PROJECT_ROOT / "app" / "skills" / "builtin",
            mcp_config_path=PROJECT_ROOT / "config" / "mcp.json",
        )

    def load_mcp_config(self) -> dict:
        if not self.mcp_config_path.exists():
            return {"mcpServers": {}}

        return json.loads(self.mcp_config_path.read_text(encoding="utf-8"))


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return

    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")

        os.environ.setdefault(key, value)
