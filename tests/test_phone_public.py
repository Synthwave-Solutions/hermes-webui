"""Login-free phone pages and one-time pairing codes (offline, fake handlers)."""
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import pytest

import api.auth as auth
import api.device_token as dt
import api.phone_public as pp
import api.routes as routes
from api.governance import enforce
from tests.test_device_token import OWNER, TAILNET_IP, _H, env  # noqa: F401  (fixture)


def _get(path, xff=TAILNET_IP, ip="127.0.0.1", extra=None):
    headers = {"X-Forwarded-For": xff} if xff else {}
    headers.update(extra or {})
    h = _H("GET", path, headers, ip)
    parsed = urlparse(path)
    assert auth.check_auth(h, parsed) is True  # no login needed
    assert enforce.evaluate_request(None, "GET", path).allow
    assert routes.handle_get(h, parsed) is True
    return h


@pytest.fixture
def files(env):
    d = env / "phone_public"
    d.mkdir()
    (d / "rear.html").write_text("<!doctype html><p>rear</p>")
    (d / "README.md").write_text("# readme")
    return d


def test_pages_served_without_login_via_tailnet(files):
    h = _get("/phone/rear")
    assert h.status == 200 and b"rear" in h.wfile.getvalue()
    assert _get("/phone").status == 200
    assert _get("/phone/readme").wfile.getvalue() == b"# readme"
    assert _get("/phone/demo.mp4").status == 404  # allowlisted but absent


@pytest.mark.parametrize("xff,ip", [
    (None, "127.0.0.1"),             # local process, not through the proxy
    ("8.8.8.8", "127.0.0.1"),        # public address
    (f"1.2.3.4, {TAILNET_IP}", "127.0.0.1"),  # chained / spoofed
    (TAILNET_IP, "10.0.0.5"),        # not via loopback proxy
])
def test_pages_refused_outside_tailnet(files, xff, ip):
    assert _get("/phone/rear", xff=xff, ip=ip).status == 403


def test_other_paths_stay_private(files):
    assert not pp.is_public_request("/phone/../device_tokens.json", "GET")
    assert not pp.is_public_request("/phone/rear", "POST")
    assert not pp.is_public_request("/phone/other", "GET")
    h = _H("GET", "/api/phone/current", {"X-Forwarded-For": TAILNET_IP})
    assert auth.check_auth(h, urlparse("/api/phone/current")) is False
    assert h.status == 401


def test_pair_code_is_single_use_and_mints_token(env):
    code, _ = dt.pair_create(OWNER, "Xiaomi 18 Pro", 30)
    store = (env / "device_tokens.json").read_text()
    assert code not in store
    h = _get(f"/api/phone/pair/{code}")
    assert h.status == 200
    out = h.json()
    assert out["token"].startswith("hdt_") and out["rear_page"].endswith(out["token"])
    rec = dt._load()["tokens"][out["token_id"]]
    assert rec["owner_email"] == OWNER and dt._active(rec)
    assert out["token"] not in (env / "device_tokens.json").read_text()
    # second use fails
    assert _get(f"/api/phone/pair/{code}").status == 404
    # and the minted token works on the phone routes
    h2 = _H("GET", dt.CURRENT_PATH, {"Authorization": "Bearer " + out["token"], "X-Forwarded-For": TAILNET_IP})
    assert auth.check_auth(h2, urlparse(dt.CURRENT_PATH)) is True


def test_pair_code_case_insensitive(env):
    code, _ = dt.pair_create(OWNER, "Xiaomi")
    assert _get(f"/api/phone/pair/{code.upper()}").status == 200


def test_pair_code_expires(env, monkeypatch):
    code, _ = dt.pair_create(OWNER, "Xiaomi", minutes=1)
    later = datetime.now(timezone.utc) + timedelta(minutes=2)

    class _DT(datetime):
        @classmethod
        def now(cls, tz=None):
            return later

    monkeypatch.setattr(dt, "datetime", _DT)
    assert _get(f"/api/phone/pair/{code}").status == 404
    assert dt._load().get("pairings") == {}


def test_pair_refused_outside_tailnet_without_consuming(env):
    code, _ = dt.pair_create(OWNER, "Xiaomi")
    assert _get(f"/api/phone/pair/{code}", xff=None).status == 403
    assert _get(f"/api/phone/pair/{code}", xff="8.8.8.8").status == 403
    assert _get(f"/api/phone/pair/{code}").status == 200


def test_pair_guessing_is_rate_limited(env):
    statuses = [_get("/api/phone/pair/aaaa-bbbb-cccc").status for _ in range(12)]
    assert statuses[0] == 404 and statuses[-1] == 429


def test_pair_create_validation(env):
    with pytest.raises(ValueError):
        dt.pair_create("nobody@example.test", "x")
    with pytest.raises(ValueError):
        dt.pair_create(OWNER, "x", minutes=60)


def test_pair_code_redacted_in_access_log():
    import server

    assert server._redact_log_path("/api/phone/pair/abcd-efgh-jkmn") == "/api/phone/pair/[redacted]"
    assert server._redact_log_path("/api/phone/current") == "/api/phone/current"


def test_web_app_manifest_and_icons(files):
    (files / "manifest.webmanifest").write_text('{"name": "SA Achterscherm"}')
    (files / "icon-192.png").write_bytes(b"\x89PNG")
    assert json.loads(_get("/phone/manifest.webmanifest").wfile.getvalue())["name"] == "SA Achterscherm"
    assert _get("/phone/icon-192.png").status == 200
    assert _get("/phone/icon-512.png").status == 404  # allowlisted but absent
    assert _get("/phone/manifest.webmanifest", xff="8.8.8.8").status == 403
