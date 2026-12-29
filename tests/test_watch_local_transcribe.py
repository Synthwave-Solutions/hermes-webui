"""The command adapter isolates each recording and keeps automatic language off-watch."""
import socket
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import watch_local_transcribe as stt


@pytest.mark.skipif(not hasattr(socket, "AF_UNIX"), reason="The optional service uses Unix sockets")
def test_warm_and_standalone_transcripts(monkeypatch, allow_outbound_network):
    # The global connect guard also intercepts AF_UNIX. This test only connects
    # to the socket inside its private temporary directory.
    import socketserver

    class Model:
        def transcribe(self, source, *, language, beam_size, **options):
            assert bool(options.get("vad_filter")) == (language == "nl")
            assert beam_size == 3
            data = source.read() if hasattr(source, "read") else Path(source).read_bytes()
            return [SimpleNamespace(text=(language or "auto") + " " + data.decode())], None

    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        address = root / "stt.sock"
        monkeypatch.setattr(stt, "socket_path", lambda: address)
        monkeypatch.setattr(stt, "load_model", Model)
        watch = root / "webui-watch-nl-01.wav"
        ordinary = root / "webui-stt-02.wav"
        watch.write_bytes(b"first")
        ordinary.write_bytes(b"second")
        stt.main(watch, root)
        assert (root / "transcript.txt").read_text() == "nl first"
        with socketserver.UnixStreamServer(str(address), stt.RecordingHandler) as server:
            server.model = Model()
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                monkeypatch.setattr(stt, "load_model", lambda: pytest.fail("Reloaded the warm model"))
                for audio, expected in [(watch, "nl first"), (ordinary, "auto second")]:
                    stt.main(audio, root)
                    assert (root / "transcript.txt").read_text() == expected
            finally:
                server.shutdown()
                worker.join()


@pytest.mark.parametrize("seconds, expected", [(0, "short"), (90, "short"), (91, "long")])
def test_only_long_recordings_leave_the_warm_model(monkeypatch, tmp_path, seconds, expected):
    monkeypatch.setattr(stt, "recording_seconds", lambda source: seconds)
    monkeypatch.setattr(stt, "warm_transcript", lambda source, language: "short")
    monkeypatch.setattr(stt, "long_transcript", lambda source: "long")
    stt.main(tmp_path / "recording.ogg", tmp_path)
    assert (tmp_path / "transcript.txt").read_text() == expected


def test_unreadable_recording_uses_the_short_route(tmp_path):
    broken = tmp_path / "broken.ogg"
    broken.write_bytes(b"not audio")
    assert stt.recording_seconds(broken) == 0
