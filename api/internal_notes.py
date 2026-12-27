"""Recognize Hermes control rows without changing the model's durable history."""

# agent/turn_stop_gates.py::_late_lsp_verdicts deliberately appends a durable
# user-role row after an interim answer. It has no synthetic scaffolding flag.
_LSP_PREFIX = (
    "[System note: the language server reported problems in files you edited this turn, after "
    "those tool results had returned. Fix them if they are real, then give your final answer.]\n\n"
    "LSP diagnostics introduced by your earlier edit of "
)
_LSP_SUFFIX = " (the language server answered after that tool result returned):\n"


def is_late_lsp_note(history, index: int) -> bool:
    """Require the actual stop-gate pair, not just text someone could paste."""
    row = history[index]
    if not index or not isinstance(row, dict) or row.get("role") != "user":
        return False
    text = row.get("content")
    if not isinstance(text, str) or not text.startswith(_LSP_PREFIX):
        return False
    if row.get("author_email") or row.get("attachments") or row.get("_source") or "api_content" in row:
        return False
    previous = history[index - 1]
    return (
        isinstance(previous, dict)
        and previous.get("role") == "assistant"
        and previous.get("finish_reason") == "verification_required"
        and _LSP_SUFFIX in text
    )


def messages_for_client(messages):
    """Hide diagnostic bytes while preserving indices for edits and tool anchors."""
    if not isinstance(messages, list):
        return messages
    result = messages
    for i in range(len(messages)):
        if not is_late_lsp_note(messages, i):
            continue
        if result is messages:
            result = messages.copy()
        # A fresh placeholder also excludes the original _db_row_snapshot.
        result[i] = {"role": "system", "content": "", "_source": "late_lsp"}
    return result
