"""Local Whisper command adapter. The optional user service keeps one model warm."""
import fcntl
import io
import json
import os
import shutil
import socket
import socketserver
import sys
import threading
from pathlib import Path

MAX_RECORDING = 32 * 1024 * 1024
# Above this many seconds batched turbo beats the small warm model on accuracy
# and still finishes well inside the recording's own length on CPU.
LONG_RECORDING = 90
# Outside ~/.cache on purpose: a cache cleanup removed the model once and left
# every recording failing.
MODEL_DIR = Path(sys.prefix).parent / "models"


def socket_path():
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return Path(runtime) / "synthpulse-watch-stt" / "whisper.sock"


def _open_model(name, **options):
    from faster_whisper import WhisperModel

    root = str(MODEL_DIR) if MODEL_DIR.is_dir() else None
    return WhisperModel(name, device="cpu", compute_type="int8", local_files_only=True,
                        download_root=root, **options)


def load_model():
    return _open_model("small", cpu_threads=3, num_workers=2)


def recording_seconds(source):
    """Length from the container, or 0 when unknown (the short route handles it)."""
    try:
        import av

        with av.open(str(source)) as media:
            return (media.duration or 0) / av.time_base
    except Exception:
        return 0


def long_transcript(source):
    """One long recording at a time: two would starve every other service."""
    from faster_whisper import BatchedInferencePipeline

    with (MODEL_DIR.parent / "long-recording.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        model = BatchedInferencePipeline(_open_model("large-v3-turbo", cpu_threads=8))
        segments, _ = model.transcribe(str(source), batch_size=8, beam_size=3)
        return " ".join(s.text.strip() for s in segments).strip()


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
            language = {b"N":"nl", b"A":None}[self.rfile.read(1)]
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
            outgoing.write(b"N" if language == "nl" else b"A")
            shutil.copyfileobj(audio, outgoing)
        conn.shutdown(socket.SHUT_WR)
        with conn.makefile("rb") as incoming:
            response = json.load(incoming)
    if "text" not in response:
        raise ValueError("Audio could not be transcribed")
    return response["text"]


def main(input_path, output_dir):
    source = Path(input_path)
    language = "nl" if source.name.startswith("webui-watch-nl-") else None
    if recording_seconds(source) > LONG_RECORDING:
        text = long_transcript(source)
    else:
        text = warm_transcript(source, language)
    if text is None:
        text = transcript(load_model(), str(source), language)
    (Path(output_dir) / "transcript.txt").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:] == ["--serve"]:
        serve()
    else:
        main(*sys.argv[1:])
