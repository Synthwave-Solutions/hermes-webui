from types import SimpleNamespace

import jwt

from api import watch_push as push


def test_owned_subscription_delivered_once_and_expires(monkeypatch, tmp_path):
    monkeypatch.setattr(push.config, "STATE_DIR", tmp_path)
    monkeypatch.setattr(push, "request_owner_email", lambda h: h.owner)
    monkeypatch.setattr(push, "j", lambda h, data, **kw: data)
    monkeypatch.setattr(push, "bad", lambda h, message, status: status)
    endpoint = "https://fcm.googleapis.com/fcm/send/example"
    owner = SimpleNamespace(owner="owner@example.test", headers={"X-Watch-Endpoint": endpoint})
    other = SimpleNamespace(owner="other@example.test", headers=owner.headers)
    key = push.handle(owner)["public_key"]
    assert not push.handle(owner)["enabled"]
    assert push.handle(owner, {"endpoint":endpoint, "enabled":True})["enabled"]
    assert push.handle(owner)["public_key"] == key
    assert push.handle(other, {"endpoint":endpoint, "enabled":True}) == 409
    push.handle(other, {"endpoint":endpoint, "enabled":False})
    assert not push.handle(other)["enabled"] and push.handle(owner)["enabled"]
    assert not push.valid_endpoint("https://example.test/example")
    session = SimpleNamespace(owner_email=owner.owner, session_id="chat")
    job = {"id":"scout", "last_status":"ok"}
    monkeypatch.setattr("api.cron_bots.find_job_chat", lambda job, profile, viewer: "chat")
    monkeypatch.setattr("api.cron_notifications.in_app_flags_for",
                        lambda job, **kw: {"toast": not job.get("muted"), "desktop":False})
    calls = []
    statuses = iter([503, 201, 410])
    def post(url, data, headers, allow_redirects, timeout):
        assert url == endpoint and not data and allow_redirects is False
        token = headers["Authorization"].split("t=", 1)[1].split(",")[0]
        with push._db() as db:
            private, _ = push._key(db)
        jwt.decode(token, private.public_key(), algorithms=["ES256"], audience="https://fcm.googleapis.com")
        calls.append(url)
        return SimpleNamespace(status_code=next(statuses))
    monkeypatch.setattr(push.requests, "post", post)
    push.enqueue(session, {**job, "muted":True}, "default")
    push.flush()
    assert not calls
    push.enqueue(session, job, "default")
    push.flush()
    push.flush()
    assert len(calls) == 1
    with push._db() as db:
        db.execute("UPDATE devices SET retry=0")
    push.flush()
    push.flush()
    assert len(calls) == 2
    push.enqueue(session, job, "default")
    push.flush()
    assert not push.handle(owner)["enabled"]
