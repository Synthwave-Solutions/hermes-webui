"""Regression checks for shared WebUI stalls during busy streams."""

from types import SimpleNamespace

import pytest

from api import metering, streaming


def test_repeated_meter_samples_do_not_grow_history(monkeypatch):
    clock = SimpleNamespace(now=1.0)
    monkeypatch.setattr(metering, 'time', SimpleNamespace(monotonic=lambda: clock.now))
    meter = metering.GlobalMeter()
    meter.begin_session('live')
    meter.record_token('live', 1)
    clock.now += 1
    meter.record_token('live', 42)
    for _ in range(500):
        stats = meter.get_stats()
        clock.now += 0.01
    assert (stats['high'], stats['low']) == (42, 42)
    # A newer equal sample supersedes the older one for both extremes.
    assert sum(len(queue) for queue in meter._readings) == 2


def test_meter_extremes_expire_independently_at_one_hour(monkeypatch):
    clock = SimpleNamespace(now=1.0)
    monkeypatch.setattr(metering, 'time', SimpleNamespace(monotonic=lambda: clock.now))
    meter = metering.GlobalMeter()

    def sample(ts, tokens, period=1):
        clock.now = ts - period
        meter.begin_session('live')
        meter.record_token('live', 1)
        clock.now = ts
        meter.record_token('live', tokens)
        meter.get_stats()
        meter.end_session('live', tokens)

    sample(10, 30)
    sample(15, 2)
    sample(20, 12)
    sample(25, 12)
    sample(30, 1, 2)  # Below the 1 TPS cutoff.
    for ts, high, low in [(3609, 30, 2), (3610, 12, 2), (3615, 12, 12),
                          (3620, 12, 12), (3625, None, None)]:
        clock.now = ts
        stats = meter.get_stats()
        assert (stats['high'], stats['low']) == (high, low)


@pytest.mark.parametrize('text,suffix,window,expected', [
    ('rest \n W\u00a0O R\tD  ', 'W OR D', 4096, ('rest', True)),
    ('a b c', 'bc', 4, ('a', True)),
    ('one\ntwo', 'one', 4096, ('one\ntwo', False)),
    ('a       b', 'ab', 2, ('a       b', False)),
    ('', 'word', 10, ('', False)),
    (' \t', ' ', 1, (' \t', False)),
    ('word', 'otherword', 10, ('word', False)),
    ('🐈 好', '🐈好', 10, ('', True)),
])
def test_echo_suffix_preserves_boundaries(text, suffix, window, expected):
    assert streaming._strip_compact_echo_suffix(text, suffix, search_window=window) == expected


def test_echo_miss_does_not_normalize_every_suffix(monkeypatch):
    original = streaming._compact_for_echo_compare
    chars = 0

    def counted(text):
        nonlocal chars
        chars += len(text)
        return original(text)

    monkeypatch.setattr(streaming, '_compact_for_echo_compare', counted)
    text = 'word ' * 850
    assert streaming._strip_compact_echo_suffix(text, 'unrelated') == (text, False)
    assert chars <= 2 * len(text)
