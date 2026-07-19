"""AI enrichment layer — BYOK, optional, and strictly fail-open.

This is the only place that may call an LLM. It runs *only* if the user has
provided their own key (ANTHROPIC_API_KEY) and the SDK is installed. Any
failure is swallowed so the deterministic core is never affected.

Per the project's standing rules:
  - BYOK: never embed a key; read it from the environment at call time.
  - Headroom: compress messages before the API call (see headroom_utils).
  - Fail-open: on any error, do nothing and let the core carry on.
"""

from __future__ import annotations

import os
import sys
from typing import Optional

try:  # local, zero-dependency compression wrapper (copied from tools/)
    from .headroom_utils import compress_messages
except Exception:  # noqa: BLE001
    def compress_messages(messages, model="claude-sonnet-5", preserve_system=False):
        return messages

MODEL = os.environ.get("FOCUSSTONE_MODEL", "claude-sonnet-5")


def is_enabled() -> bool:
    """AI enrichment is on only when the user supplied their own key."""
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def summarize_block(worklog_tail: str, block_n: int) -> Optional[str]:
    """Summarize the just-finished focus block into one short line.

    Returns the summary string (already suitable for the log), or None if AI is
    disabled or anything goes wrong. Never raises.
    """
    if not is_enabled():
        return None
    try:
        import anthropic  # imported lazily so the core has no hard dependency

        messages = [
            {
                "role": "user",
                "content": (
                    "Below is the tail of a Pomodoro worklog. In ONE short line "
                    "(max ~15 words, no preamble), note what was likely worked on "
                    f"during focus block {block_n} and one concrete next step.\n\n"
                    f"{worklog_tail}"
                ),
            }
        ]
        messages = compress_messages(messages, model=MODEL)

        client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env
        resp = client.messages.create(
            model=MODEL,
            max_tokens=80,
            messages=messages,
        )
        text = "".join(
            block.text for block in resp.content if getattr(block, "type", "") == "text"
        ).strip()
        return text or None
    except Exception as exc:  # noqa: BLE001 - fail open
        print(f"[ai] enrichment skipped: {exc}", file=sys.stderr)
        return None
