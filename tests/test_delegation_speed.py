"""Delegated work starts with the requesting chat's context and a bounded effort."""
from types import SimpleNamespace

from api import bot_specialists
from api.streaming import _cap_reasoning_effort


def _parent(messages):
    return SimpleNamespace(messages=messages)


def test_context_pack_carries_recent_turns_and_findings():
    parent = _parent([
        {'role': 'user', 'content': 'old question'},
        {'role': 'assistant', 'content': 'old answer'},
        {'role': 'user', 'content': 'Read the Huntress mail for VONK'},
        {'role': 'tool', 'tool_name': 'terminal', 'content': 'thread 1a22 from fitsecure'},
        {'role': 'tool', 'tool_name': 'delegate_to_bot', 'content': '{"status": "queued"}'},
        {'role': 'assistant', 'content': 'The Executive Assistant Bot is on it.'},
    ])
    pack = bot_specialists._parent_context_pack(parent)
    assert 'Read the Huntress mail for VONK' in pack
    assert 'thread 1a22 from fitsecure' in pack
    assert 'queued' not in pack
    assert pack.startswith('Context from the requesting conversation')


def test_context_pack_is_bounded_and_skips_reports():
    parent = _parent([{'role': 'user', 'content': 'x' * 50000},
                      {'role': 'user', 'content': '[ASYNC DELEGATION COMPLETE — 1] secret report'}]
                     + [{'role': 'tool', 'tool_name': 't', 'content': 'y' * 5000} for _ in range(20)])
    pack = bot_specialists._parent_context_pack(parent)
    assert 'secret report' not in pack
    assert len(pack) < bot_specialists._CONTEXT_PACK_CHARS + 400


def test_context_pack_empty_conversation():
    assert bot_specialists._parent_context_pack(_parent([])) == ''


def test_reasoning_cap():
    assert _cap_reasoning_effort('max', 'medium') == 'medium'
    assert _cap_reasoning_effort('xhigh', 'medium') == 'medium'
    assert _cap_reasoning_effort('low', 'medium') == 'low'
    assert _cap_reasoning_effort('', 'medium') == 'medium'
    assert _cap_reasoning_effort(None, 'medium') == 'medium'
