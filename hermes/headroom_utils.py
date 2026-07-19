"""Headroom context compression — drop-in module for any Python project.

Headroom (https://github.com/headroomlabs-ai/headroom) is an Apache 2.0 local
compression layer that cuts LLM context tokens 47–92% on agent workloads. It
makes local and free-tier models viable for multi-turn use by compressing
conversation history, tool outputs, and system prompts before they hit the model.

This module is a SELF-CONTAINED, ZERO-DEPENDENCY wrapper. Copy it into any
project and use it immediately — it degrades gracefully when headroom isn't
installed (fail-open: returns uncompressed messages).

QUICK START
-----------
    from headroom_utils import compress_messages, is_available

    messages = [{"role": "system", "content": "You are a helpful assistant."},
                {"role": "user", "content": "Hello!"}]

    # One-liner — safe to call even if headroom isn't installed
    messages = compress_messages(messages, model="gpt-4o")

STREAMLIT SIDEBAR (optional)
----------------------------
    from headroom_utils import render_sidebar

    with st.sidebar:
        # Renders enable checkbox + mode selector. Returns (enabled, mode, port).
        enabled, mode, port = render_sidebar(st)

INSTALL
-------
    pip install "headroom-ai[ml]"    # ~500 MB one-time model download

Without it installed, compress_messages() is a no-op and the sidebar shows
install instructions. No import errors, no crashes.
"""

from __future__ import annotations

import traceback
from typing import Any, Callable, Dict, List, Optional, Tuple

# ── Lazy import guard ────────────────────────────────────────────────────────
# These stay None until the first call to is_available(), so importing this
# module never fails even if headroom isn't installed.

_available: Optional[bool] = None
_compress_fn: Any = None


def is_available() -> bool:
    """Check if Headroom is installed and importable. Cached after first call."""
    global _available, _compress_fn
    if _available is not None:
        return _available
    try:
        from headroom import compress as _c
        _compress_fn = _c
        _available = True
    except ImportError:
        _available = False
        _compress_fn = False  # sentinel: tried and failed
    return _available


# ── Model reference mapping ──────────────────────────────────────────────────
# Headroom uses the model name to pick the right tokenizer and compression
# strategy. This maps common model prefixes to known references.


def _compress_ref(model: str) -> str:
    """Map a provider model name to a Headroom-compatible compression reference."""
    m = model.lower()
    if "gemini" in m:
        return "gemini-2.0-flash"
    if "llama" in m:
        return "llama-3.3-70b"
    if "deepseek" in m:
        return "deepseek-chat"
    if "gpt" in m or "openai" in m:
        return "gpt-4o"
    if "claude" in m or "anthropic" in m:
        return "claude-sonnet-4-5"
    if "gemma" in m:
        return "gemma-2-9b"
    if "qwen" in m:
        return "qwen-2.5-14b"
    if "mistral" in m or "mixtral" in m:
        return "mistral-large"
    # Fallback: let Headroom auto-detect from the model string itself
    return model


# ── Core API ─────────────────────────────────────────────────────────────────


def compress_messages(
    messages: List[Dict[str, str]],
    model: str = "gpt-4o",
    preserve_system: bool = False,
) -> List[Dict[str, str]]:
    """Compress a message list. Returns compressed messages, or the original
    list on any failure (fail-open — the LLM call must never break because
    compression failed).

    Args:
        messages: Standard [{"role": "...", "content": "..."}] list.
        model: The LLM model you're sending to (used to pick tokenizer/strategy).
               Pass the actual model name (e.g. "gpt-4o-mini", "claude-sonnet-4-5").
        preserve_system: If True, system messages are kept verbatim and only
                         user/assistant messages are compressed. Use this when
                         the system prompt contains a JSON schema or other
                         structure the model must see exactly.

    Returns:
        The compressed message list, or the original list if compression is
        unavailable or fails.
    """
    if not is_available() or not _compress_fn:
        return messages

    try:
        if preserve_system:
            system = [m for m in messages if m["role"] == "system"]
            rest = [m for m in messages if m["role"] != "system"]
            if not rest:
                return messages  # nothing to compress
            result = _compress_fn(rest, model=_compress_ref(model))
            return system + list(result.messages)
        else:
            result = _compress_fn(messages, model=_compress_ref(model))
            return list(result.messages)
    except Exception:
        # Fail open — the LLM call proceeds with uncompressed messages.
        # Print traceback to stderr so developers can debug, but never
        # let a compression failure break the application.
        traceback.print_exc()
        return messages


def wrap_chat(
    chat_fn: Callable,
    model: str = "gpt-4o",
    preserve_system: bool = False,
) -> Callable:
    """Wrap an existing chat function with Headroom compression.

    Args:
        chat_fn: A function that takes (messages, ...) as its first positional
                 arg (after self if it's a method). E.g. `openai.chat.completions.create`.
        model: The model name for compression reference.
        preserve_system: Keep system messages verbatim.

    Returns:
        A wrapped function with the same signature that compresses messages
        before passing them to the original.

    Example:
        from openai import OpenAI
        client = OpenAI()
        original_create = client.chat.completions.create
        client.chat.completions.create = wrap_chat(original_create, model="gpt-4o")
    """
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        # Try to find 'messages' in kwargs or first positional arg
        if "messages" in kwargs:
            kwargs["messages"] = compress_messages(
                kwargs["messages"], model=model, preserve_system=preserve_system
            )
        elif args:
            msgs = compress_messages(
                args[0], model=model, preserve_system=preserve_system
            )
            args = (msgs,) + args[1:]
        return chat_fn(*args, **kwargs)

    return wrapper


# ── Streamlit sidebar (optional — safe to call even without streamlit) ───────


def render_sidebar(
    st: Any,
    key_prefix: str = "headroom",
) -> Tuple[bool, str, int]:
    """Render Headroom controls in a Streamlit sidebar. Safe to call even when
    headroom isn't installed — shows install instructions in that case.

    Args:
        st: The streamlit module (pass `st` from `import streamlit as st`).
        key_prefix: Prefix for session_state keys (use different prefixes if
                    you call this in multiple places).

    Returns:
        (enabled: bool, mode: str, proxy_port: int)
        - enabled: True if the user wants compression on.
        - mode: "library" or "proxy".
        - proxy_port: Port number for proxy mode (default 8787).

    Example:
        import streamlit as st
        from headroom_utils import render_sidebar

        with st.sidebar:
            enabled, mode, port = render_sidebar(st)

        # Later, when calling your LLM:
        messages = compress_messages(messages, model=your_model)
        # Or pass (enabled, mode, port) through to your own chat function.
    """
    k_enabled = f"{key_prefix}_enabled"
    k_mode = f"{key_prefix}_mode"
    k_port = f"{key_prefix}_proxy_port"

    st.session_state.setdefault(k_enabled, False)
    st.session_state.setdefault(k_mode, "library")
    st.session_state.setdefault(k_port, 8787)

    st.divider()
    st.subheader("🗜️ Context compression")
    st.caption(
        "Makes long conversations and large descriptions fit in the model's "
        "context window — cuts token usage 47–92% on agent workloads."
    )

    use_compression = st.checkbox(
        "Enable Headroom compression",
        value=st.session_state[k_enabled],
        help="Compresses messages before sending to the LLM. Requires "
        '`pip install "headroom-ai[ml]"` (~500 MB one-time model '
        "download on first use, then cached on disk).",
    )
    st.session_state[k_enabled] = use_compression

    if not use_compression:
        return False, "library", 8787

    if not is_available():
        st.warning(
            "⚠️ Headroom not installed. Run: "
            '`pip install "headroom-ai[ml]"` then restart the app. '
            "Compression disabled for now."
        )
        st.session_state[k_enabled] = False
        return False, "library", 8787

    st.success("✅ Headroom is installed.")

    comp_mode = st.radio(
        "Compression mode",
        ["Library (in-process)", "Proxy (localhost:8787)"],
        index=0 if st.session_state[k_mode] == "library" else 1,
        help="Library: compress in-process, works with all providers. "
        "Proxy: route through a local Headroom proxy — faster but "
        "only for OpenAI-format providers. Start proxy first: "
        "`headroom proxy --port 8787`",
    )
    st.session_state[k_mode] = (
        "library" if "Library" in comp_mode else "proxy"
    )

    if st.session_state[k_mode] == "proxy":
        proxy_port_str = st.text_input(
            "Proxy port",
            value=str(st.session_state[k_port]),
            help="Port the Headroom proxy is running on. "
            "Start it with: `headroom proxy --port PORT`",
        )
        try:
            st.session_state[k_port] = int(proxy_port_str)
        except ValueError:
            st.warning("Port must be a number. Using default 8787.")
            st.session_state[k_port] = 8787

    return (
        st.session_state[k_enabled],
        st.session_state[k_mode],
        st.session_state[k_port],
    )


# ── Convenience: one-call setup ──────────────────────────────────────────────


def quick_setup(model: str = "gpt-4o") -> Callable:
    """One-liner to get a compression function pre-configured for a model.

    Args:
        model: The LLM model you're using (used for compression reference).

    Returns:
        A function `compress(msgs, preserve_system=False)` you can call inline.

    Example:
        compress = quick_setup("gpt-4o-mini")
        messages = compress(messages)
    """
    def _compress(msgs: List[Dict], preserve_system: bool = False) -> List[Dict]:
        return compress_messages(msgs, model=model, preserve_system=preserve_system)
    return _compress
