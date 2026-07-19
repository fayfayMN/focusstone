"""Focus mode (Do Not Disturb) toggle — deterministic, key-less, fail-open.

Windows 11's native "Do Not Disturb" / Focus Assist has no clean, officially
supported CLI, so toggling it programmatically is best-effort. Rather than
pretend otherwise, this module uses a layered strategy so the *core stays
deterministic and verifiable* even when the native toggle isn't available:

  1. User escape hatch (preferred): if the env vars FOCUS_ON_CMD / FOCUS_OFF_CMD
     are set, run them. This lets you wire in whatever actually silences your
     machine (a Focus Assist helper .exe, `nircmd`, a Slack DND script, etc.).
  2. Best-effort native toggle: nudge the Windows quiet-hours registry value.
     Documented as best-effort — Win11 does not always honour it live.
  3. Always: write/remove a marker file (logs/.focus_active) so the state is
     deterministically observable by tests, other tools, and the AI layer.

Every step is wrapped so a failure never propagates — the timer/logging core
must never break because DND toggling failed.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

MARKER = Path(__file__).resolve().parent / "logs" / ".focus_active"

# Best-effort registry location Win11 uses for the global quiet-hours toggle.
# Treated as advisory only — see module docstring.
_QUIET_HOURS_KEY = r"HKCU\Software\Microsoft\Windows\CurrentVersion\Notifications\Settings"
_QUIET_HOURS_VALUE = "NOC_GLOBAL_SETTING_TOGGLE_QUIET_HOURS"


def _run(cmd: str) -> None:
    """Run a shell command, swallowing any error (fail-open)."""
    try:
        subprocess.run(cmd, shell=True, check=False, capture_output=True, timeout=10)
    except Exception as exc:  # noqa: BLE001 - never propagate
        print(f"[focus] command failed: {exc}", file=sys.stderr)


def _set_marker(active: bool) -> None:
    try:
        MARKER.parent.mkdir(parents=True, exist_ok=True)
        if active:
            MARKER.write_text("1", encoding="utf-8")
        elif MARKER.exists():
            MARKER.unlink()
    except Exception as exc:  # noqa: BLE001
        print(f"[focus] marker update failed: {exc}", file=sys.stderr)


def _native_toggle(active: bool) -> None:
    """Best-effort Win11 quiet-hours nudge. No-op off Windows."""
    if not sys.platform.startswith("win"):
        return
    val = 1 if active else 0
    _run(
        f'reg add "{_QUIET_HOURS_KEY}" /v {_QUIET_HOURS_VALUE} '
        f"/t REG_DWORD /d {val} /f"
    )


def enable() -> bool:
    """Turn focus mode ON. Returns True if the state marker was set."""
    cmd = os.environ.get("FOCUS_ON_CMD")
    if cmd:
        _run(cmd)
    else:
        _native_toggle(True)
    _set_marker(True)
    return is_active()


def disable() -> bool:
    """Turn focus mode OFF. Returns True if the marker was cleared."""
    cmd = os.environ.get("FOCUS_OFF_CMD")
    if cmd:
        _run(cmd)
    else:
        _native_toggle(False)
    _set_marker(False)
    return not is_active()


def is_active() -> bool:
    """Whether focus mode is currently marked active (deterministic source of truth)."""
    return MARKER.exists()
