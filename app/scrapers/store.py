from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
import re

from app.config import PROJECT_ROOT

DEFAULT_SCRAPER_DIR = PROJECT_ROOT / "generated" / "scrapers"


@dataclass(frozen=True)
class SavedScraper:
    name: str
    script_path: Path
    notes_path: Path


def save_playwright_scraper(
    *,
    name: str,
    script: str,
    fields: str,
    url: str,
    preconditions: str,
    validation_sample: str,
    limitations: str = "",
    output_dir: Path = DEFAULT_SCRAPER_DIR,
) -> SavedScraper:
    safe_name = _safe_scraper_name(name)
    output_dir.mkdir(parents=True, exist_ok=True)

    script_path = output_dir / f"{safe_name}.py"
    notes_path = output_dir / f"{safe_name}.md"

    script_path.write_text(_normalize_script(script), encoding="utf-8")
    notes_path.write_text(
        _build_notes(
            name=name,
            fields=fields,
            url=url,
            preconditions=preconditions,
            validation_sample=validation_sample,
            limitations=limitations,
        ),
        encoding="utf-8",
    )

    return SavedScraper(name=safe_name, script_path=script_path, notes_path=notes_path)


def _safe_scraper_name(name: str) -> str:
    normalized = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip().lower())
    normalized = normalized.strip("_")
    if not normalized:
        raise ValueError("Scraper name cannot be empty")
    return normalized[:80]


def _normalize_script(script: str) -> str:
    stripped = script.strip()
    if not stripped:
        raise ValueError("Scraper script cannot be empty")
    return f"{stripped}\n"


def _build_notes(
    *,
    name: str,
    fields: str,
    url: str,
    preconditions: str,
    validation_sample: str,
    limitations: str,
) -> str:
    created_at = datetime.now(UTC).isoformat(timespec="seconds")
    return (
        f"# {name}\n\n"
        f"Created: {created_at}\n\n"
        "## URL\n\n"
        f"{url.strip() or 'Not specified.'}\n\n"
        "## Fields\n\n"
        f"{fields.strip() or 'Not specified.'}\n\n"
        "## Preconditions\n\n"
        f"{preconditions.strip() or 'None.'}\n\n"
        "## Latest Validation Sample\n\n"
        f"{validation_sample.strip() or 'Not specified.'}\n\n"
        "## Known Limitations\n\n"
        f"{limitations.strip() or 'None.'}\n"
    )
