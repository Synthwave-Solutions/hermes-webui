"""Spoken phone questions: POST /api/phone/ask-audio (offline; real ffprobe, fake recognizer)."""
import io
import shutil
import subprocess
from urllib.parse import urlparse

import pytest

import api.auth as auth
import api.device_token as dt
from tests.test_device_token import TAILNET_IP, _H, env, facade  # noqa: F401  (fixtures)

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
                                reason="ffmpeg/ffprobe not installed")


def _audio(tmp_path, name, seconds=2.0, args=()):
    out = tmp_path / name
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
                    *args, str(out)], check=True)
    return out.read_bytes()


@pytest.fixture(scope="module")
def clips(tmp_path_factory):
    d = tmp_path_factory.mktemp("clips")
    return {
        "m4a": _audio(d, "a.m4a", args=("-c:a", "aac")),
        "opus": _audio(d, "a.ogg", args=("-c:a", "libopus")),
        "long": _audio(d, "long.m4a", seconds=65, args=("-c:a", "aac", "-b:a", "16k")),
    }


@pytest.fixture
def heard(monkeypatch):
    seen = {}

    def fake(path):
        seen["path"] = path
        return seen.get("text", "Wat staat er morgen in mijn agenda?"), ""

    monkeypatch.setattr(dt, "_transcribe", fake)
    return seen


def _post(f, data, ctype="audio/mp4", query="", token=None, xff=TAILNET_IP):
    path = dt.AUDIO_PATH + (("?" + query) if query else "")
    headers = {"Authorization": "Bearer " + (token or f.token), "Content-Type": ctype,
               "X-Forwarded-For": xff}
    h = _H("POST", path, headers)
    h.headers["Content-Length"] = str(len(data))
    h.rfile = io.BytesIO(data)
    ok = auth.check_auth(h, urlparse(path))
    if ok:
        dt.handle_ask_audio(h, urlparse(path))
    return h


def test_m4a_is_transcribed_in_dutch_and_starts_run(facade, heard, clips):
    h = _post(facade, clips["m4a"])
    out = h.json()
    assert h.status == 200, out
    assert out["state"] == "running" and out["run_id"] and out["transcript"] == "Wat staat er morgen in mijn agenda?"
    assert facade.calls[-1] == {"session_id": out["session_id"], "message": out["transcript"], "surface": "watch"}
    # language hint for the local recognizer
    assert heard["path"].rsplit("/", 1)[1].startswith("webui-watch-nl-")
    # status and current carry what was heard
    tid = facade.token[len(dt.TOKEN_PREFIX):].split("_", 1)[0]
    run = dt._load()["tokens"][tid]["runs"][out["run_id"]]
    assert run["heard"] == out["transcript"]


def test_current_and_status_show_heard(facade, heard, clips):
    out = _post(facade, clips["opus"], "audio/ogg").json()
    h = _H("GET", dt.CURRENT_PATH, {"Authorization": "Bearer " + facade.token, "X-Forwarded-For": TAILNET_IP})
    assert auth.check_auth(h, urlparse(dt.CURRENT_PATH))
    dt.handle_current(h)
    cur = h.json()
    assert cur["state"] == "running" and cur["heard"] == out["transcript"]


def test_multipart_and_new_session(facade, heard, clips):
    first = _post(facade, clips["m4a"]).json()
    facade.streams.discard(first["run_id"])
    boundary = "XyZ"
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"new\"\r\n\r\ntrue\r\n"
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"q.m4a\"\r\n"
            f"Content-Type: audio/mp4\r\n\r\n").encode() + clips["m4a"] + f"\r\n--{boundary}--\r\n".encode()
    h = _post(facade, body, f"multipart/form-data; boundary={boundary}")
    assert h.status == 200, h.json()
    assert h.json()["session_id"] != first["session_id"]


def test_busy_is_409_before_transcribing(facade, heard, clips):
    assert _post(facade, clips["m4a"]).status == 200
    heard.clear()
    h = _post(facade, clips["m4a"])
    assert h.status == 409 and h.json()["error"].startswith("busy")
    assert "path" not in heard  # recognizer never ran


def test_too_long_audio_rejected(facade, heard, clips):
    h = _post(facade, clips["long"])
    assert h.status == 413 and "60" in h.json()["error"]
    assert "path" not in heard


def test_not_audio_rejected(facade, heard, tmp_path):
    assert _post(facade, b"this is not audio at all" * 10).status == 415
    video = tmp_path / "v.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=32x32:d=1",
                    "-f", "lavfi", "-i", "sine=duration=1", "-shortest", str(video)], check=True)
    assert _post(facade, video.read_bytes()).status == 415


def test_oversize_and_empty_body(facade, heard):
    h = _H("POST", dt.AUDIO_PATH, {"Authorization": "Bearer " + facade.token, "X-Forwarded-For": TAILNET_IP,
                                   "Content-Type": "audio/mp4"})
    h.headers["Content-Length"] = str(dt.MAX_AUDIO_BYTES + 1)
    assert auth.check_auth(h, urlparse(dt.AUDIO_PATH))
    dt.handle_ask_audio(h, urlparse(dt.AUDIO_PATH))
    assert h.status == 413
    assert _post(facade, b"").status == 411


def test_no_speech_is_422_and_no_run(facade, heard, clips):
    heard["text"] = ""
    h = _post(facade, clips["m4a"])
    assert h.status == 422 and h.json()["transcript"] == ""
    assert facade.calls == []


def test_recognizer_failure_is_503(facade, monkeypatch, clips):
    monkeypatch.setattr(dt, "_transcribe", lambda p: (None, "transcription failed"))
    assert _post(facade, clips["m4a"]).status == 503
    assert facade.calls == []


def test_tailnet_and_token_rules_apply(facade, heard, clips):
    assert _post(facade, clips["m4a"], xff="8.8.8.8").status == 403
    assert _post(facade, clips["m4a"], token="hdt_00000000_nope").status == 401
    assert facade.calls == []
