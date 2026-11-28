"""Wake opted-in devices after a personal job result is delivered. Push carries no content."""
import base64
from contextlib import closing, contextmanager
import os
from pathlib import Path
import sqlite3
import time
from urllib.parse import urlsplit

import jwt
import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from api import config
from api.helpers import bad, j
from api.ownership import request_owner_email


def _path():
    return Path(config.STATE_DIR) / "watch-push" / "devices.sqlite"


@contextmanager
def _db():
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_CREAT | os.O_WRONLY, 0o600)
    os.close(fd)
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE IF NOT EXISTS signing (id INTEGER PRIMARY KEY, pem BLOB NOT NULL)")
        db.execute("""CREATE TABLE IF NOT EXISTS devices (
            endpoint TEXT PRIMARY KEY, owner TEXT NOT NULL, pending INTEGER DEFAULT 0,
            retry INTEGER DEFAULT 0, attempts INTEGER DEFAULT 0)""")
        db.execute("""CREATE TABLE IF NOT EXISTS follow (
            owner TEXT, sid TEXT, profile TEXT, run TEXT, mode TEXT, created INTEGER,
            checked INTEGER DEFAULT 0, marker TEXT DEFAULT '', PRIMARY KEY(owner,sid))""")
        db.execute("CREATE TABLE IF NOT EXISTS prices (owner TEXT, sid TEXT, ceiling INTEGER, PRIMARY KEY(owner,sid))")
        db.execute("CREATE TABLE IF NOT EXISTS notices (id INTEGER PRIMARY KEY, owner TEXT, sid TEXT, kind TEXT, at INTEGER)")
        db.execute("CREATE TABLE IF NOT EXISTS badges (hash TEXT PRIMARY KEY, owner TEXT, profile TEXT, login TEXT, expires INTEGER, UNIQUE(owner,profile))")
        yield db


def _key(db):
    row = db.execute("SELECT pem FROM signing WHERE id=1").fetchone()
    if not row:
        key = ec.generate_private_key(ec.SECP256R1())
        pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption())
        db.execute("INSERT OR IGNORE INTO signing VALUES (1,?)", (pem,))
        row = db.execute("SELECT pem FROM signing WHERE id=1").fetchone()
    key = serialization.load_pem_private_key(row[0], password=None)
    public = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return key, base64.urlsafe_b64encode(public).rstrip(b"=").decode("ascii")


def valid_endpoint(value):
    if not isinstance(value, str) or len(value) > 3000 or not value.isascii() or any(c.isspace() for c in value):
        return False
    try:
        u = urlsplit(value)
        host = u.hostname or ""
        if u.scheme != "https" or u.netloc != host or u.fragment or not u.path.strip("/"):
            return False
        return (host == "fcm.googleapis.com" and u.path.startswith(("/fcm/send/", "/wp/"))
                or host.endswith(".push.services.mozilla.com") and u.path.startswith("/wpush/")
                or host == "web.push.apple.com" or host.endswith(".notify.windows.com"))
    except ValueError:
        return False


def handle(handler, body=None):
    owner = request_owner_email(handler)
    if not owner:
        return bad(handler, "Persoonlijk account vereist", 403)
    endpoint = handler.headers.get("X-Watch-Endpoint", "") if body is None else body.get("endpoint", "")
    if (body is not None or endpoint) and not valid_endpoint(endpoint):
        return bad(handler, "Deze pushdienst wordt niet ondersteund", 400)
    with _db() as db:
        if body is not None:
            db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT owner FROM devices WHERE endpoint=?", (endpoint,)).fetchone()
        enabled = bool(row and row[0] == owner)
        if body is None:
            _, public = _key(db)
            return j(handler, {"public_key": public, "enabled": enabled}, extra_headers={"Cache-Control": "no-store"})
        if body.get("enabled") is False:
            db.execute("DELETE FROM devices WHERE owner=? AND endpoint=?", (owner, endpoint))
        elif body.get("enabled") is True:
            if row and not enabled:
                return bad(handler, "Vernieuw het abonnement op dit apparaat", 409)
            count = db.execute("SELECT count(*) FROM devices WHERE owner=?", (owner,)).fetchone()[0]
            if not enabled and count >= 12:
                return bad(handler, "Maximum aantal apparaten bereikt", 409)
            db.execute("INSERT OR IGNORE INTO devices(endpoint,owner) VALUES (?,?)", (endpoint, owner))
        else:
            return bad(handler, "Geef een meldingsvoorkeur op", 400)
        db.commit()
        return j(handler, {"enabled": body["enabled"]}, extra_headers={"Cache-Control": "no-store"})


def enqueue(session, job, profile, text=""):
    if not _path().exists():
        return
    from api import cron_bots, cron_notifications
    owner = str(getattr(session, "owner_email", "") or "").strip().lower()
    if not owner or getattr(session, "archived", False):
        return
    with _db() as db:
        if not db.execute("SELECT 1 FROM devices WHERE owner=? LIMIT 1", (owner,)).fetchone():
            return
        if cron_bots.find_job_chat(job.get("id"), profile, owner) != session.session_id:
            return
        success = str(job.get("last_status") or "ok") == "ok" and not job.get("last_delivery_error")
        flags = cron_notifications.in_app_flags_for(job, success=success, silent=False, viewer=owner)
        # A watch explicitly opted into wrist alerts follows the viewer's popup level.
        # "All" includes successful scout findings, "quiet" produces no wrist alert.
        price = db.execute("SELECT ceiling FROM prices WHERE owner=? AND sid=?", (owner,session.session_id)).fetchone()
        if price:
            from api.watch_center import below_price
            if not success or not below_price(text.partition("\n\n")[2], price[0]):
                return
        if flags["toast"]:
            db.execute("UPDATE devices SET pending=pending+1 WHERE owner=?", (owner,))


def flush():
    if not _path().exists():
        return
    now = int(time.time())
    with _db() as db:
        rows = db.execute("SELECT * FROM devices WHERE pending>0 AND retry<=? ORDER BY retry LIMIT 4", (now,)).fetchall()
        if not rows:
            return
        key, public = _key(db)
    for row in rows:
        endpoint = row["endpoint"]
        if not valid_endpoint(endpoint):
            continue
        audience = "https://" + urlsplit(endpoint).hostname
        claims = {"aud": audience, "exp": now + 3600}
        subject = os.getenv("HERMES_WEBUI_VAPID_SUBJECT")
        if subject:
            claims["sub"] = subject
        token = jwt.encode(claims, key, algorithm="ES256")
        headers = {"Authorization": f"vapid t={token}, k={public}", "TTL": "3600", "Topic": "synthpulse-watch"}
        try:
            resp = requests.post(endpoint, data=b"", headers=headers, allow_redirects=False, timeout=(2, 3))
            status = resp.status_code
        except requests.RequestException:
            status = 0
        with _db() as db:
            match = (endpoint, row["owner"])
            if status in (404, 410):
                db.execute("DELETE FROM devices WHERE endpoint=? AND owner=?", match)
            elif 200 <= status < 300:
                db.execute("UPDATE devices SET pending=max(0,pending-?), retry=0, attempts=0 WHERE endpoint=? AND owner=?",
                           (row["pending"], *match))
            else:
                delay = min(3600, 30 * 2 ** min(row["attempts"], 7))
                db.execute("UPDATE devices SET retry=?, attempts=attempts+1 WHERE endpoint=? AND owner=?",
                           (now + delay, *match))
