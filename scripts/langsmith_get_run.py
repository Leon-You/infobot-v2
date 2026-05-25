from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from langsmith import Client


PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.config import load_dotenv  # noqa: E402


def dump_json(data: Any, output_path: Path | None) -> None:
    text = json.dumps(data, ensure_ascii=False, indent=2)
    if output_path is None:
        print(text)
        return

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(text + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fetch a LangSmith run by ID and print it as JSON.",
    )
    parser.add_argument("run_id", help="LangSmith run ID.")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Write JSON to this file instead of stdout.",
    )
    parser.add_argument(
        "--no-children",
        action="store_true",
        help="Do not load nested child runs.",
    )
    parser.add_argument(
        "--url",
        action="store_true",
        help="Include the LangSmith run URL when it can be resolved.",
    )
    args = parser.parse_args()

    load_dotenv(PROJECT_ROOT / ".env")

    client = Client()
    run = client.read_run(args.run_id, load_child_runs=not args.no_children)
    payload = run.model_dump(mode="json")

    if args.url:
        try:
            payload["url"] = client.get_run_url(run=run)
        except Exception as exc:  # pragma: no cover - best-effort metadata
            payload["url_error"] = str(exc)

    dump_json(payload, args.output)


if __name__ == "__main__":
    main()
