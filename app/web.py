from __future__ import annotations

import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.agent.runtime import AgentRuntime
from app.browser.script_runner import run_playwright_script
from app.browser.session import BrowserSession
from app.config import PROJECT_ROOT, Settings
from app.logging import configure_logging
from app.workspace.store import WorkspaceStore

logger = logging.getLogger(__name__)
STATIC_DIR = PROJECT_ROOT / "app" / "web_static"


class AgentMessageRequest(BaseModel):
    message: str
    context: dict[str, Any] | None = None


class JobRequest(BaseModel):
    source_id: str
    interval_seconds: int
    enabled: bool = True


class JobStateRequest(BaseModel):
    enabled: bool


class AppState:
    def __init__(self) -> None:
        self.progress_messages: list[str] = []
        self.store: WorkspaceStore | None = None
        self.runtime: AgentRuntime | None = None
        self.scheduler_task: asyncio.Task | None = None

    async def start(self) -> None:
        settings = Settings.from_env()
        self.store = WorkspaceStore()
        self.runtime = await AgentRuntime.afrom_settings(
            settings,
            progress_callback=self.progress_messages.append,
        )
        self.scheduler_task = asyncio.create_task(self._scheduler_loop())

    async def stop(self) -> None:
        if self.scheduler_task is not None:
            self.scheduler_task.cancel()
            try:
                await self.scheduler_task
            except asyncio.CancelledError:
                pass
        if self.runtime is not None:
            await self.runtime.aclose()

    async def handle_agent_message(self, payload: AgentMessageRequest) -> dict:
        if self.runtime is None:
            raise HTTPException(status_code=503, detail="Agent runtime is not ready")
        store = self.require_store()

        self.progress_messages.clear()
        message = (
            payload.message.strip()
            if self.runtime.pending_interrupt
            else _message_with_context(payload.message, payload.context)
        )
        reply = await self.runtime.ahandle_user_message(message)
        store.sync_scrapers()
        return {
            "reply": reply,
            "progress": self.progress_messages,
            "pending_interrupt": self.runtime.pending_interrupt,
        }

    async def run_source(self, source_id: str, trigger_type: str = "manual") -> dict:
        store = self.require_store()
        source = store.get_source(source_id)
        if source is None:
            raise HTTPException(status_code=404, detail="Information source not found")

        script_path = Path(source["script_path"])
        if not script_path.exists():
            raise HTTPException(status_code=404, detail="Scraper script not found")

        started = datetime.now(UTC)
        monotonic_start = time.monotonic()
        session = BrowserSession()
        try:
            response = await run_playwright_script(
                browser_session=session,
                script=script_path.read_text(encoding="utf-8"),
                group="validation",
                target="fresh",
                url=source.get("url") or None,
                label=source.get("name") or source_id,
                reset_validation_group=True,
            )
        finally:
            await session.aclose()

        finished = datetime.now(UTC)
        duration_ms = int((time.monotonic() - monotonic_start) * 1000)
        status = "success" if response.get("ok") else "failed"
        return store.record_run(
            source_id=source_id,
            trigger_type=trigger_type,
            status=status,
            result=response.get("result"),
            error=response.get("error"),
            duration_ms=duration_ms,
            started_at=started.isoformat(timespec="seconds"),
            finished_at=finished.isoformat(timespec="seconds"),
        )

    async def _scheduler_loop(self) -> None:
        while True:
            try:
                await self._run_due_jobs()
            except Exception:
                logger.exception("Scheduler tick failed")
            await asyncio.sleep(15)

    async def _run_due_jobs(self) -> None:
        now = datetime.now(UTC)
        for job in self.require_store().list_jobs():
            if not job.get("enabled") or not job.get("next_run_at"):
                continue
            try:
                next_run_at = datetime.fromisoformat(job["next_run_at"])
            except ValueError:
                continue
            if next_run_at > now:
                continue
            await self.run_source(job["source_id"], trigger_type="scheduled")
            self.require_store().upsert_job(
                source_id=job["source_id"],
                interval_seconds=int(job["interval_seconds"]),
                enabled=True,
            )

    def require_store(self) -> WorkspaceStore:
        if self.store is None:
            raise HTTPException(status_code=503, detail="Workspace store is not ready")
        return self.store


state = AppState()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await state.start()
    try:
        yield
    finally:
        await state.stop()


app = FastAPI(title="Infobot Workspace", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/state")
async def api_state() -> dict:
    return {
        "pending_interrupt": state.runtime.pending_interrupt if state.runtime is not None else False,
    }


@app.post("/api/agent/message")
async def api_agent_message(payload: AgentMessageRequest) -> dict:
    return await state.handle_agent_message(payload)


@app.get("/api/dashboard")
async def api_dashboard() -> dict:
    return state.require_store().dashboard()


@app.get("/api/sources")
async def api_sources() -> list[dict]:
    return state.require_store().list_sources()


@app.get("/api/sources/{source_id}")
async def api_source(source_id: str) -> dict:
    source = state.require_store().get_source(source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Information source not found")
    return source


@app.post("/api/sources/{source_id}/run")
async def api_run_source(source_id: str) -> dict:
    return await state.run_source(source_id)


@app.get("/api/jobs")
async def api_jobs() -> list[dict]:
    return state.require_store().list_jobs()


@app.post("/api/jobs")
async def api_upsert_job(payload: JobRequest) -> dict:
    if payload.interval_seconds < 60:
        raise HTTPException(status_code=400, detail="interval_seconds must be at least 60")
    return state.require_store().upsert_job(
        source_id=payload.source_id,
        interval_seconds=payload.interval_seconds,
        enabled=payload.enabled,
    )


@app.patch("/api/jobs/{job_id}/state")
async def api_job_state(job_id: str, payload: JobStateRequest) -> dict:
    state.require_store().set_job_enabled(job_id, payload.enabled)
    return {"ok": True}


@app.get("/api/runs")
async def api_runs() -> list[dict]:
    return state.require_store().list_runs()


def _message_with_context(message: str, context: dict[str, Any] | None) -> str:
    clean_message = message.strip()
    if not context:
        return clean_message
    context_json = json.dumps(context, ensure_ascii=False, default=str)
    return f"{clean_message}\n\n当前右侧工作区上下文：\n{context_json}"


def main() -> None:
    configure_logging()
    uvicorn.run("app.web:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    main()
