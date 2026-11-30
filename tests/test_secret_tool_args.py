"""A key pasted into the chat never travels in tool call arguments (usability review F27 follow-up).

The arguments a model passes to a tool are shown in the step card, sent in SSE
``tool`` events (and written to the run journal) and stored with the session.
api/secret_args.py masks everything key-shaped at each of those points; these
tests hold that for the SSE event arguments, the stored session (tool calls,
interrupted turns, model context, card summaries) and the terminal payload.
"""
import json
import re
from pathlib import Path

import pytest

from api import secret_args
from api.models import Session
from api.streaming import _session_payload_with_full_messages, _tool_event_args, _truncate_tool_args

# Made-up values in key shapes, built from parts so the source holds no literal key.
PASTED = "sk-" + "proj-" + "Zx9Qw7Er5Ty3Ui1Op" * 2
UI_JS = (Path(__file__).resolve().parents[1] / "static" / "ui.js").read_text(encoding="utf-8")
STREAMING = (Path(__file__).resolve().parents[1] / "api" / "streaming.py").read_text(encoding="utf-8")

MASKED = [
    PASTED,
    "sk-" + "ant-api03-" + "AbCdEf1234567890",
    "sk-" + "or-v1-" + "0123456789abcdef",
    "sk_" + "live_" + "0123456789abcdef",
    "AI" + "za" + "SyD-1234567890abcdefghijklmnop",
    "xo" + "xb-" + "1234-5678-abcdefgh",
    "gh" + "p_" + "ABCDEFGHIJKLMNOPQRSTuvwx1234",
    "gl" + "pat-" + "ABCDEFGHIJ1234567890",
    "AK" + "IA" + "ABCDEFGHIJKLMNOP",
    "ey" + "JhbGciOiJIUzI1NiJ9." + "ey" + "JzdWIiOiIxMjM0NTY3ODkwIn0.c2lnbmF0dXJl",
    "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6",                      # a generated key without a prefix
]
KEPT = [
    "4677ab7db1234567890abcdef1234567890abcd",               # a commit hash
    "3f2b6c1e-8a2d-4f6e-9b1c-0d2e3f4a5b6c",                  # a UUID
    "job_0123456789abcdef0123456789abcdef",                   # an id of the AI routes tool
    "/home/user/projects/webui-ux-1129/static/ui.js",
    "SynthPulseCloudOrganisationDelivery",
    "task-runner and disk-usage",
    "mistral/model-b",
    "Eigen Mistral",
]


@pytest.mark.parametrize("value", MASKED)
def test_key_shapes_are_masked(value):
    text = "Gebruik " + value + " voor de verbinding"
    assert value not in secret_args.redact_text(text)
    assert secret_args.MASK in secret_args.redact_text(text)
    assert secret_args.looks_secret(text)


@pytest.mark.parametrize("value", KEPT)
def test_ids_paths_and_words_stay_readable(value):
    assert secret_args.redact_text(value) == value
    assert not secret_args.looks_secret(value)


def test_bearer_token_keeps_the_scheme():
    assert secret_args.redact_text("Authorization: Bearer abc.def.ghi123456") == "Authorization: Bearer [redacted]"


def test_arguments_keep_their_shape_and_secret_named_fields_are_masked():
    args = {"action": "prepare_connection", "label": "Sleutel " + PASTED, "provider": "mistral",
            "api_key": "short", "max_tokens": 100, "nested": {"note": ["x", PASTED]}, "enabled": True}
    out = secret_args.redact_args(args)
    assert out["action"] == "prepare_connection" and out["provider"] == "mistral"
    assert out["label"] == "Sleutel [redacted]" and out["api_key"] == "[redacted]"
    assert out["max_tokens"] == 100 and out["enabled"] is True and out["nested"]["note"] == ["x", "[redacted]"]
    assert args["label"].endswith(PASTED)                                   # the input itself is not changed


def test_sse_tool_event_arguments_never_carry_the_key():
    # The key sits past the 120-character cut: masking comes first, so not even a part leaks.
    args = {"action": "prepare_connection", "label": "x" * 100 + " " + PASTED, "provider": "mistral"}
    snap = _tool_event_args(args)
    assert snap["action"] == "prepare_connection"
    assert "sk-proj" not in json.dumps(snap) and PASTED[-12:] not in json.dumps(snap)
    # Both tool events of the stream use the masked snapshot, and the previews are masked too.
    assert "return _tool_event_args(args)" in STREAMING
    assert STREAMING.count("'preview': redact_secret_text(preview),") == 2
    assert "'args': redact_tool_args(args) if isinstance(args, dict) else {}," in STREAMING


def test_card_summaries_are_masked():
    assert _truncate_tool_args({"label": "Sleutel " + PASTED}) == {"label": "Sleutel [redacted]"}


def _transcript():
    call = {"id": "call_1", "type": "function",
            "function": {"name": "ai_routes", "arguments": json.dumps({"action": "prepare_connection", "label": "Sleutel " + PASTED})}}
    return [
        {"role": "user", "content": "Gebruik deze sleutel: " + PASTED},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "tu_1", "name": "ai_routes",
                                           "input": {"action": "prepare_connection", "label": PASTED}}], "tool_calls": [call]},
        {"role": "tool", "tool_call_id": "call_1", "content": json.dumps({"ok": False, "error": "secret_refused"})},
        {"role": "assistant", "content": "", "_partial": True,
         "_partial_tool_calls": [{"name": "ai_routes", "args": {"label": PASTED}, "done": False}]},
    ]


def _tool_parts(data):
    """Everything of a stored session that a step card is built from (not what the person typed)."""
    out = [data.get("tool_calls")]
    for key in ("messages", "context_messages"):
        out += [m for m in data.get(key) or [] if isinstance(m, dict) and m.get("role") in ("assistant", "tool")]
    return json.dumps(out, ensure_ascii=False)


def test_the_stored_session_never_holds_the_key_in_a_tool_call():
    session = Session(session_id="secretargs1", title="Sleutel", messages=_transcript())
    session.context_messages = _transcript()
    session.tool_calls = [{"name": "ai_routes", "tid": "call_1", "args": {"action": "prepare_connection", "label": "Sleutel " + PASTED}}]
    try:
        session.save()
        stored = json.loads(session.path.read_text(encoding="utf-8"))
        parts = _tool_parts(stored)
        assert PASTED not in parts and "[redacted]" in parts
        assert json.loads(stored["messages"][1]["tool_calls"][0]["function"]["arguments"]) == {
            "action": "prepare_connection", "label": "Sleutel [redacted]"}
        assert stored["messages"][1]["content"][0]["input"]["label"] == "[redacted]"
        assert stored["messages"][3]["_partial_tool_calls"][0]["args"]["label"] == "[redacted]"
        assert stored["tool_calls"][0]["args"]["label"] == "Sleutel [redacted]"
        # What the person typed is stored as typed; only tool calls are masked.
        assert stored["messages"][0]["content"].endswith(PASTED)
    finally:
        session.path.unlink(missing_ok=True)


def test_the_terminal_payload_masks_tool_calls_even_before_a_save():
    session = Session(session_id="secretargs2", title="Sleutel", messages=_transcript())
    tool_calls = [{"name": "ai_routes", "args": {"label": "Sleutel " + PASTED}}]
    payload = _session_payload_with_full_messages(session, tool_calls=tool_calls)
    assert PASTED not in _tool_parts(payload)


def test_the_step_card_masks_bare_keys_and_names_the_step_for_customers():
    redactor = UI_JS[UI_JS.index("function _redactToolTargetLabel"):UI_JS.index("function _shortToolLabel")]
    assert "sk-(?:ant-|or-|proj-|svcacct-|admin-)?" in redactor and "glpat-" in redactor and "_spHighEntropyToken" in redactor
    # Both card renderers pass their arguments through the viewer rule.
    assert UI_JS.count("_toolArgRowsForViewer(tc,Object.entries(") == 2
    rows = UI_JS[UI_JS.index("function _toolArgRowsForViewer"):]
    assert "spIsCustomerRole()" in rows[:400] and "tool_action_" in rows[:1200]
    assert re.search(r"function yoloHiddenForRole\(\)\{ return spIsCustomerRole\(\); \}", UI_JS)
