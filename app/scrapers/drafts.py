from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from app.config import PROJECT_ROOT

DEFAULT_SCRAPER_RUNS_DIR = PROJECT_ROOT / "generated" / "scraper_runs"
DEFAULT_RESULT_PREVIEW_CHARS = 4_000


@dataclass(frozen=True)
class ValidatedScraperDraft:
    script: str
    result: Any
    meta: dict[str, Any]
    script_path: Path
    result_path: Path
    meta_path: Path


class NoValidatedScraperDraftError(RuntimeError):
    pass


class ScraperDraftStore:
    def __init__(self, runs_dir: Path = DEFAULT_SCRAPER_RUNS_DIR) -> None:
        self._run_dir = runs_dir / _new_run_name()

    @property
    def run_dir(self) -> Path:
        return self._run_dir

    @property
    def script_path(self) -> Path:
        return self._run_dir / "latest.py"

    @property
    def result_path(self) -> Path:
        return self._run_dir / "latest_result.json"

    @property
    def meta_path(self) -> Path:
        return self._run_dir / "latest_meta.json"

    def save_validation(
        self,
        *,
        script: str,
        response: dict[str, Any],
        url: str | None = None,
        label: str | None = None,
        page_id: str | None = None,
    ) -> None:
        self._run_dir.mkdir(parents=True, exist_ok=True)
        normalized_script = _normalize_script(script)
        result = response.get("result")
        meta = {
            "updated_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "ok": response.get("ok") is True,
            "group": "validation",
            "script_hash": _hash_text(normalized_script),
            "result_hash": _hash_json(result),
            "url": url,
            "label": label,
            "page_id": page_id,
            "script_path": str(self.script_path),
            "result_path": str(self.result_path),
        }

        self.script_path.write_text(normalized_script, encoding="utf-8")
        self.result_path.write_text(
            json.dumps(result, ensure_ascii=False, indent=2, default=str) + "\n",
            encoding="utf-8",
        )
        self.meta_path.write_text(
            json.dumps(meta, ensure_ascii=False, indent=2, default=str) + "\n",
            encoding="utf-8",
        )

    def load_validated(self) -> ValidatedScraperDraft:
        if not self.script_path.exists():
            raise NoValidatedScraperDraftError("No validation scraper draft script exists")
        if not self.result_path.exists():
            raise NoValidatedScraperDraftError("No validation scraper draft result exists")
        if not self.meta_path.exists():
            raise NoValidatedScraperDraftError("No validation scraper draft metadata exists")

        script = self.script_path.read_text(encoding="utf-8")
        result = json.loads(self.result_path.read_text(encoding="utf-8"))
        meta = json.loads(self.meta_path.read_text(encoding="utf-8"))
        if meta.get("ok") is not True:
            raise NoValidatedScraperDraftError("Latest validation scraper draft did not pass")
        if meta.get("group") != "validation":
            raise NoValidatedScraperDraftError("Latest scraper draft is not a validation draft")
        if meta.get("script_hash") != _hash_text(script):
            raise NoValidatedScraperDraftError("Latest validation scraper draft script is stale")
        if meta.get("result_hash") != _hash_json(result):
            raise NoValidatedScraperDraftError("Latest validation scraper draft result is stale")

        return ValidatedScraperDraft(
            script=script,
            result=result,
            meta=meta,
            script_path=self.script_path,
            result_path=self.result_path,
            meta_path=self.meta_path,
        )

    def validation_result_preview(self, max_chars: int = DEFAULT_RESULT_PREVIEW_CHARS) -> str:
        draft = self.load_validated()
        rendered = json.dumps(draft.result, ensure_ascii=False, indent=2, default=str)
        if len(rendered) <= max_chars:
            return rendered
        return rendered[:max_chars] + "\n...（已截断）"


def _new_run_name() -> str:
    timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    suffix = uuid4().hex[:8]
    return f"run_{timestamp}_{suffix}"


def _normalize_script(script: str) -> str:
    stripped = script.strip()
    if not stripped:
        return "\n"
    return f"{stripped}\n"


def _hash_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _hash_json(value: Any) -> str:
    rendered = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(rendered.encode("utf-8")).hexdigest()
