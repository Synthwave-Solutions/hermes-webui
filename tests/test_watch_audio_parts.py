import pytest
from api import watch_audio


def test_partial_recording_is_ordered_and_scoped():
    clips = watch_audio.Recordings()
    key = ('owner', 'a' * 32)
    clips.append(key, 0, b'header', '.webm')
    with pytest.raises(ValueError):
        clips.append(key, 2, b'missing', '.webm')
    with pytest.raises(ValueError):
        clips.read(('other', key[1]), 1, final=True)
    clips.append(key, 1, b'voice', '.webm')
    assert clips.read(key, 2, final=False) == (b'headervoice', '.webm')
    assert clips.read(key, 2, final=True) == (b'headervoice', '.webm')
    with pytest.raises(ValueError):
        clips.read(key, 2, final=True)


def test_expired_and_cancelled_audio_is_released(monkeypatch):
    now = [5]
    monkeypatch.setattr(watch_audio.time, 'monotonic', lambda: now[0])
    clips = watch_audio.Recordings()
    key = ('owner', 'a' * 32)
    clips.append(key, 0, b'one', '.webm')
    now[0] += 180
    with pytest.raises(ValueError):
        clips.read(key, 1, final=False)
    clips.append(key, 0, b'two', '.webm')
    clips.cancel(key)
    with pytest.raises(ValueError):
        clips.read(key, 1, final=False)
