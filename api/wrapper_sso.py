"""One-time PKCE handoff from the OIDC system browser to a SynthPulse app."""
import base64
import hashlib
import hmac
from contextlib import nullcontext
from http.cookies import CookieError, SimpleCookie
from typing import NamedTuple
import re
import secrets
import threading
from time import monotonic as _now

from api import auth
from api.helpers import _safe_write, _security_headers, j

_token = re.compile(r"[A-Za-z0-9_-]{43}")
_label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_server = re.compile(rf"https://{_label}\.{_label}\.ts\.net(?::[1-9][0-9]{{0,4}})?")
_lock = threading.Lock()
_binding_cookie = "__Host-SynthPulseReturn"
# Keep concurrent copies of a callback together without holding the grant lock
# during a request to the identity provider. No per-request lock allocation.
_callback_locks = [threading.Lock() for _ in range(64)]


class _Grant(NamedTuple):
    expires: float
    origin: str
    challenge: str
    identity: dict
    second: bool
    receipt: bytes | None
    redisplay_until: float


_grants: dict[str, _Grant] = {}


def bind_browser(handler):
    # This is only a short-lived browser binding, never a login credential.
    handler.send_header("Set-Cookie", f"{_binding_cookie}={secrets.token_urlsafe(32)}; "
                        "Max-Age=660; Path=/; Secure; HttpOnly; SameSite=Lax")


def _receipt(handler, origin, state, code):
    try:
        binding = SimpleCookie(handler.headers.get("Cookie", "")).get(_binding_cookie)
    except CookieError:
        return None
    if not binding or not _token.fullmatch(binding.value) or not _server.fullmatch(origin):
        return None
    # Match the entire callback without retaining the provider code or cookie.
    payload = f"{len(state)}:{state}{len(code)}:{code}{origin}".encode()
    return hmac.digest(binding.value.encode("ascii"), payload, "sha256")


def valid_request(origin, challenge):
    return bool(_server.fullmatch(origin) and _token.fullmatch(challenge))


def _prune():
    now = _now()
    for key in [key for key, grant in _grants.items() if grant.expires <= now]:
        del _grants[key]


def issue(origin, challenge, identity, receipt=None):
    # No Google credentials, cookies or identity in the browser return URL.
    code = secrets.token_urlsafe(32)
    with _lock:
        _prune()
        if len(_grants) >= 128:
            del _grants[next(iter(_grants))]
        now = _now()
        _grants[code] = _Grant(now + 90, origin, challenge, identity,
                               auth.require_sso_first(), receipt, now + 15)
    return code


def exchange_once(handler, origin, state, code, exchange):
    """Android may navigate twice, once in a Custom Tab and once in a WebAPK.

    Only the original browser can redisplay an outstanding app return. An
    already-spent ticket, a different browser or an ordinary PWA callback
    always goes through the normal, single-use OIDC state check.
    """
    from api.auth_oidc import OIDCAuthError

    receipt = _receipt(handler, origin, state, code)
    guard = _callback_locks[receipt[0] % len(_callback_locks)] if receipt else nullcontext()
    with guard:
        if receipt:
            with _lock:
                _prune()
                for ticket, grant in _grants.items():
                    if (grant.receipt and grant.redisplay_until > _now()
                            and hmac.compare_digest(grant.receipt, receipt)):
                        return None, (ticket, grant.challenge)

        result = exchange(origin, state, code)
        if not result.get("app"):
            return result, None
        identity = auth._pop_pending_identity()
        bound, challenge = result["app"]
        if not identity or origin != bound or not valid_request(origin, challenge):
            raise OIDCAuthError("Invalid app sign-in", status_code=403)
        ticket = issue(origin, challenge, identity, receipt)
        return result, (ticket, challenge)


def browser_return(handler, code, challenge):
    link = f"solutions.synthwave.synthpulse://sso/return/{code}/{challenge}"
    page = f"""<!doctype html><html lang="nl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Terug naar SynthPulse</title>
<style>body{{margin:0;background:#0a111e;color:#eef5ff;font:17px/1.5 system-ui;display:grid;min-height:100svh;place-items:center}}
main{{padding:28px;max-width:28em}}h1{{line-height:1.15}}p{{color:#bfd1e7}}
a{{display:inline-block;background:#80ccff;color:#031a35;padding:12px 24px;border-radius:12px;font-weight:650;text-decoration:none}}</style>
<main><h1>Terug naar SynthPulse</h1><p>Ga verder in de app. Opent de app niet vanzelf?
Gebruik dan binnen 90 seconden de knop hieronder.</p>
<a id="resume" href="{link}">Open SynthPulse</a></main>
<script src="/static/wrapper-return.js"></script></html>""".encode()
    handler.send_response(200)
    handler.send_header("Content-Type", "text/html; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
    handler.send_header("Content-Length", str(len(page)))
    _security_headers(handler, referrer_policy="no-referrer")
    _safe_write(handler, page)
    return True


def redeem(handler, body):
    # Public pre-session POST. Require a same-origin JSON fetch from the
    # original login tab and its independent, never-exported PKCE verifier.
    def deny():
        j(handler, {"ok": False}, status=403, extra_headers={"Cache-Control": "no-store"})
        return True

    headers = handler.headers
    origin = headers.get("Origin", "")
    if (not auth._is_secure_context(handler) or origin != "https://" + headers.get("Host", "")
            or not _server.fullmatch(origin) or headers.get("X-SynthPulse-Login") != "1"
            or headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json"
            or not isinstance(body, dict) or set(body) != {"code", "verifier"}
            or not all(isinstance(s, str) and _token.fullmatch(s) for s in body.values())):
        return deny()
    digest = hashlib.sha256(body["verifier"].encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    code = body["code"]
    with _lock:
        _prune()
        grant = _grants.get(code)
        if grant and grant.origin == origin and hmac.compare_digest(challenge, grant.challenge):
            del _grants[code]
        else:
            grant = None
    if not grant:
        return deny()

    identity = grant.identity
    second = grant.second or auth.require_sso_first()
    if second:
        cookie = auth.create_sso_pending(identity)
        setter = auth.set_sso_pending_cookie
    else:
        cookie = auth.create_session(identity)
        setter = auth.set_auth_cookie
    response = b'{"password":true}' if second else b'{"password":false}'
    handler.send_response(200)
    setter(handler, cookie)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(len(response)))
    _security_headers(handler, referrer_policy="no-referrer")
    _safe_write(handler, response)
    return True
