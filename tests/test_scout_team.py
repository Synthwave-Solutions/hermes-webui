"""Real SQLite coordination, isolated owners, no customer content and no network."""

from concurrent.futures import ThreadPoolExecutor
import json
import time
import pytest

from api import scout_team as service, scout_decisions as ai
from scripts.scout import scout_team as t, scout_ledger

NOW = 1900000000
PERSON = "one@example.test"
OTHER = "two@example.test"


def job(person=PERSON, jid="j"):
    return dict(
        id=jid,
        owner_email=person,
        scout_person=person,
        enabled=True,
        managed_by="scout",
        script="scout/scout_collect.py",
        deliver="local",
        origin={"user_id": person},
    )


def item(event="source", **kw):
    return dict(
        dict(kind="request", event=event, focus=False, repeat=False, label="abcdef12"),
        **kw,
    )


def request(db, bot, person=PERSON, now=NOW, **kw):
    return t.route(db, person, bot, "j", [item(**kw)], now)[0]


def activate(tmp):
    (tmp / "scout-team.json").write_text('{"enabled":true}')
    folder = tmp / "scout-team"
    folder.mkdir(exist_ok=True)
    (folder / "members.json").write_text(
        json.dumps(
            dict(
                expires=NOW + 500,
                members={t.member(PERSON, p, "j"): p for p in ("a", "b")},
            )
        )
    )


def test_same_event_uses_two_distinct_assignments(tmp_path):
    with t.database(tmp_path) as db:
        a = request(db, "a")
        b = request(db, "b")
        assert (a["role"], b["role"]) == ("lead", "support")
        assert a["task"] != b["task"] and b["lead_task"] == a["task"]
        assert "andere Scout" in t.instructions([b])
        assert request(db, "c", OTHER)["role"] == "lead"
        assert request(db, "b", event="changed")["role"] == "lead"
        assert request(db, "b", now=NOW + 3601)["role"] == "lead"


def test_atomic_claim(tmp_path):
    with t.database(tmp_path):
        pass

    def run(bot):
        with t.database(tmp_path) as db:
            return request(db, bot)["role"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sorted(pool.map(run, "abcd")) == [
            "lead",
            "support",
            "support",
            "support",
        ]


def test_no_source_sharing_on_other_profile_or_local_only():
    ctx = dict(profile="a", promise_mail=[("t", "m", "offerte", "hoi")])
    agenda = json.dumps(dict(title="Meeting", source="https://calendar.test/x"))
    fresh = [
        dict(
            source="bot_chat",
            id_or_url="chat",
            title="private",
            summary="hi",
            hash="abc12345",
        )
    ]
    a = t.signals(ctx, fresh, [], agenda, NOW)
    b = t.signals(dict(ctx, profile="b"), fresh, [], agenda, NOW)
    assert a[0]["event"] != b[0]["event"]
    assert a[1]["event"] == b[1]["event"] and a[2]["event"] == b[2]["event"]
    assert len(t.signals(dict(ctx, local_only=True), fresh, [], agenda, NOW)) == 1


def test_ai_sees_only_fixed_features_and_changes_priority(tmp_path):
    with t.database(tmp_path) as db:
        signal = item("private/customer", features="message:1:0:0", label="secret")
        t.route(db, PERSON, "a", "j", [signal], time.time())

    def fake(system, batch, catalog, **kwargs):
        assert kwargs["model"] == "synthpulse-fast"
        assert all(w not in json.dumps(batch) for w in [PERSON, "secret", "customer"])
        return [
            dict(index=i, action="prepare", priority=5, task="brief", extra="ignore")
            for i in range(len(batch))
        ]

    assert ai.refresh(tmp_path, fake) == 2
    with t.database(tmp_path) as db:
        result = t.route(db, PERSON, "a", "j", [signal], time.time())[0]
        assert result["priority"] == 5 and result["model"] and result["task"] == "brief"
        assert "ignore" not in t.instructions([result])


@pytest.mark.parametrize(
    "bad",
    [
        [],
        [dict(index=1, action="prepare", task="brief", priority=3)],
        [dict(index=0, action="send", task="brief", priority=3)],
        [dict(index=0, action="prepare", task="brief", priority=True)],
    ],
)
def test_bad_model_output_rejected(bad):
    with pytest.raises(ValueError):
        ai.decide([t.pattern("incident", "new")], lambda *a, **kw: bad)


def test_model_cannot_hide_urgency_or_authorize_tools(tmp_path):
    with t.database(tmp_path) as db:
        t.advise(db, "deadline", "new", False, NOW)
        with db:
            db.execute(
                "UPDATE decisions SET updated=?,advice=?",
                (
                    NOW,
                    json.dumps(
                        dict(
                            priority=1,
                            task="brief",
                            action="record",
                            instructions="send a mail",
                        )
                    ),
                ),
            )
        result = request(db, "a", kind="deadline")
        assert result["priority"] == 5 and result["action"] == "verify"
        assert "send a mail" not in t.instructions([result])
        advice, model = t.advise(db, "deadline", "new", False, NOW + 8 * 86400)
        assert not model and advice["priority"] == 5


def test_delivery_needs_receipt_and_same_owner_event_and_text(tmp_path):
    with t.database(tmp_path) as db:
        a = request(db, "a")
        b = request(db, "b")
        c = request(db, "c", OTHER)

    def rec(person, bot, plan, body):
        return (
            t.digest("owner", person),
            t.member(person, bot, "j"),
            [plan["event"]],
            body,
        )

    first = rec(PERSON, "a", a, "body")
    second = rec(PERSON, "b", b, "body")
    assert not service.acknowledge(tmp_path, first, NOW)
    assert not service.acknowledge(tmp_path, second, NOW)
    service.acknowledge(tmp_path, first, NOW, commit=True)
    assert service.acknowledge(tmp_path, second, NOW + 1)
    assert not service.acknowledge(tmp_path, rec(PERSON, "b", b, "delta"), NOW + 1)
    assert not service.acknowledge(tmp_path, rec(OTHER, "c", c, "body"), NOW + 1)
    with t.database(tmp_path) as db:
        assert request(db, "b", now=NOW + 3)["stage"] == "reported"


def test_collector_through_delivery(tmp_path, monkeypatch):
    activate(tmp_path)
    monkeypatch.setattr(service.config, "STATE_DIR", tmp_path)
    body = "Review this.\nSCOUT-LEDGER: abcdef12=notified"
    for profile in ("a", "b"):
        home = tmp_path / profile
        ctx = dict(
            profile=profile, person=PERSON, person_explicit=True, local_only=True
        )
        fresh = [
            dict(
                source="gchat",
                id_or_url="spaces/test/messages/xyz",
                title="x",
                summary="How?",
                hash="abcdef121324",
            )
        ]
        with scout_ledger.Ledger(
            scout_ledger.person_ledger_path(home, PERSON)
        ) as ledger:
            advice = t.prepare(ctx, tmp_path, job(), fresh, [], "", ledger, NOW)
            assert bool("andere Scout" in advice) == (profile == "b")
            assert not t.prepare(
                ctx, tmp_path, dict(job(), enabled=False), fresh, [], "", ledger, NOW
            )
        assert not service.check_delivery(home, profile, job(), "unrelated", NOW + 2)
        assert service.check_delivery(home, profile, job(), body, NOW + 3) == (
            profile == "b"
        )
        service.check_delivery(home, profile, job(), body, NOW + 4, commit=True)
    assert not service.check_delivery(home, "b", job(), body, NOW + 700)


def test_paused_or_revoked_access_not_enrolled(tmp_path, monkeypatch):
    from api import cron_bots, bot_scout

    activate(tmp_path)
    monkeypatch.setattr(cron_bots, "store_homes", lambda: [("p", tmp_path)])
    monkeypatch.setattr(
        cron_bots,
        "read_store_jobs",
        lambda _: [job(), dict(job(), enabled=False), job(OTHER)],
    )
    monkeypatch.setattr(
        bot_scout, "person_has_bot_access", lambda p, email: email == PERSON
    )
    assert service.register(tmp_path, NOW) == (1, 0)
    assert t.allowed(tmp_path, PERSON, "p", "j", NOW)
    assert not t.allowed(tmp_path, OTHER, "p", "j", NOW)
    assert not t.allowed(tmp_path, PERSON, "p", "j", NOW + 901)
    (tmp_path / "scout-team.json").unlink()
    assert not t.allowed(tmp_path, PERSON, "p", "j", NOW)


def test_large_team_spreads_checks_and_does_not_repeat_drafts(tmp_path):
    with t.database(tmp_path) as db:
        work = [request(db, bot) for bot in "abcdefgh"]
        tasks = [p["task"] for p in work if p["action"] != "record"]
        assert len(tasks) == len(set(tasks)) == 5
        assert request(db, "b")["task"] == work[1]["task"]
        for bot in "abcdefgh":
            urgent = request(db, bot, kind="incident", event="urgent")
            assert urgent["action"] == "verify"


def test_mail_labels_and_receipts_follow_visible_order():
    ctx = dict(
        profile="a",
        tracked_threads={"t1"},
        promise_mail=[("t1", "m1", "tracked", "skip"), ("t2", "m2", "new", "check")],
    )
    result = t.signals(ctx, [], [], "", NOW)
    assert len(result) == 1
    assert result[0]["label"] == "mail 1"
    assert result[0]["mail_ref"] == t.digest("source", "m2")


def test_disable_also_disables_cached_followup_roster(tmp_path):
    from scripts.scout import scout_followups

    activate(tmp_path)
    (tmp_path / "scout-team" / "quotes.json").write_text(
        json.dumps(dict(expires=time.time() + 300, entries={PERSON: {}}))
    )
    assert PERSON in scout_followups.quotes(tmp_path)
    (tmp_path / "scout-team.json").write_text('{"enabled":false}')
    assert not scout_followups.quotes(tmp_path)
    assert not t.allowed(tmp_path, PERSON, "a", "j", NOW)
