"""Limit thread contention within the WebUI process without changing other clients."""

import sys

import pytest

import server


@pytest.mark.parametrize('setting', [None, '', '0', '-1', '999999999', 'NaN', 'garbage', '20'])
def test_unset_or_invalid_interval_leaves_runtime_unchanged(setting, monkeypatch):
    before = sys.getswitchinterval()
    if setting is None:
        monkeypatch.delenv('HERMES_WEBUI_THREAD_SWITCH_US', raising=False)
    else:
        monkeypatch.setenv('HERMES_WEBUI_THREAD_SWITCH_US', setting)
    try:
        server._configure_thread_interval()
        assert sys.getswitchinterval() == before
    finally:
        sys.setswitchinterval(before)


def test_thread_interval_applied_in_microseconds(monkeypatch):
    monkeypatch.setenv('HERMES_WEBUI_THREAD_SWITCH_US', '500')
    before = sys.getswitchinterval()
    try:
        server._configure_thread_interval()
        assert sys.getswitchinterval() == pytest.approx(0.0005)
    finally:
        sys.setswitchinterval(before)
