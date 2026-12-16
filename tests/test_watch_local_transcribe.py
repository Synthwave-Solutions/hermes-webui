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
        english = root / "webui-stt-en-03.wav"
        watch.write_bytes(b"first")
        ordinary.write_bytes(b"second")
        english.write_bytes(b"third")
        stt.main(watch, root)
        assert (root / "transcript.txt").read_text() == "nl first"
        with socketserver.UnixStreamServer(str(address), stt.RecordingHandler) as server:
            server.model = Model()
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                monkeypatch.setattr(stt, "load_model", lambda: pytest.fail("Reloaded the warm model"))
                for audio, expected in [(watch, "nl first"), (ordinary, "auto second"), (english, "en third")]:
                    stt.main(audio, root)
                    assert (root / "transcript.txt").read_text() == expected
            finally:
                server.shutdown()
                worker.join()


def test_language_from_name():
    assert stt.language_from_name("webui-watch-nl-abc.wav") == "nl"
    assert stt.language_from_name("webui-stt-nl-abc.wav") == "nl"
    assert stt.language_from_name("webui-stt-en-abc.wav") == "en"
    assert stt.language_from_name("webui-stt-abc.wav") is None
    assert stt.language_from_name("webui-stt-NL-abc.wav") is None
