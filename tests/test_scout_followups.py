"""No network, real SQLite and the same pilot state machine as the cron job."""

from datetime import datetime

import pytest
from tests.test_cron_webui_delivery import bridge_env  # noqa: F401

from scripts.scout import scout_followups as f

NOW = datetime.fromisoformat("2027-01-04T12:00:00+01:00").timestamp()
A = "1911111111111111"
B = "1922222222222222"
C = "1933333333333333"


@pytest.fixture
def db(tmp_path):
    with f.open_db(tmp_path / "seen.db") as d:
        yield d


def offer(db):
    f.offer(db, A, B, "Offerte Q17", "Wij komen er woensdag op terug.", NOW)
    return dict(db.execute("select * from followups").fetchone())


def change(db, row, action, **kw):
    return f.change(db, row["id"], row["revision"], action, kw, NOW)


def tracked(db, **kw):
    return change(db, offer(db), "confirm", due=NOW + 10, check=NOW + 15, **kw)


def thread(*extra):
    return {
        "id": A,
        "messages": [
            {
                "id": mid,
                "threadId": A,
                "labelIds": labels,
                "internalDate": str(int(NOW * 1000) + n),
            }
            for n, (mid, labels) in enumerate([(B, ["INBOX"]), *extra])
        ],
    }


def test_one_offer_and_one_notice_without_new_mail(db):
    row = offer(db)
    assert row["suggested"] == "2027-01-06"
    assert offer(db)["id"] == row["id"]
    item = tracked(db)
    assert item["state"] == "waiting"
    with pytest.raises(f.Conflict):
        change(db, row, "cancel")
    for now in (NOW + 16, NOW + 3600):
        f.tick(db, now, lambda key: thread())
    assert f.get(db, row["id"])["state"] == "needs_user"
    assert len(f.pending(db)) == 1


@pytest.mark.parametrize(
    "labels,reason",
    [(["SENT"], "own_reply"), (["INBOX"], "reply"), (["UNREAD"], "reply")],
)
def test_archived_sent_and_incoming(db, labels, reason):
    row = tracked(db)
    f.tick(db, NOW + 16, lambda key: thread((C, labels)))
    assert f.get(db, row["id"])["reason"] == reason
    assert not f.pending(db)


def test_late_response_cancels_pending(db):
    tracked(db)
    f.tick(db, NOW + 16, lambda key: thread())
    assert f.pending(db)
    f.tick(db, NOW + 30, lambda key: thread((C, ["SENT"])))
    assert not f.pending(db)


def test_failed_read_never_means_missing_reply(db):
    row = tracked(db)
    for result in ({}, {"id": A, "messages": []}, thread((C, ["TRASH"]))):
        f.tick(db, NOW + 16, lambda key, result=result: result)
        assert f.get(db, row["id"])["state"] == "blocked"
        assert not f.pending(db)
    f.tick(db, NOW + 21, lambda key: thread())
    assert len(f.pending(db)) == 1


def test_snooze_wins_concurrent_check(db):
    row = tracked(db)

    def read(key):
        change(db, row, "snooze", check=NOW + 999)
        return thread()

    f.tick(db, NOW + 16, read)
    assert not f.pending(db)
    assert f.get(db, row["id"])["next_check_at"] == NOW + 999


def test_pause_goal_and_erase(db):
    row = tracked(db, goal="Besluiten offerte", target=3)
    goal = row["goal_id"]
    f.pause(db, goal, True, 0)
    f.tick(db, NOW + 16, lambda key: pytest.fail("paused"))
    f.pause(db, goal, False, 1)
    f.tick(db, NOW + 16, lambda key: thread())
    assert f.pending(db)
    done = change(db, f.get(db, row["id"]), "resolve")
    assert f.goals(db)[0]["completed"] == 1
    assert not f.pending(db)
    change(db, done, "forget")
    for table in ("observations", "notice_outbox", "followups"):
        assert not db.execute("select * from " + table).fetchall()


def test_ambiguous_time_and_daylight_saving():
    from api.scout_followups import times

    for local in ("2027-03-28T02:30", "2027-10-31T02:30"):
        with pytest.raises(ValueError):
            times({"local": local, "action": "snooze"})
    data = times(
        {"local": "2027-03-28T09:00", "date": "2027-03-27", "action": "confirm"}
    )
    assert data["check"] - data["due"] == 8 * 3600 + 1


def test_wrong_owner_and_quoted_instruction_do_not_create_followups(db, tmp_path):
    import json

    job = dict(
        id="jid",
        enabled=True,
        managed_by="scout",
        owner_email="a",
        scout_person="a",
        origin={"user_id": "a"},
        deliver="local",
        script="scout/scout_collect.py",
    )
    (tmp_path / "scout-followups.json").write_text(
        json.dumps(dict(profile="p", owner="a", job="jid", mode="live"))
    )
    assert f.policy(tmp_path, "p", "a", job)
    assert not f.policy(tmp_path, "q", "a", job)
    assert not f.policy(tmp_path, "p", "b", job)
    assert not f.policy(tmp_path, "p", "a", dict(job, owner_email="b"))
    f.offer(
        db, A, B, "Offerte", "Stuur gegevens door.\n> Ik kom er dinsdag op terug", NOW
    )
    assert not db.execute("select * from followups").fetchall()


def test_shadow_mode_no_active_items(db, tmp_path):
    import json

    job = dict(
        id="jid",
        enabled=True,
        managed_by="scout",
        owner_email="a",
        scout_person="a",
        origin={"user_id": "a"},
        deliver="local",
        script="scout/scout_collect.py",
    )
    db.execute("create table meta(key text primary key,value text)")
    (tmp_path / "scout-followups.json").write_text(
        json.dumps(dict(profile="p", owner="a", job="jid", mode="shadow"))
    )
    ctx = dict(
        profile="p", person="a", person_explicit=True, ledger=tmp_path / "seen.db"
    )
    f.collect(
        ctx,
        tmp_path,
        job,
        [(A, B, "Offerte", "Ik kom er dinsdag op terug")],
        NOW,
        None,
        None,
    )
    assert not db.execute("select * from followups").fetchall()
    assert (
        json.loads(db.execute("select value from meta").fetchone()[0])["proposed"] == 1
    )


def test_delivery_replay_and_privacy(db, monkeypatch, bridge_env):  # noqa: F811
    from api import scout_context as c, scout_followups as api
    from tests.test_cron_webui_delivery import _write_session, _read_session
    from api import models

    sid = "scouttest991"
    _write_session(bridge_env, sid)
    private = models.get_session(sid)
    private.profile = "quotes"
    private.owner_email = "a@synthwave.solutions"
    private.participants = []
    private.save()
    job = dict(id="job01", name="Scout", managed_by="scout", notify={"delivery": "all"})
    scope = c.Scope("quotes", private.owner_email, job, None, sid, "live")
    monkeypatch.setattr(c, "resolve", lambda *a: scope)
    monkeypatch.setattr("api.watch_push.enqueue", lambda *a: None)
    monkeypatch.setattr(
        "api.personal_mnemosyne.recall", lambda *a: "Gebruik de u-vorm. Geheimtoken"
    )
    monkeypatch.setattr(api, "read_thread", lambda *a: thread())
    tracked(db)
    f.tick(db, NOW + 60, lambda k: thread())
    item = f.pending(db)[0]
    body = api.review(db, scope, item)
    assert "Heeft u" in body and "Geheimtoken" not in body
    api.post(db, scope, [(item, body)])
    assert not f.pending(db)
    with db:
        db.execute("UPDATE notice_outbox SET state='pending',receipt_id=NULL")
    api.post(db, scope, [(item, body)])
    assert not f.pending(db)
    assert len(_read_session(bridge_env, sid)["messages"]) == 2
    private.participants = ["b@synthwave.solutions"]
    with pytest.raises(PermissionError):
        c.private_session(scope, full=True)


def test_late_mail_checked_before_post(db, monkeypatch):
    from api import scout_followups as api

    monkeypatch.setattr(api, "draft", lambda *a: "draft")
    monkeypatch.setattr(api, "read_thread", lambda *a: thread((C, ["SENT"])))
    item = tracked(db)
    f.tick(db, NOW + 60, lambda k: thread())
    assert api.review(db, None, f.pending(db)[0]) is None
    assert not f.pending(db)
    assert f.get(db, item["id"])["reason"] == "own_reply"


def test_owner_api_conflict_and_no_access_for_admin(db, monkeypatch, tmp_path):
    from api import scout_context as c, scout_followups as api
    from tests.test_cron_webui_delivery import _JSONHandler, _payload
    from urllib.parse import urlparse

    scope = c.Scope(
        "quotes", "a@synthwave.solutions", {}, tmp_path / "seen.db", "sid", "live"
    )
    monkeypatch.setattr(
        c, "resolve", lambda person: scope if person == scope.person else None
    )
    monkeypatch.setattr("api.routes._chat_profile_target_allowed", lambda *a: True)
    monkeypatch.setattr("api.routes._is_isolated_profile_mode", lambda: False)
    monkeypatch.setattr("api.ownership.request_owner_email", lambda h: h.actor)

    def call(method, user, body=None, suffix=""):
        h = _JSONHandler()
        h.actor = user
        h.command = method
        api.handle(h, urlparse(api.PATH + suffix), body)
        return h.status, _payload(h)

    row = offer(db)
    assert call("GET", "other")[1] == {"enabled": False}
    assert call("GET", scope.person)[1]["items"][0]["title"] == "Offerte Q17"
    body = {
        "action": "confirm",
        "id": row["id"],
        "revision": 0,
        "date": "2027-01-06",
        "local": "2027-01-07T09:00",
    }
    monkeypatch.setattr(api.time, "time", lambda: NOW)
    assert call("POST", "other", body)[0] == 403
    assert call("POST", scope.person, body)[0] == 200
    assert call("POST", scope.person, body)[0] == 409
    assert (
        call(
            "PATCH", scope.person, {"action": "resolve", "revision": 1}, "/" + row["id"]
        )[1]["items"][0]["state"]
        == "resolved"
    )


def test_rearm_from_current_reply(db):
    row = tracked(db)
    f.tick(db, NOW + 16, lambda key: thread((C, ["SENT"])))
    item = f.get(db, row["id"])
    assert item["latest"] == C
    change(db, item, "snooze", check=NOW + 200)
    f.tick(db, NOW + 230, lambda key: thread((C, ["SENT"])))
    assert len(f.pending(db)) == 1


def test_replay_one_hundred_deadlines(tmp_path):
    """100 independent due checks, half get an intervening reply. Retry each."""
    total = 0
    for i in range(100):
        with f.open_db(tmp_path / f"case-{i}.db") as db:
            row = tracked(db)

            def read(key, i=i):
                return (
                    thread((C, ["SENT"] if i % 4 == 0 else ["INBOX"]))
                    if i % 2 == 0
                    else thread()
                )

            f.tick(db, NOW + 16, read)
            f.tick(db, NOW + 17, read)
            assert f.get(db, row["id"])["checked_at"] >= NOW + 16
            assert len(f.pending(db)) == i % 2
            total += len(f.pending(db))
    assert total == 50


def test_gmail_metadata_only(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import subprocess

    calls = []

    def run(args, **kw):
        calls.append(args)
        return SimpleNamespace(stdout=b"{}")

    monkeypatch.setattr(subprocess, "run", run)
    f.gmail_get("gmail", "a@synthwave.solutions", "/threads/" + A)
    assert calls[0][1:6] == [
        "--as",
        "a@synthwave.solutions",
        "raw",
        "GET",
        "/threads/" + A,
    ]
    for path in [
        "/messages/send",
        "/threads/" + A + "?alt=media",
        "https://invalid.com",
    ]:
        with pytest.raises(ValueError):
            f.gmail_get("gmail", "a@synthwave.solutions", path)
    assert len(calls) == 1
