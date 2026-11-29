"""Dutch watch turn instructions and the optional local Dutch voice."""
import os
import re
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore

from api.helpers import bad

WATCH_INSTRUCTIONS = (
    "De gebruiker werkt vanaf een smartwatch. Voer de opdracht zelfstandig uit met de beschikbare "
    "tools en binnen de bestaande rechten. Maak redelijke, omkeerbare keuzes, controleer het resultaat "
    "en vraag alleen om een noodzakelijke beslissing of verplichte goedkeuring. Geef na afloop het "
    "resultaat eerst, in natuurlijk Nederlands, meestal één tot drie korte zinnen. Schrijf voor een klein "
    "scherm en om hardop voor te lezen. Benoem eerlijk wat nog openstaat. Geef uitgebreide details "
    "alleen op verzoek of als ze voor de opdracht zelf nodig zijn."
)
_slots = BoundedSemaphore(2)
_WATCH_BROWSER = re.compile(r"Galaxy[ -]?Watch|Wear[ -]?OS|SM-(?:L3|R9)\d{2}|\bWatch\b.*SamsungBrowser", re.I)


def watch_page(path, query, user_agent):
    if path.rstrip("/") == "/watch":
        return True
    choice = query.get("watch")
    if choice is not None:
        return choice == ["1"]
    return bool(_WATCH_BROWSER.search(user_agent or ""))


def watch_base(path):
    # Resolve relative to the browser's mount point, including slash-terminated session links.
    if path.startswith("/session/"):
        return "../../" if path.endswith("/") else "../"
    return "../" if path == "/watch/" else "./"


def dutch_audio(handler, text):
    """Run only after the ordinary authenticated TTS route and its gateway policy checks."""
    folder = Path(os.getenv("HERMES_WEBUI_WATCH_VOICE_DIR") or
                  Path.home() / ".local/share/hermes-webui/watch-voice")
    binary = folder / "venv/bin/piper"
    model = folder / "nl_NL-pim-medium.onnx"
    if len(text) > 1600:
        return bad(handler, "Watch speech accepts up to 1600 characters per part", 400)
    if not _slots.acquire(blocking=False):
        return bad(handler, "Dutch voice is busy", 429)
    try:
        from api import watch_speech
        audio = watch_speech.read_aloud(handler, text)
        provider = "openai" if audio else "local"
        if not audio:
            if not (binary.is_file() and model.is_file()):
                return bad(handler, "Local Dutch voice is unavailable", 503)
            with TemporaryDirectory(prefix="watch-voice-") as tmp:
                wav = Path(tmp) / "answer.wav"
                subprocess.run([str(binary), "-m", str(model), "-f", str(wav)],
                               input=text.encode("utf-8"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=55, check=True)
                audio = wav.read_bytes()
    except (OSError, subprocess.SubprocessError):
        return bad(handler, "Dutch speech could not be generated", 503)
    finally:
        _slots.release()
    handler.send_response(200)
    handler.send_header("Content-Type", "audio/wav")
    handler.send_header("X-SynthPulse-Speech", provider)
    handler.send_header("Cache-Control", "private, no-store")
    handler.send_header("Content-Length", str(len(audio)))
    handler.end_headers()
    handler.wfile.write(audio)
    return True


def related_run(session_id, origin):
    """Follow only durable handoffs and specialist reports belonging to this request."""
    from api.bot_specialists import _db
    current = origin
    seen = set()
    with _db() as db:
        while current not in seen and len(seen) < 16:
            seen.add(current)
            steps = db.execute(
                "SELECT state, target_stream AS next_run, 'completed' AS finished FROM jobs WHERE session_id=? AND origin_stream=? "
                "UNION ALL SELECT state, result_stream AS next_run, 'delivered' AS finished FROM specialists WHERE session_id=? AND origin_stream=?",
                (session_id, current, session_id, current)).fetchall()
            if not steps:
                return {"run_id": current, "state": "settled"}
            failures = {"failed", "notified", "interrupted", "cancelled", "report_failed"}
            successful = [step for step in steps if step["state"] == step["finished"] and step["next_run"]]
            if any(step["state"] not in failures and step["state"] != step["finished"] for step in steps):
                return {"run_id": current, "state": "pending"}
            if not successful and any(step["state"] in failures for step in steps):
                return {"run_id": current, "state": "failed"}
            if not successful:
                return {"run_id": current, "state": "pending"}
            current = successful[0]["next_run"]
    return {"run_id": current, "state": "unknown"}


def task_rows(todos, calls):
    """Project a redacted plan, or the live operations of this stream, for a small screen."""
    rows = []
    states = {"pending": "queued", "in_progress": "running", "completed": "completed",
              "cancelled": "cancelled", "queued": "queued", "running": "running", "failed": "failed"}
    for item in (todos or [])[:80]:
        if isinstance(item, dict) and isinstance(item.get("content"), str) and item.get("status") in states:
            rows.append({"label": item["content"][:120], "state": states[item["status"]]})
    if rows:
        return rows
    for call in list(calls or [])[-8:]:
        name = call.get("name")
        if name == "subagent_progress":
            args = call.get("args") or {}
            label = str(args.get("task") or "Deeltaak")[:120]
            state = states.get(args.get("status"), "queued")
        elif re.fullmatch(r"[a-zA-Z0-9_.:-]{1,96}", str(name or "")):
            label = name
            state = "failed" if call.get("is_error") else "completed" if call.get("done") else "running"
        else:
            continue
        rows.append({"label": label, "state": state})
    return rows


def owns_stream(session_id, stream_id):
    from api import config
    with config.STREAM_SESSION_OWNERS_LOCK:
        return bool(stream_id and config.STREAM_SESSION_OWNERS.get(stream_id) == session_id)


def updates(session_id, stream_id, subscriber):
    """Only redacted visible prose crosses the Watch link, never raw model or tool events."""
    import queue
    import time
    last, sent_at, dirty = None, 0, True
    while owns_stream(session_id, stream_id):
        now = time.monotonic()
        if dirty and now - sent_at >= 0.15:
            text = live_reply(session_id, stream_id)
            if text != last:
                yield "watch_text", {"text": text}
                last = text
            sent_at, dirty = now, False
        try:
            event = subscriber.get(timeout=max(.001, .15-(time.monotonic()-sent_at)) if dirty else 8)[0]
        except queue.Empty:
            if not dirty:
                yield "watch_ping", {}
            continue
        if event in ("stream_end", "error", "cancel", "done"):
            break
        dirty = True
    yield "watch_end", {}


def live_reply(session_id, stream_id):
    """Visible assistant prose for the active, authorized watch conversation."""
    from api import config
    from api.helpers import _redact_text
    from api.streaming import _extract_inline_thinking_from_content

    if not owns_stream(session_id, stream_id):
        return ""
    raw = config.STREAM_PARTIAL_TEXT.get(stream_id, "")
    if not raw:
        return ""
    visible, _ = _extract_inline_thinking_from_content(raw, streaming=True)
    text = _redact_text(visible)
    return text if len(text) <= 12000 else "…" + text[-12000:]
