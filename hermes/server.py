"""Hermes gateway — local HTTP listener for the FocusStone device.

Endpoints:
  GET  /        live dashboard (browser UI — start/break/reset, worklog viewer)
  POST /event   device reports a state transition (work_start, break_start, ...)
  GET  /config  device pulls durations + task queue (no reflash needed)
  GET  /health  liveness + current session snapshot
  GET  /log     today's raw worklog as plain text

Run:
  uvicorn hermes.server:app --host 0.0.0.0 --port 8787
(run from the focusstone/ project root so `hermes` is importable as a package)
"""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel

from . import ai, core

app = FastAPI(title="FocusStone Hermes gateway", version="0.1.0")

CONFIG = {
    "work_s": int(os.environ.get("FOCUSSTONE_WORK_S", 25 * 60)),
    "break_s": int(os.environ.get("FOCUSSTONE_BREAK_S", 5 * 60)),
    "long_break_s": int(os.environ.get("FOCUSSTONE_LONG_BREAK_S", 15 * 60)),
    "long_break_every": int(os.environ.get("FOCUSSTONE_LONG_EVERY", 4)),
}

_DASHBOARD_PATH = Path(__file__).resolve().parent / "dashboard.html"


class Event(BaseModel):
    event: str
    device_id: str = "focusstone-1"
    cycle: Optional[int] = None
    duration_s: Optional[int] = None
    ts: Optional[str] = None
    task: Optional[str] = None


@app.get("/", response_class=HTMLResponse)
def dashboard():
    return _DASHBOARD_PATH.read_text(encoding="utf-8")


@app.get("/log", response_class=PlainTextResponse)
def get_log():
    path = core.LOG_DIR / f"{date.today().isoformat()}.md"
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def _worklog_tail(n_lines: int = 12) -> str:
    """Return the last n lines of today's worklog, for AI context."""
    path = core.LOG_DIR / f"{date.today().isoformat()}.md"
    if not path.exists():
        return ""
    lines = path.read_text(encoding="utf-8").splitlines()
    return "\n".join(lines[-n_lines:])


@app.post("/event")
def post_event(evt: Event) -> Dict[str, Any]:
    result = core.handle_event(evt.model_dump())

    if evt.event == "break_start" and ai.is_enabled():
        block_n = result.get("state", {}).get("block", 0)
        summary = ai.summarize_block(_worklog_tail(), block_n)
        if summary:
            core.append_log(f"  - \U0001f9e0 {summary}")
            result["ai_summary"] = summary

    return result


@app.get("/config")
def get_config() -> Dict[str, Any]:
    return {"durations": CONFIG, "tasks": _load_tasks()}


@app.get("/health")
def health() -> Dict[str, Any]:
    return {
        "ok": True,
        "ai_enabled": ai.is_enabled(),
        "session": core.snapshot(),
    }


def _load_tasks() -> List[str]:
    """Optional day's task queue from hermes/tasks.txt (one per line). Empty is fine."""
    path = Path(__file__).resolve().parent / "tasks.txt"
    if not path.exists():
        return []
    return [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
