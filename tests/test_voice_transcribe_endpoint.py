import io
import json
import sys
import types

import api.upload as upload
from api.upload import (
    _stt_provider_capability_from_module,
    handle_transcribe,
    handle_transcribe_capability,
)


def _multipart_body(fields=None, files=None, boundary=b"voiceboundary"):
    fields = fields or {}
    files = files or {}
    body = b""
    for name, value in fields.items():
        body += b"--" + boundary + b"\r\n"
        body += f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode()
        body += str(value).encode() + b"\r\n"
    for name, (filename, data, content_type) in files.items():
        body += b"--" + boundary + b"\r\n"
        body += (
            f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
            f'Content-Type: {content_type}\r\n\r\n'
        ).encode()
        body += data + b"\r\n"
    body += b"--" + boundary + b"--\r\n"
    return body, f"multipart/form-data; boundary={boundary.decode()}"


class _FakeHandler:
    def __init__(self, body: bytes, content_type: str):
        self.rfile = io.BytesIO(body)
        self.wfile = io.BytesIO()
        self.headers = {
            "Content-Type": content_type,
            "Content-Length": str(len(body)),
        }
        self.status = None
        self.sent_headers = {}

    def send_response(self, status):
        self.status = status

    def send_header(self, key, value):
        self.sent_headers[key] = value

    def end_headers(self):
        pass

    def payload(self):
        return json.loads(self.wfile.getvalue().decode("utf-8"))


def _install_fake_transcription_tools(monkeypatch, fake_mod):
    monkeypatch.setitem(sys.modules, "tools.transcription_tools", fake_mod)
    tools_pkg = sys.modules.get("tools")
    if tools_pkg is not None:
        monkeypatch.setattr(tools_pkg, "transcription_tools", fake_mod, raising=False)


def test_handle_transcribe_requires_file_field():
    body, content_type = _multipart_body(fields={"note": "missing file"})
    handler = _FakeHandler(body, content_type)
    handle_transcribe(handler)
    assert handler.status == 400
    assert handler.payload()["error"] == "No file field in request"


def test_handle_transcribe_returns_transcript(monkeypatch):
    fake_mod = types.ModuleType("tools.transcription_tools")
    fake_mod.transcribe_audio = lambda path: {"success": True, "transcript": "hello from audio"}
    _install_fake_transcription_tools(monkeypatch, fake_mod)

    body, content_type = _multipart_body(
        files={"file": ("voice.webm", b"RIFFfakeaudio", "audio/webm")}
    )
    handler = _FakeHandler(body, content_type)
    handle_transcribe(handler)

    assert handler.status == 200
    assert handler.payload() == {"ok": True, "transcript": "hello from audio"}


def test_handle_transcribe_surfaces_provider_error(monkeypatch):
    fake_mod = types.ModuleType("tools.transcription_tools")
    fake_mod.transcribe_audio = lambda path: {"success": False, "error": "STT not configured"}
    _install_fake_transcription_tools(monkeypatch, fake_mod)

    body, content_type = _multipart_body(
        files={"file": ("voice.webm", b"RIFFfakeaudio", "audio/webm")}
    )
    handler = _FakeHandler(body, content_type)
    handle_transcribe(handler)

    assert handler.status == 503
    assert handler.payload()["error"] == "STT not configured"


def test_handle_transcribe_capability_reports_unavailable_without_provider(monkeypatch):
    monkeypatch.setattr(upload, "_stt_provider_capability", lambda: (False, "none"))

    handler = _FakeHandler(b"", "")
    handle_transcribe_capability(handler)

    assert handler.status == 200
    assert handler.payload()["ok"] is True
    assert handler.payload()["available"] is False

def test_handle_transcribe_capability_reports_available_provider(monkeypatch):
    monkeypatch.setattr(upload, "_stt_provider_capability", lambda: (True, "openai"))

    handler = _FakeHandler(b"", "")
    handle_transcribe_capability(handler)

    assert handler.status == 200
    assert handler.payload()["ok"] is True
    assert handler.payload()["available"] is True
    assert handler.payload()["provider"] == "openai"

def test_handle_transcribe_capability_requires_ffmpeg_for_local_command_webm(monkeypatch):
    fake_mod = types.ModuleType("tools.transcription_tools")
    fake_mod.__dict__.update(
        {
            "_load_stt_config": lambda: {"provider": "local_command"},
            "is_stt_enabled": lambda cfg=None: True,
            "_HAS_FASTER_WHISPER": False,
            "_HAS_OPENAI": False,
            "_HAS_MISTRAL": False,
            "_has_local_command": lambda: True,
            "_find_ffmpeg_binary": lambda: None,
        }
    )
    available, provider = _stt_provider_capability_from_module(fake_mod)

    assert available is False
    assert provider == "local_command"


def test_handle_transcribe_capability_reports_actual_local_command_fallback(monkeypatch):
    fake_mod = types.ModuleType("tools.transcription_tools")
    fake_mod.__dict__.update(
        {
            "_load_stt_config": lambda: {"provider": "local"},
            "is_stt_enabled": lambda cfg=None: True,
            "_HAS_FASTER_WHISPER": False,
            "_HAS_OPENAI": False,
            "_HAS_MISTRAL": False,
            "_has_local_command": lambda: True,
            "_find_ffmpeg_binary": lambda: "/usr/bin/ffmpeg",
        }
    )
    available, provider = _stt_provider_capability_from_module(fake_mod)

    assert available is True
    assert provider == "local_command"


def test_handle_transcribe_capability_reports_named_command_provider(monkeypatch):
    stt_config = {
        "provider": "elevenlabs-gemini",
        "providers": {
            "elevenlabs-gemini": {
                "type": "command",
                "command": "/home/user/.hermes/scripts/hermes-elevenlabs-stt.sh {input}",
            }
        },
    }
    fake_mod = types.ModuleType("tools.transcription_tools")
    fake_mod.__dict__.update(
        {
            "_load_stt_config": lambda: stt_config,
            "is_stt_enabled": lambda cfg=None: True,
            "_HAS_FASTER_WHISPER": False,
            "_HAS_OPENAI": False,
            "_HAS_MISTRAL": False,
            "_resolve_command_stt_provider_config": lambda provider, cfg: cfg["providers"].get(provider),
        }
    )

    available, provider = _stt_provider_capability_from_module(fake_mod)

    assert available is True
    assert provider == "elevenlabs-gemini"


def test_watch_locale_survives_local_audio_conversion(monkeypatch):
    from pathlib import Path
    names = []
    fake_mod = types.ModuleType("tools.transcription_tools")
    def transcribe(path):
        names.append(Path(path).name)
        return {"success":True, "transcript":"test"}
    fake_mod.transcribe_audio = transcribe
    _install_fake_transcription_tools(monkeypatch, fake_mod)
    for fields in ({"surface":"watch"}, {}):
        data, content_type = _multipart_body(fields=fields, files={"file":("webui-watch-nl-fake.webm", b"audio", "audio/webm")})
        handler = _FakeHandler(data, content_type)
        handle_transcribe(handler)
        assert handler.status == 200
    assert names[0].startswith("webui-watch-nl-")
    assert names[1].startswith("webui-stt-")


def test_watch_pcm_fragments_reach_local_recognizer_as_one_wav(monkeypatch):
    import wave
    import api.ownership
    owner = ['michael@example.test']
    monkeypatch.setattr(api.ownership, 'request_owner_email', lambda handler: owner[0])
    monkeypatch.setattr(upload, '_get_active_profile_name', lambda: 'watch-test')
    module = types.ModuleType('tools.transcription_tools')
    def transcribe(filename):
        with wave.open(filename, 'rb') as recording:
            assert recording.getparams()[:3] == (1, 2, 16000)
            assert recording.readframes(8) == b'\x01\x00\x02\x00'
        return {'success': True, 'transcript': 'test'}
    module.transcribe_audio = transcribe
    _install_fake_transcription_tools(monkeypatch, module)
    def post(action, index, audio=None):
        fields = dict(surface='watch', clip='d' * 32, audio_action=action, index=index)
        files = {'file': ('spraak.pcm', audio, 'audio/pcm')} if audio else {}
        body, ct = _multipart_body(fields, files)
        handler = _FakeHandler(body, ct)
        handle_transcribe(handler)
        return handler
    assert post('append', 0, bytes([1, 0])).status == 200
    owner[0] = 'other@example.test'
    assert post('finish', 1).status == 400
    owner[0] = 'michael@example.test'
    assert post('append', 1, bytes([2, 0])).status == 200
    assert post('finish', 2).payload()['transcript'] == 'test'
    assert post('finish', 2).status == 400


def test_watch_file_uses_cloud_result_including_silence_or_local_fallback(monkeypatch):
    from api import watch_speech
    fake = types.SimpleNamespace(transcribe_audio=lambda p: {"success": True, "transcript": "lokaal"})
    _install_fake_transcription_tools(monkeypatch, fake)
    body, content_type = _multipart_body(fields={"surface": "watch"},
        files={"file": ("audio.wav", b"RIFFfakeaudio", "audio/wav")})
    for received, expected in (("cloud", "cloud"), ("", ""), (None, "lokaal")):
        monkeypatch.setattr(watch_speech, "transcribe", lambda *args: received)
        handler = _FakeHandler(body, content_type)
        handle_transcribe(handler)
        assert handler.status == 200
        assert handler.payload()["transcript"] == expected


def test_dictation_language_reaches_the_local_recognizer(monkeypatch):
    from pathlib import Path
    names = []
    fake_mod = types.ModuleType("tools.transcription_tools")
    def transcribe(path):
        names.append(Path(path).name)
        return {"success": True, "transcript": "test"}
    fake_mod.transcribe_audio = transcribe
    _install_fake_transcription_tools(monkeypatch, fake_mod)
    for fields in ({"language": "nl"}, {"language": "en"}, {"language": "../x"}, {"surface": "watch", "language": "en"}):
        data, content_type = _multipart_body(fields=fields, files={"file": ("voice-input.webm", b"audio", "audio/webm")})
        handler = _FakeHandler(data, content_type)
        handle_transcribe(handler)
        assert handler.status == 200
    assert names[0].startswith("webui-stt-nl-")
    assert names[1].startswith("webui-stt-en-")
    assert names[2].startswith("webui-stt-") and not names[2].startswith("webui-stt-x")
    assert names[3].startswith("webui-watch-nl-")


def test_dictation_language_passed_to_engine_that_accepts_it(monkeypatch):
    seen = []
    fake_mod = types.ModuleType("tools.transcription_tools")
    def transcribe(path, language=None):
        seen.append(language)
        return {"success": True, "transcript": "test"}
    fake_mod.transcribe_audio = transcribe
    _install_fake_transcription_tools(monkeypatch, fake_mod)
    data, content_type = _multipart_body(fields={"language": "de"}, files={"file": ("voice-input.webm", b"audio", "audio/webm")})
    handler = _FakeHandler(data, content_type)
    handle_transcribe(handler)
    assert handler.status == 200
    assert seen == ["de"]


def test_desktop_dictation_sends_ui_language():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "static" / "boot.js").read_text(encoding="utf-8")
    start = src.index("async function _transcribeBlob(")
    body = src[start:start + 800]
    assert "form.append('language',_dictationLanguage());" in body
    helper = src[src.index("function _dictationLanguage()"):start]
    assert "_localeCode" in helper and "'nl'" in helper
