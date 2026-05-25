from __future__ import annotations

import asyncio

from app.agent.runtime import AgentRuntime
from app.config import Settings
from app.logging import configure_logging


def main() -> None:
    configure_logging()
    asyncio.run(amain())


async def amain() -> None:
    settings = Settings.from_env()
    runtime = await AgentRuntime.afrom_settings(
        settings,
        progress_callback=lambda message: print(f"\n{message}\n"),
    )

    print("Infobot CLI. Type /exit to quit.")

    try:
        while True:
            try:
                user_input = (await asyncio.to_thread(input, "> ")).strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break

            if not user_input:
                continue

            if user_input in {"/exit", "/quit"}:
                break

            response = await runtime.ahandle_user_message(user_input)
            print(response)
    finally:
        await runtime.aclose()
