"""Keys never travel in tool call arguments (usability review F27 follow-up).

A key that somebody pastes into the chat can end up in the arguments a model
passes to a tool (the AI routes tool refuses it, but the model already wrote it
into its call). Those arguments are shown in the step card, sent to the browser
in SSE ``tool`` events, written to the run journal and stored with the session.
Whatever looks like a key is masked before any of that happens, for every role.

What counts as a key:

* the patterns the AI routes tool refuses (``api/ai_routes_tool.py``);
* common provider prefixes: ``sk-`` (also ``sk-ant-``, ``sk-or-``, ``sk-proj-``),
  ``sk_live_``/``sk_test_``, ``AKIA``, ``AIza``, ``ghp_`` and its siblings,
  ``github_pat_``, ``glpat-``, ``xoxb-`` and its siblings, JWTs and private key
  blocks;
* a bearer token after ``Bearer``;
* the value of an argument whose name says it holds a secret (``api_key``,
  ``token``, ``password``, ...);
* a long high-entropy token: 32 characters or more, upper and lower case letters
  and at least three digits, and about four bits per character or more. Hex ids,
  UUIDs, commit hashes and paths stay readable.

The mask is ``[redacted]``, the word the step card already uses for secrets in
shell commands. Only text changes: numbers, booleans and the shape of the
arguments stay as they were.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter

MASK = "[redacted]"

_PREFIXED = re.compile(
    r"(?:\bsk-(?:ant-|or-|proj-|svcacct-|admin-)?[A-Za-z0-9_-]{8,}"
    r"|\b(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{8,}"
    r"|\bAKIA[0-9A-Z]{12,}"
    r"|\bAIza[0-9A-Za-z_-]{20,}"
    r"|\bgh[pousr]_[A-Za-z0-9]{20,}"
    r"|\bgithub_pat_[A-Za-z0-9_]{20,}"
    r"|\bglpat-[A-Za-z0-9_-]{16,}"
    r"|\bxox[abeprs]-[A-Za-z0-9-]{8,}"
    r"|\bey[A-Za-z0-9_-]{10,}\.ey[A-Za-z0-9_-]{10,}(?:\.[A-Za-z0-9_-]+)?"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$))"
)
_BEARER = re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9._~+/=-]{8,}")
_TOKEN = re.compile(r"[A-Za-z0-9_+/=-]{32,}")
_SECRET_NAME = re.compile(
    r"(?i)(secret|api[_-]?key|access[_-]?key|private[_-]?key|(?<!max_)(?<!num_)token(?!s?_count)|password|passwd|authorization|credential)")
_QUICK = re.compile(r"sk-|sk_|pk_|rk_|AKIA|AIza|gh[pousr]_|github_pat_|glpat-|xox[abeprs]-|eyJ|-----BEGIN|(?i:bearer)|[A-Za-z0-9_+/=-]{32,}")


def _high_entropy(token: str) -> bool:
    if len(token) < 32 or token[0] in "/.~":
        return False
    if not (re.search(r"[a-z]", token) and re.search(r"[A-Z]", token)) or sum(c.isdigit() for c in token) < 3:
        return False
    counts = Counter(token)
    bits = -sum(n / len(token) * math.log2(n / len(token)) for n in counts.values())
    return bits >= 4.0


def looks_secret(text: str) -> bool:
    """True when ``text`` holds something that looks like a key."""
    if not isinstance(text, str) or not text or not _QUICK.search(text):
        return False
    return bool(_PREFIXED.search(text) or _BEARER.search(text) or any(_high_entropy(t) for t in _TOKEN.findall(text)))


def redact_text(text):
    """``text`` with every key-shaped part replaced by the mask. Anything else is returned as is."""
    if not isinstance(text, str) or not text or not _QUICK.search(text):
        return text
    out = _PREFIXED.sub(MASK, text)
    out = _BEARER.sub(lambda m: m.group(1) + " " + MASK, out)
    return _TOKEN.sub(lambda m: MASK if _high_entropy(m.group(0)) else m.group(0), out)


def redact_args(value, name: str = ""):
    """A copy of tool call arguments (any JSON shape) with keys masked."""
    if isinstance(value, dict):
        return {k: redact_args(v, str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_args(v, name) for v in value]
    if isinstance(value, str):
        if name and _SECRET_NAME.search(name) and value.strip():
            return MASK
        return redact_text(value)
    return value


def redact_arguments_json(raw):
    """The ``function.arguments`` of a tool call (a JSON text, or already a dict) with keys masked."""
    if isinstance(raw, (dict, list)):
        return redact_args(raw)
    if not isinstance(raw, str) or not raw:
        return raw
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return redact_text(raw)
    if not isinstance(parsed, (dict, list)):
        return redact_text(raw)
    cleaned = redact_args(parsed)
    return raw if cleaned == parsed else json.dumps(cleaned, ensure_ascii=False)


def redact_messages_in_place(messages) -> bool:
    """Mask keys in the tool calls of a transcript (assistant ``tool_calls``, ``tool_use``
    parts and the ``_partial_tool_calls`` of an interrupted turn). Returns True when
    something changed. What people typed themselves is left as it is."""
    changed = False
    for message in messages if isinstance(messages, list) else []:
        if not isinstance(message, dict) or message.get("role") != "assistant":
            continue
        for call in message.get("tool_calls") or []:
            fn = call.get("function") if isinstance(call, dict) else None
            if isinstance(fn, dict) and "arguments" in fn:
                cleaned = redact_arguments_json(fn["arguments"])
                if cleaned != fn["arguments"]:
                    fn["arguments"] = cleaned
                    changed = True
        content = message.get("content")
        for part in content if isinstance(content, list) else []:
            if isinstance(part, dict) and part.get("type") == "tool_use" and "input" in part:
                cleaned = redact_args(part["input"])
                if cleaned != part["input"]:
                    part["input"] = cleaned
                    changed = True
        for call in message.get("_partial_tool_calls") or []:
            if isinstance(call, dict) and "args" in call:
                cleaned = redact_args(call["args"])
                if cleaned != call["args"]:
                    call["args"] = cleaned
                    changed = True
    return changed


def redact_tool_call_summaries_in_place(tool_calls) -> bool:
    """Mask keys in the ``args`` of the session's tool call summaries (the settled step cards)."""
    changed = False
    for call in tool_calls if isinstance(tool_calls, list) else []:
        if isinstance(call, dict) and "args" in call:
            cleaned = redact_args(call["args"])
            if cleaned != call["args"]:
                call["args"] = cleaned
                changed = True
    return changed
