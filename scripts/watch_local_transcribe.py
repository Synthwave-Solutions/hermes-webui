"""Local Whisper command adapter. The optional user service keeps one model warm."""
import io
import json
import os
import re
import shutil
import socket
import socketserver
import sys
import threading
from pathlib import Path

MAX_RECORDING = 32 * 1024 * 1024


def socket_path():
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return Path(runtime) / "synthpulse-watch-stt" / "whisper.sock"


def load_model():
    from faster_whisper import WhisperModel

    return WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=3, num_workers=2,
                        local_files_only=True)


def transcript(model, source, language):
    options = {}
    if language == "nl":
        options = {"vad_filter": True, "vad_parameters": {
            "threshold": 0.35, "min_speech_duration_ms": 100, "min_silence_duration_ms": 350, "speech_pad_ms": 220}}
    segments, _ = model.transcribe(source, language=language, beam_size=3, **options)
    return " ".join(s.text.strip() for s in segments).strip()


class RecordingHandler(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(30)
        try:
            mode = self.rfile.read(1)
            if mode == b"L":
                language = self.rfile.read(2).decode("ascii")
                if not re.fullmatch(r"[a-z]{2}", language):
                    raise ValueError("Invalid language")
            else:
                language = {b"N":"nl", b"A":None}[mode]
            audio = self.rfile.read(MAX_RECORDING + 1)
            if not 0 < len(audio) <= MAX_RECORDING:
                raise ValueError("Invalid recording size")
            result = {"text": transcript(self.server.model, io.BytesIO(audio), language)}
        except Exception:
            result = {"error": "Audio could not be transcribed"}
        try:
            self.wfile.write(json.dumps(result).encode())
        except OSError:
            pass  # The caller closed its recording.


class RecordingServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    """An in-flight provisional transcript leaves a worker available for the final recording."""
    daemon_threads = True

    def __init__(self, *args):
        self.workers = threading.BoundedSemaphore(2)
        super().__init__(*args)

    def process_request(self, request, address):
        self.workers.acquire()
        try:
            super().process_request(request, address)
        except BaseException:
            self.workers.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.workers.release()


def serve():
    # systemd creates a private runtime directory for the service user.
    addr = socket_path()
    with RecordingServer(str(addr), RecordingHandler) as server:
        addr.chmod(0o600)
        server.model = load_model()
        server.serve_forever()


def warm_transcript(source, language):
    if source.stat().st_size > MAX_RECORDING:
        return None
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(240)
        try:
            conn.connect(str(socket_path()))
        except (FileNotFoundError, ConnectionRefusedError):
            return None
        with source.open("rb") as audio, conn.makefile("wb") as outgoing:
            if language == "nl":
                outgoing.write(b"N")
            elif language:
                outgoing.write(b"L" + language.encode("ascii"))
            else:
                outgoing.write(b"A")
            shutil.copyfileobj(audio, outgoing)
        conn.shutdown(socket.SHUT_WR)
        with conn.makefile("rb") as incoming:
            response = json.load(incoming)
    if "text" not in response:
        if language not in (None, "nl"):
            return None  # A warm service from before language hints: load the model here.
        raise ValueError("Audio could not be transcribed")
    return response["text"]


def language_from_name(name):
    """The language hint the WebUI put in the recording's file name.

    webui-watch-nl-* is the watch (always Dutch); webui-stt-<xx>-* is desktop
    dictation in the user's UI language; anything else is auto-detected.
    """
    if name.startswith("webui-watch-nl-"):
        return "nl"
    match = re.match(r"webui-stt-([a-z]{2})-", name)
    return match.group(1) if match else None


def main(input_path, output_dir):
    source = Path(input_path)
    language = language_from_name(source.name)
    text = warm_transcript(source, language)
    if text is None:
        text = transcript(load_model(), str(source), language)
    (Path(output_dir) / "transcript.txt").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:] == ["--serve"]:
        serve()
    else:
        main(*sys.argv[1:])
