from __future__ import annotations

from app.agent.runtime import AgentRuntime
from app.config import Settings


def main() -> None:
    settings = Settings.from_env()
    runtime = AgentRuntime.from_settings(settings)

    print("Infobot CLI. Type /exit to quit.")

    while True:
        try:
            user_input = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not user_input:
            continue

        if user_input in {"/exit", "/quit"}:
            break

        response = runtime.handle_user_message(user_input)
        print(response)
