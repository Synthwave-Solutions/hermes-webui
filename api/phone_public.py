"""Login-free phone surface, reachable only through the tailnet proxy.

* ``GET /phone``, ``/phone/rear``, ``/phone/readme``, ``/phone/demo.mp4``:
  fixed allowlist of static files in ``STATE_DIR/phone_public``. They carry no
  secrets; the rear page asks for its device token in its URL fragment.
* ``GET /api/phone/pair/<code>``: one-time pairing (see ``device_token``).

Everything here refuses requests that did not arrive through the tailnet
proxy (loopback peer plus exactly one tailnet ``X-Forwarded-For`` hop), so a
local process, a public tunnel or a spoofed header gets 403.
"""
from __future__ import annotations

import re

from api import device_token as dt

_FILES = {
    "/phone/rear": ("rear.html", "text/html; charset=utf-8"),
    "/phone/readme": ("README.md", "text/plain; charset=utf-8"),
    "/phone/demo.mp4": ("demo.mp4", "video/mp4"),
    # Installable web app for the rear page.
    "/phone/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
    "/phone/icon-192.png": ("icon-192.png", "image/png"),
    "/phone/icon-512.png": ("icon-512.png", "image/png"),
}
_PAIR_RE = re.compile(r"/api/phone/pair/[A-Za-z0-9-]{1,20}\Z")
_INDEX = """<!doctype html><html lang="nl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Telefoon</title>
<style>body{font:16px/1.5 system-ui,sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:2rem}
a{color:#48d9fe;display:block;margin:.6rem 0;font-size:1.1rem}</style></head><body>
<h1>Telefoon en achterscherm</h1>
<a href="/phone/rear">Achterscherm (animatie)</a>
<a href="/phone/rear#demo">Achterscherm, demo zonder server</a>
<a href="/phone/demo.mp4">Opname van een echte vraag</a>
<a href="/phone/readme">README</a>
</body></html>""".encode("utf-8")


def _dir():
    from api.config import STATE_DIR

    return STATE_DIR / "phone_public"


def is_public_request(path: str, method: str) -> bool:
    if method != "GET":
        return False
    return path in ("/phone", "/phone/") or path in _FILES or bool(_PAIR_RE.fullmatch(path))


def _send(handler, body: bytes, ctype: str) -> None:
    from api.helpers import _security_headers, _safe_write

    handler.send_response(200)
    handler.send_header("Content-Type", ctype)
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Robots-Tag", "noindex, nofollow")
    _security_headers(handler, referrer_policy="no-referrer")
    _safe_write(handler, body)


def handle(handler, parsed):
    """True when answered, False when the path is not ours."""
    method = str(getattr(handler, "command", "GET") or "GET").upper()
    if not is_public_request(parsed.path, method):
        return False
    if parsed.path.startswith(dt.PAIR_PREFIX):
        return dt.handle_pair(handler, parsed)
    if not dt.require_tailnet(handler):
        dt._reply(handler, 403, "forbidden")
        return True
    if parsed.path in ("/phone", "/phone/"):
        _send(handler, _INDEX, "text/html; charset=utf-8")
        return True
    name, ctype = _FILES[parsed.path]
    try:
        body = (_dir() / name).read_bytes()
    except OSError:
        dt._reply(handler, 404, "not found")
        return True
    _send(handler, body, ctype)
    return True
