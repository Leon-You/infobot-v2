from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from app.config import PROJECT_ROOT
from app.scrapers.store import DEFAULT_SCRAPER_DIR


DEFAULT_WORKSPACE_DB = PROJECT_ROOT / "data" / "infobot.sqlite"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass(frozen=True)
class WorkspaceStore:
    db_path: Path = DEFAULT_WORKSPACE_DB
    scraper_dir: Path = DEFAULT_SCRAPER_DIR

    def __post_init__(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.scraper_dir.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def dashboard(self) -> dict:
        self.sync_scrapers()
        with self._connect() as conn:
            source_count = conn.execute("select count(*) from information_sources").fetchone()[0]
            enabled_jobs = conn.execute(
                "select count(*) from scheduled_jobs where enabled = 1"
            ).fetchone()[0]
            today = datetime.now(UTC).date().isoformat()
            today_runs = conn.execute(
                "select count(*) from source_runs where started_at >= ?",
                (f"{today}T00:00:00+00:00",),
            ).fetchone()[0]
            recent_failures = conn.execute(
                "select count(*) from source_runs where status = 'failed'"
            ).fetchone()[0]
            recent_runs = self._rows(
                conn.execute(
                    """
                    select r.*, s.name as source_name
                    from source_runs r
                    left join information_sources s on s.id = r.source_id
                    order by r.started_at desc
                    limit 8
                    """
                )
            )
            unhealthy_sources = self._rows(
                conn.execute(
                    """
                    select s.*
                    from information_sources s
                    where s.last_status = 'failed'
                    order by s.updated_at desc
                    limit 8
                    """
                )
            )
        return {
            "metrics": {
                "source_count": source_count,
                "enabled_jobs": enabled_jobs,
                "today_runs": today_runs,
                "recent_failures": recent_failures,
            },
            "recent_runs": recent_runs,
            "unhealthy_sources": unhealthy_sources,
        }

    def list_sources(self) -> list[dict]:
        self.sync_scrapers()
        with self._connect() as conn:
            return self._rows(
                conn.execute(
                    """
                    select s.*,
                           j.id as job_id,
                           j.enabled as job_enabled,
                           j.interval_seconds as job_interval_seconds,
                           j.next_run_at as job_next_run_at
                    from information_sources s
                    left join scheduled_jobs j on j.source_id = s.id
                    order by s.updated_at desc
                    """
                )
            )

    def get_source(self, source_id: str) -> dict | None:
        self.sync_scrapers()
        with self._connect() as conn:
            row = conn.execute(
                "select * from information_sources where id = ?",
                (source_id,),
            ).fetchone()
            if row is None:
                return None
            source = dict(row)
            script_path = Path(source["script_path"])
            source["script"] = script_path.read_text(encoding="utf-8") if script_path.exists() else ""
            source["recent_runs"] = self._rows(
                conn.execute(
                    """
                    select * from source_runs
                    where source_id = ?
                    order by started_at desc
                    limit 10
                    """,
                    (source_id,),
                )
            )
            return source

    def list_jobs(self) -> list[dict]:
        self.sync_scrapers()
        with self._connect() as conn:
            return self._rows(
                conn.execute(
                    """
                    select j.*, s.name as source_name, s.url as source_url, s.last_status
                    from scheduled_jobs j
                    left join information_sources s on s.id = j.source_id
                    order by j.updated_at desc
                    """
                )
            )

    def upsert_job(self, source_id: str, interval_seconds: int, enabled: bool = True) -> dict:
        now = _now()
        next_run_at = (datetime.now(UTC) + timedelta(seconds=interval_seconds)).isoformat(
            timespec="seconds"
        )
        with self._connect() as conn:
            existing = conn.execute(
                "select id from scheduled_jobs where source_id = ?",
                (source_id,),
            ).fetchone()
            if existing:
                job_id = existing["id"]
                conn.execute(
                    """
                    update scheduled_jobs
                    set interval_seconds = ?, enabled = ?, next_run_at = ?, updated_at = ?
                    where id = ?
                    """,
                    (interval_seconds, int(enabled), next_run_at, now, job_id),
                )
            else:
                job_id = uuid4().hex
                conn.execute(
                    """
                    insert into scheduled_jobs
                    (id, source_id, enabled, interval_seconds, next_run_at, created_at, updated_at)
                    values (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (job_id, source_id, int(enabled), interval_seconds, next_run_at, now, now),
                )
            conn.commit()
            return dict(conn.execute("select * from scheduled_jobs where id = ?", (job_id,)).fetchone())

    def set_job_enabled(self, job_id: str, enabled: bool) -> None:
        with self._connect() as conn:
            conn.execute(
                "update scheduled_jobs set enabled = ?, updated_at = ? where id = ?",
                (int(enabled), _now(), job_id),
            )
            conn.commit()

    def list_runs(self) -> list[dict]:
        with self._connect() as conn:
            return self._rows(
                conn.execute(
                    """
                    select r.*, s.name as source_name
                    from source_runs r
                    left join information_sources s on s.id = r.source_id
                    order by r.started_at desc
                    limit 100
                    """
                )
            )

    def record_run(
        self,
        *,
        source_id: str,
        trigger_type: str,
        status: str,
        result: dict | list | str | None,
        error: dict | str | None,
        duration_ms: int,
        started_at: str,
        finished_at: str,
    ) -> dict:
        run_id = uuid4().hex
        result_json = json.dumps(result, ensure_ascii=False, default=str) if result is not None else None
        error_json = json.dumps(error, ensure_ascii=False, default=str) if error is not None else None
        with self._connect() as conn:
            conn.execute(
                """
                insert into source_runs
                (id, source_id, trigger_type, status, result_json, error_json,
                 duration_ms, started_at, finished_at)
                values (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    source_id,
                    trigger_type,
                    status,
                    result_json,
                    error_json,
                    duration_ms,
                    started_at,
                    finished_at,
                ),
            )
            conn.execute(
                """
                update information_sources
                set last_run_at = ?, last_status = ?, updated_at = ?
                where id = ?
                """,
                (finished_at, status, finished_at, source_id),
            )
            conn.commit()
            return dict(conn.execute("select * from source_runs where id = ?", (run_id,)).fetchone())

    def sync_scrapers(self) -> None:
        now = _now()
        with self._connect() as conn:
            for script_path in sorted(self.scraper_dir.glob("*.py")):
                notes = self._parse_notes(script_path.with_suffix(".md"))
                source_id = script_path.stem
                existing = conn.execute(
                    "select id from information_sources where id = ?",
                    (source_id,),
                ).fetchone()
                if existing:
                    conn.execute(
                        """
                        update information_sources
                        set name = ?, url = ?, fields = ?, preconditions = ?,
                            script_path = ?, notes_path = ?, updated_at = ?
                        where id = ?
                        """,
                        (
                            notes["name"],
                            notes["url"],
                            notes["fields"],
                            notes["preconditions"],
                            str(script_path),
                            str(script_path.with_suffix(".md")),
                            now,
                            source_id,
                        ),
                    )
                else:
                    conn.execute(
                        """
                        insert into information_sources
                        (id, name, url, fields, preconditions, status, script_path,
                         notes_path, created_at, updated_at)
                        values (?, ?, ?, ?, ?, 'active', ?, ?, ?, ?)
                        """,
                        (
                            source_id,
                            notes["name"],
                            notes["url"],
                            notes["fields"],
                            notes["preconditions"],
                            str(script_path),
                            str(script_path.with_suffix(".md")),
                            now,
                            now,
                        ),
                    )
            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                create table if not exists information_sources (
                    id text primary key,
                    name text not null,
                    url text not null default '',
                    fields text not null default '',
                    preconditions text not null default '',
                    status text not null default 'active',
                    script_path text not null,
                    notes_path text,
                    last_run_at text,
                    last_status text,
                    created_at text not null,
                    updated_at text not null
                );

                create table if not exists source_runs (
                    id text primary key,
                    source_id text not null,
                    trigger_type text not null,
                    status text not null,
                    result_json text,
                    error_json text,
                    duration_ms integer not null default 0,
                    started_at text not null,
                    finished_at text not null,
                    foreign key(source_id) references information_sources(id)
                );

                create table if not exists scheduled_jobs (
                    id text primary key,
                    source_id text not null unique,
                    enabled integer not null default 1,
                    interval_seconds integer not null,
                    next_run_at text,
                    last_run_at text,
                    created_at text not null,
                    updated_at text not null,
                    foreign key(source_id) references information_sources(id)
                );
                """
            )
            conn.commit()

    def _parse_notes(self, notes_path: Path) -> dict:
        fallback = {
            "name": notes_path.stem.replace("_", " ").title(),
            "url": "",
            "fields": "",
            "preconditions": "",
        }
        if not notes_path.exists():
            return fallback

        text = notes_path.read_text(encoding="utf-8")
        lines = text.splitlines()
        if lines and lines[0].startswith("# "):
            fallback["name"] = lines[0][2:].strip()

        sections: dict[str, list[str]] = {}
        current: str | None = None
        for line in lines:
            if line.startswith("## "):
                current = line[3:].strip()
                sections[current] = []
            elif current is not None:
                sections[current].append(line)

        fallback["url"] = self._section_text(sections, "URL")
        fallback["fields"] = self._section_text(sections, "Fields")
        fallback["preconditions"] = self._section_text(sections, "Preconditions")
        return fallback

    def _section_text(self, sections: dict[str, list[str]], name: str) -> str:
        value = "\n".join(sections.get(name, [])).strip()
        return value if value not in {"Not specified.", "None."} else ""

    def _rows(self, cursor: sqlite3.Cursor) -> list[dict]:
        return [dict(row) for row in cursor.fetchall()]
