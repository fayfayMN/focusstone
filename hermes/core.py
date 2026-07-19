"""Deterministic Pomodoro core — session state, worklog, focus toggle.

Key-less and offline-safe: nothing here calls a network API. The device timer
is authoritative; this layer records what happened and toggles focus mode. The
optional AI layer (ai.py) is invoked separately and can never block or break
anything here.
"""

from __future__ import annotations

import threading
from datetime import datetime, date
from pathlib import Path
from typing import Any, Dict, Optional

from . import focus_windows

LOG_DIR = Path(__file__).resolve().parent / "logs"

# Valid event types the device (or a test client) may send.
EVENTS = {"work_start", "work_end", "break_start", "break_end", "session_reset"}

# In-memory session state. Guarded by a lock because the web server is
# concurrent. This is a convenience cache — the durable record is the log file.
_lock = threading.Lock()

# Separate lock for file writes: append_log is also called directly from the
# web layer (AI summary) outside _lock, so serialize all appends on their own
# lock to keep the durable worklog from interleaving under concurrent requests.
_log_lock = threading.Lock()
_session: Dict[str, Any] = {
    "phase": "idle",          # idle | work | break
    "block": 0,               # completed focus blocks today
    "work_started_at": None,  # datetime of the current block's start
    "focus_on": False,
}

# Which events are valid from which phase.
_VALID_TRANSITIONS: Dict[str, set] = {
    "idle":  {"work_start", "session_reset"},
    "work":  {"work_end", "break_start", "session_reset"},
    "break": {"break_end", "work_start", "session_reset"},
}


def _today_log() -> Path:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    path = LOG_DIR / f"{date.today().isoformat()}.md"
    if not path.exists():
        path.write_text(
            f"# Worklog — {date.today().isoformat()}\n\n", encoding="utf-8"
        )
    return path


def append_log(line: str) -> None:
    """Append a single Markdown line to today's worklog (durable record).

    Thread-safe: serialized on _log_lock so concurrent callers (event handler +
    AI enrichment) can't interleave partial writes.
    """
    with _log_lock:
        path = _today_log()
        with path.open("a", encoding="utf-8") as fh:
            fh.write(line.rstrip() + "\n")


def _hhmm(ts: Optional[datetime] = None) -> str:
    return (ts or datetime.now()).strftime("%H:%M")


def _mins(seconds: Optional[float]) -> str:
    if not seconds or seconds < 0:
        return "?m"
    return f"{round(seconds / 60)}m"


def handle_event(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Process one device event. Returns a small JSON-able response.

    Deterministic and fail-safe: unknown events are recorded but never raise.
    """
    event = str(payload.get("event", "")).strip()
    task = payload.get("task")
    now = datetime.now()

    if event not in EVENTS:
        append_log(f"- {_hhmm(now)}  ⚠ unknown event: {event!r}")
        return {"ok": False, "reason": "unknown_event", "event": event}

    with _lock:
        allowed = _VALID_TRANSITIONS.get(_session["phase"], set())
        if event not in allowed:
            return {
                "ok": False,
                "reason": "invalid_transition",
                "event": event,
                "phase": _session["phase"],
            }

        if event == "work_start":
            _session["phase"] = "work"
            _session["work_started_at"] = now
            focus_windows.enable()
            _session["focus_on"] = focus_windows.is_active()
            label = f" — {task}" if task else ""
            append_log(
                f"- {_hhmm(now)}  ▶ Focus block {_session['block'] + 1} started{label}"
            )

        elif event in ("work_end", "break_start"):
            started = _session.get("work_started_at")
            dur = (now - started).total_seconds() if started else None
            _session["block"] += 1
            _session["work_started_at"] = None
            _session["phase"] = "break" if event == "break_start" else "idle"
            focus_windows.disable()
            _session["focus_on"] = focus_windows.is_active()
            append_log(
                f"- {_hhmm(now)}  ⏸ Block {_session['block']} done ({_mins(dur)})"
            )
            if event == "break_start":
                append_log(f"- {_hhmm(now)}  ☕ Break — step away from the screen")

        elif event == "break_end":
            _session["phase"] = "idle"
            append_log(f"- {_hhmm(now)}  ⏭ Break over")

        elif event == "session_reset":
            _session["phase"] = "idle"
            focus_windows.disable()
            _session["work_started_at"] = None
            _session["focus_on"] = False
            _session["block"] = 0
            append_log(f"- {_hhmm(now)}  ■ Session reset")

        state = {
            "phase": _session["phase"],
            "block": _session["block"],
            "focus_on": _session["focus_on"],
        }

    return {"ok": True, "event": event, "state": state}


def snapshot() -> Dict[str, Any]:
    """Current in-memory state (for /health and tests)."""
    with _lock:
        return {
            "phase": _session["phase"],
            "block": _session["block"],
            "focus_on": _session["focus_on"],
            "work_started_at": (
                _session["work_started_at"].isoformat()
                if _session["work_started_at"]
                else None
            ),
        }
