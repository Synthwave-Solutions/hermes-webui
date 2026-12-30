"""Studio reads successful deliveries from the viewer's own permitted bot chats."""
import json
from types import SimpleNamespace

import pytest

from api import cron_bots, cron_webui_delivery as delivery, personal_findings as feed, routes


ME = "owner@example.test"


def report(day, text, status="ok", job="daily", profile="sales"):
    run_at = f"2026-10-{day:02}T12:00:00Z"
    job_data = {"id": job, "name": "Daily", "last_run_at": run_at}
    return {"role": "assistant", "content": delivery.build_update_text(job_data, body=text, run_ok=True, run_error=None),
            "cron_delivery": {"job_id": job, "profile": profile, "run_at": run_at, "status": status}}


@pytest.fixture
def registry(monkeypatch, tmp_path):
    from api import config
    monkeypatch.setattr(config, "STATE_DIR", tmp_path)
    monkeypatch.setattr(feed, "request_owner_email", lambda _: ME.upper())
    monkeypatch.setattr(routes, "_chat_profile_target_allowed", lambda _, p: p != "revoked")
    monkeypatch.setattr(routes, "_is_isolated_profile_mode", lambda: False)
    monkeypatch.setattr(feed, "load_settings", lambda: {"api_redact_enabled": True})
    monkeypatch.setattr(cron_bots, "bot_label", lambda p: p.title())
    monkeypatch.setattr(feed, "j", lambda _, payload, extra_headers: (200, payload, extra_headers))
    monkeypatch.setattr(feed, "bad", lambda _, reason, status: (status, reason, {}))
    sessions = {}
    monkeypatch.setattr(feed, "get_session", lambda sid, metadata_only: sessions[sid])
    monkeypatch.setattr(feed, "get_session_for_scan", lambda sid: sessions[sid])

    def add(profile, job="daily", owner=ME, listed=ME, **kwargs):
        sid = "chat-" + profile
        session = SimpleNamespace(session_id=sid, owner_email=owner, archived=False, project_shared=False,
                                  profile=profile, cron_job={"job_id":job, "profile":profile, "kind":"scout"},
                                  messages=[report(1, profile, job=job, profile=profile)])
        for field, value in kwargs.items():
            setattr(session, field, value)
        sessions[sid] = session
        data = cron_bots._load_chats()
        data["chats"][cron_bots._chat_key(job, profile)] = {"session_id":sid, "owner_email":listed}
        cron_bots._save_chats(data)
        return session
    return add


def test_exact_deliveries_sorted_across_bots(registry):
    first = registry("sales")
    first.messages = [report(day, f"Report {day}") for day in range(1, 16)]
    first.messages += [
        report(15, "Corrected\nSCOUT-LEDGER: internal\nSCOUT-WEB: raw"),
        report(16, None), report(17, "[SILENT]"), report(18, "error", "error"),
        report(19, "wrong profile", profile="other"), report(20, "wrong job", job="another"),
        {"role":"user", "content":"a follow-up"}, dict(report(21, "quoted"), role="user"),
        dict(report(22, "notice"), content="delivery troubleshooting"),
    ]
    registry("research", messages=[report(16, "Research result", profile="research")])
    status, payload, headers = feed.handle(None)
    rows = payload["findings"]
    assert status == 200 and headers["Cache-Control"] == "private, no-store"
    assert len(rows) == 12
    assert [r["body"] for r in rows[:3]] == ["Research result", "Corrected", "Report 14"]
    assert rows[-1]["body"] == "Report 5"
    assert rows[0]["bot"] == "Research" and rows[0]["session_id"] == "chat-research"
    assert all(set(r) == {"id", "chatted", "session_id", "run_at", "at", "body", "profile", "bot"} for r in rows)


def test_only_owned_current_readable_chats(registry, monkeypatch):
    registry("sales")
    registry("other-person", owner="someone@example.test")
    registry("other-entry", listed="someone@example.test")
    registry("revoked")
    registry("archived", archived=True)
    registry("stale", cron_job={"kind":"scout","job_id":"other","profile":"stale"})
    registry("ordinary", cron_job={"job_id":"daily","profile":"ordinary"})
    registry("removed-project", project_shared=True, project_id="missing")
    monkeypatch.setattr("api.models.load_projects", lambda _migrate: [])
    assert [r["profile"] for r in feed.handle(None)[1]["findings"]] == ["sales"]
    monkeypatch.setattr(routes, "_is_isolated_profile_mode", lambda: True)
    monkeypatch.setattr(routes, "_session_visible_to_active_profile", lambda profile, _: profile == "other-person")
    assert feed.handle(None)[1]["findings"] == []
    monkeypatch.setattr(feed, "request_owner_email", lambda _: None)
    assert feed.handle(None)[1]["findings"] == []


def test_rechecks_owner_on_full_chat(registry, monkeypatch):
    session = registry("sales")
    monkeypatch.setattr(feed, "get_session_for_scan", lambda _: SimpleNamespace(**{**vars(session), "owner_email":"changed@example.test"}))
    assert feed.handle(None)[1]["findings"] == []


def test_unavailable_registry_is_distinct_from_no_deliveries(registry):
    assert feed.handle(None)[1]["findings"] == []
    for data in ["{", json.dumps({"chats": []})]:
        cron_bots._chats_path().write_text(data)
        assert feed.handle(None)[0] == 503


def test_transcript_redaction_applies_to_dashboard(registry):
    synthetic_key = "sk-ant-api03-" + "A" * 40
    registry("sales", messages=[report(4, f"Sample token={synthetic_key}")])
    body = feed.handle(None)[1]["findings"][0]["body"]
    assert "Sample" in body and synthetic_key not in body


def test_watch_inbox_includes_owned_task_and_scout_reports(registry, monkeypatch):
    monkeypatch.setattr(cron_bots, "store_homes", lambda: [(p,p) for p in ("sales","daily","other")])
    monkeypatch.setattr(cron_bots, "read_store_jobs", lambda _: [{"id":"daily","owner_email":ME}])
    registry("sales")
    registry("daily", cron_job={"job_id":"daily","profile":"daily"})
    registry("other", owner="other@example.test")
    rows = feed.handle(None, watch=True)[1]["findings"]
    assert {(row["kind"], row["profile"]) for row in rows} == {("scout", "sales"), ("task", "daily")}

def test_watch_uses_current_job_and_personal_popup_levels(registry, monkeypatch):
    from api import cron_notifications
    scopes = {"all":"all", "off":"off", "quiet":"quiet", "failed":"failures", "muted":"all"}
    monkeypatch.setattr(cron_notifications, "_admin_override_enabled", lambda: False)
    monkeypatch.setattr(cron_notifications, "viewer_notify_level",
                        lambda viewer, jid: "quiet" if jid == "muted" else None)
    monkeypatch.setattr(cron_bots, "store_homes", lambda: [(p,p) for p in scopes])
    monkeypatch.setattr(cron_bots, "read_store_jobs", lambda p: [
        {"id":p, "owner_email":ME, "notify":{"in_app":scopes[p], "delivery":"all"}}])
    for p in [*scopes, "deleted"]:
        registry(p, job=p, messages=[report(1,"Success",job=p,profile=p),
                                     report(2,"Problem","error",job=p,profile=p)])
    assert {(r["profile"],r["body"]) for r in feed.handle(None, watch=True)[1]["findings"]} == {
        ("all","Success"), ("all","Problem"), ("failed","Problem")}

def test_runs_skipped_by_the_scout_gate_are_not_updates(registry):
    skipped = ("# Cron Job: Scout\n\n**Job ID:** daily\n**Run Time:** 2026-12-26 16:30:08\n\n"
               "Script gate returned `wakeAgent=false` — agent skipped.\n")
    quoted = "The log said: Script gate returned `wakeAgent=false` — agent skipped."
    registry("sales", messages=[report(1, "Real finding", profile="sales"), report(2, skipped, profile="sales"),
                                report(3, quoted, profile="sales")])
    assert [r["body"] for r in feed.handle(None)[1]["findings"]] == [quoted, "Real finding"]
    assert [r["body"] for r in feed.handle(None, scouts=True)[1]["findings"]] == [quoted]
    assert feed.delivery.output_is_silent(skipped)
    assert not feed.delivery.output_is_silent(skipped + "\n## Response\n\nReal finding")


def test_watch_origin_chat_uses_per_run_status_and_hides_old_empty_ticks(registry, monkeypatch):
    from api import cron_notifications
    profile = "sales"
    origin = registry(profile, cron_job=None)
    monkeypatch.setattr(cron_bots, "store_homes", lambda: [(profile, profile)])
    job = {"id":"origin", "owner_email":ME, "origin":{"platform":"webui","chat_id":origin.session_id},
           "notify":{"in_app":"all","delivery":"all"}}
    monkeypatch.setattr(cron_bots, "read_store_jobs", lambda p: [job])
    monkeypatch.setattr(cron_notifications, "viewer_notify_level", lambda *_: None)
    silent = ("# Cron Job: Check\n\n**Job ID:** origin\n**Run Time:** now\n"
              "**Mode:** no_agent (script)\n**Status:** silent (empty output)")
    success = report(3, "Real finding", job="origin")
    failure = report(4, "Delivery problem", job="origin")
    failure["cron_delivery"]["delivery_failed"] = True
    origin.messages = [success, report(2, silent, job="origin"), failure, report(5,"Different job")]
    assert [r["body"] for r in feed.handle(None, watch=True)[1]["findings"]] == ["Delivery problem","Real finding"]
    job["notify"]["in_app"] = "failures"
    assert [r["body"] for r in feed.handle(None, watch=True)[1]["findings"]] == ["Delivery problem"]
    job["owner_email"] = "other@example.test"
    assert feed.handle(None, watch=True)[1]["findings"] == []


def test_org_groups_by_responsible_bot_and_kind_with_original_chat(registry, monkeypatch):
    jobs = {
        "sales": {"id":"daily", "assigned_bot":"adviser", "owner_email":ME, "name":"Check"},
        "research": {"id":"daily", "assigned_bot":"adviser", "owner_email":ME, "managed_by":"scout"},
        "private": {"id":"daily", "assigned_bot":"revoked", "owner_email":ME},
        "disabled": {"id":"daily", "owner_email":ME, "notify":{"in_app":"off"}},
    }
    monkeypatch.setattr(cron_bots, "store_homes", lambda: [(p, p) for p in jobs])
    monkeypatch.setattr(cron_bots, "read_store_jobs", lambda p: [jobs[p]])
    for profile in jobs:
        registry(profile, messages=[report(d, "Result", profile=profile) for d in range(1, 12)],
                 cron_job={"job_id":"daily", "profile":profile, "kind":"scout" if profile == "research" else "task"})
    rows = feed.handle(None, org=True)[1]["findings"]
    assert len(rows) == 2 * feed.ORG_PER_KIND
    assert {r["responsible"] for r in rows} == {"adviser"}
    assert {r["bot"] for r in rows} == {"Adviser"}
    assert {r["kind"] for r in rows} == {"task", "scout"}
    assert {r["session_id"] for r in rows} == {"chat-sales", "chat-research"}
    assert all(r["session_id"] == "chat-" + r["profile"] for r in rows)
    assert rows[0]["at"] >= rows[-1]["at"]
    assert {r["job_name"] for r in rows if r["kind"] == "task"} == {"Check"}


def test_org_origin_chat_respects_participation_and_records_delivery_failure(registry, monkeypatch):
    chat = registry("group", cron_job=None, bot_participants=["sales"])
    job = {"id":"origin", "owner_email":ME, "assigned_bot":"adviser",
           "origin":{"platform":"webui", "chat_id":chat.session_id}, "notify":{"in_app":"failures"}}
    monkeypatch.setattr(cron_bots, "store_homes", lambda: [("sales","sales")])
    monkeypatch.setattr(cron_bots, "read_store_jobs", lambda _: [job])
    failed = report(2, "Delivery failed", job="origin")
    failed["cron_delivery"].update(delivery_failed=True, job_name="Morning check")
    chat.messages = [report(1, "OK", job="origin"), failed]
    row, = feed.handle(None, org=True)[1]["findings"]
    assert (row["status"], row["profile"], row["responsible"], row["job_name"]) == ("error", "group", "adviser", "Morning check")
    chat.bot_participants = []
    assert feed.handle(None, org=True)[1]["findings"] == []


def test_org_task_without_chat_requires_task_access_and_obeys_quiet_runs(registry, monkeypatch, tmp_path):
    from api import cron_scope
    from api.governance import enforce

    monkeypatch.setattr(enforce, "identity_has_permission", lambda *_: True)
    monkeypatch.setattr(cron_scope, "caller_sees_cron_profile", lambda *_, **__: True)
    monkeypatch.setattr(delivery, "delivery_state_for_job", lambda *_: ("delivered", None))
    monkeypatch.setattr(cron_bots, "store_homes", lambda: [("sales", tmp_path)])
    job = {"id":"external", "name":"Summary", "owner_email":ME, "assigned_bot":"research",
           "last_status":"ok", "last_run_at":"2026-10-01T12:00:00Z", "deliver":"email",
           "notify":{"in_app":"all", "delivery":"all"}}
    monkeypatch.setattr(cron_bots, "read_store_jobs", lambda _: [job])
    row, = feed.handle(None, org=True)[1]["findings"]
    assert (row["session_id"], row["responsible"], row["job_id"], row["status"]) == ("", "research", "external", "ok")
    assert feed.handle(None, watch=True)[1]["findings"] == []
    monkeypatch.setattr(cron_scope, "caller_sees_cron_profile", lambda *_, **__: False)
    assert feed.handle(None, org=True)[1]["findings"] == []
    monkeypatch.setattr(cron_scope, "caller_sees_cron_profile", lambda *_, **__: True)
    job["notify"]["in_app"] = "off"
    assert feed.handle(None, org=True)[1]["findings"] == []
    job["notify"]["in_app"] = "all"
    output = tmp_path / "cron/output/external"
    output.mkdir(parents=True)
    (output / "result.md").write_text("## Response\n[SILENT]")
    assert feed.handle(None, org=True)[1]["findings"] == []
    monkeypatch.setattr(enforce, "identity_has_permission", lambda *_: False)
    job["last_status"] = "error"
    assert feed.handle(None, org=True)[1]["findings"] == []


def test_quiet_scout_is_readable_in_org_without_creating_a_notification(registry, monkeypatch):
    jobs = {"sales":{"id":"daily", "owner_email":ME, "assigned_bot":"editor", "notify":{"in_app":"off"}},
            "secret":{"id":"daily", "owner_email":ME, "assigned_bot":"revoked"}}
    monkeypatch.setattr(cron_bots, "store_homes", lambda: [(p,p) for p in jobs])
    monkeypatch.setattr(cron_bots, "read_store_jobs", lambda home: [jobs[home]])
    registry("sales")
    registry("secret")
    registry("other", owner="other@example.test")
    payload = feed.handle(None, org=True)[1]
    assert payload["findings"] == []
    report, = payload["scout_findings"]
    assert (report["kind"], report["responsible"], report["profile"], report["body"]) == ("scout", "editor", "sales", "sales")
    assert all(r["profile"] != "sales" for r in feed.handle(None, watch=True)[1]["findings"])


def test_latest_per_scout_preserves_older_jobs_and_permissions(registry, monkeypatch):
    monkeypatch.setattr(cron_bots, "store_homes", lambda: [])
    registry("sales", messages=[report(day, f"Report {day}") for day in range(1, 16)])
    registry("quiet")
    registry("revoked")
    registry("unowned", owner="other@example.test")
    assert all(r["profile"] == "sales" for r in feed.handle(None)[1]["findings"])
    rows = feed.handle(None, scouts=True)[1]["findings"]
    assert [(r["profile"], r["body"]) for r in rows] == [("sales", "Report 15"), ("quiet", "quiet")]
    assert all(r["kind"] == "scout" for r in rows)


def test_recent_pages_stable_across_ties_new_runs_and_revocations(registry, monkeypatch):
    monkeypatch.setattr(feed, "HOME_LIMIT", 2)
    sales = registry("sales", messages=[report(1, "First"), report(2, "Second"), report(3, "Third")])
    registry("research", messages=[report(2, "Also second", profile="research")])
    first = feed.handle(None)[1]
    assert [r["body"] for r in first["findings"]] == ["Third", "Second"]
    sales.messages.append(report(4, "New"))
    second = feed.handle(None, before=first["next_before"])[1]
    assert [r["body"] for r in second["findings"]] == ["Also second", "First"]
    assert "next_before" not in second
    sales.archived = True
    assert [r["body"] for r in feed.handle(None, before=first["next_before"])[1]["findings"]] == ["Also second"]
    assert feed.handle(None, before="invalid")[0] == 400


def test_status_only_failure_explains_the_run_without_leaking_logs(tmp_path, monkeypatch):
    from api import cron_notifications as notify
    monkeypatch.setattr(delivery, "delivery_state_for_job", lambda *_: ("muted", None))
    job = dict(id="test", name="Preflight", last_run_at="2026-10-01T12:00:00Z",
               last_status="error", failure_streak=12, script="buffer-prepublication/run.sh",
               last_error='Script exited with code 1\nstderr:\nTransportError: Unresolved operation in ledger\n'
                          'stdout:\n{"reconciliation_required": 1, "token":"sensitive-data"}')
    args = (job, tmp_path, {"store":"sales"}, {True:False, False:True}, {})
    row = feed._task_notice(*args)
    assert row["body"] == ""
    assert row["failure"] == {"reason":"review_pending", "count":1, "exit":1, "streak":12, "only_failures":True}
    assert "sensitive-data" not in repr(row)
    data = notify.decorate_completion({"status":"error"}, job)
    assert dict(data["failure"], only_failures=True) == row["failure"]
    assert "sensitive-data" not in repr(data)
    assert notify.decorate_completion({"status":"error"}, job)["failure_key"] == data["failure_key"]
    job["last_error"] = 'FileNotFoundError: /private/sensitive-data'
    other = notify.decorate_completion({"status":"error"}, job)
    assert other["failure_key"] != data["failure_key"]
    assert other["failure"]["reason"] == "missing_file"
    assert "sensitive-data" not in repr(other)
    job["last_status"] = "ok"
    assert "failure" not in notify.decorate_completion({"status":"ok"}, job)
    monkeypatch.setattr(delivery, "delivery_state_for_job", lambda *_: ("failed", "error"))
    assert feed._task_notice(*args)["failure"] == {"reason":"delivery", "only_failures":True}
    args[3][True] = True
    assert feed._task_notice(*args)["failure"] == {"reason":"delivery"}
    assert notify.failure_info({"last_error":"line 403, in main"}) == {"reason":"unknown"}
    assert notify.failure_info({"last_error":"HTTP 403"}) == {"reason":"access"}


def test_success_summary_bound_to_exact_job_and_run(tmp_path, monkeypatch):
    from api import cron_notifications as notify
    monkeypatch.setattr(delivery, "delivery_state_for_job", lambda *_: ("muted", None))
    job = dict(id="test", last_run_at="2026-10-01T12:00:00+02:00", next_run_at="2026-10-01T12:01:00+02:00",
               last_status="ok", script="buffer-prepublication/run.sh")
    args = (job, tmp_path, {"store":"sales"}, {True:True, False:True}, {})
    text = ('# Cron Job: Check\n**Job ID:** test\n**Run Time:** 2026-10-01 12:00:00\n'
            '**Mode:** no_agent (script)\n\n---\n\n{"live":true,"reconciliation_required":0,'
            '"next_inventory":"2026-10-01T11:00:00Z","private":"hidden"}')
    monkeypatch.setattr(delivery, "latest_output_text", lambda *a: text)
    row = feed._task_notice(*args)
    assert row["review"]["next_inventory"] == "2026-10-01T11:00:00+00:00"
    assert row["next_run"] == job["next_run_at"]
    assert row["status"] == "ok" and "hidden" not in repr(row)
    monkeypatch.setattr(notify, "_cron_output_dir", lambda: tmp_path/"cron/output")
    recent = notify.decorate_completion({"status":"ok"}, job)
    assert recent["review"] == row["review"]
    text = text.replace("12:00:00", "11:59:00")
    assert "review" not in feed._task_notice(*args)
    text = text.replace("11:59:00", "12:00:00").replace("ID:** test","ID:** other")
    assert "review" not in feed._task_notice(*args)
    args[3][True] = False
    assert feed._task_notice(*args) is None


def test_recent_uses_owning_bot_for_silent_success(tmp_path, monkeypatch):
    from api import cron_notifications as notify
    monkeypatch.setattr(cron_bots, "home_for_profile", lambda profile: tmp_path / profile)
    monkeypatch.setattr(notify, "_cron_output_dir", lambda: tmp_path / "other" / "cron/output")
    def output(folder, stamp):
        return "[SILENT]" if folder == tmp_path / "sales/cron/output/abc" else "new result"
    monkeypatch.setattr(delivery, "latest_output_text", output)
    job = dict(id="abc", owner_profile="sales", last_run_at="2026-10-12T10:00:00Z",
               notify={"in_app":"all", "delivery":"off"})
    recent = notify.decorate_completion({"status":"ok"}, job)
    assert recent["silent"] and not recent["toast"]
    assert notify.decorate_completion({"status":"error"}, job)["toast"]


@pytest.mark.parametrize("script,error,reason", [
    ("motta_booking_cron.py", "Script exited with code 1\nstdout:\nMotta blokkade: Behandeling/prijs/duur/formulieren gewijzigd; eerst beoordelen.", "booking_changed"),
    ("", "Vandaag is er geen blog live gegaan: gaanweuit.nl is nog steeds geschorst", "domain_suspended"),
    ("", "os.chdir(root)\nFileNotFoundError: [Errno 2] No such file or directory: '/private'", "missing_folder"),
    ("", 'RuntimeError: linkup failed: {"code": "INSUFFICIENT_CREDITS", "action": "list_inbox"}', "inbox_credits"),
    ("", "Lovable API error: 503 database_paused", "cloud_paused"),
    ("", "InvalidGrant: invalid_grant", "sign_in"),
    ("", "HTTP Error 429: Too Many Requests", "rate_limit"),
    ("", "urllib.error.URLError: <urlopen error [Errno -2] Name or service not known>", "address"),
    ("", "ValueError: Partial run cannot commit scan state", "partial_scan"),
    ("", "AttributeError: 'str' object has no attribute 'get'", "invalid_format"),
    ("", "Job for sample.service failed\nJSONDecodeError: Expecting value", "invalid_json"),
    ("buffer-prepublication/run.sh", "TransportError: Unresolved operation in ledger [chat_timeout]", "review_chat_timeout"),
    ("buffer-prepublication/run.sh", "TransportError: Unresolved operation in ledger [mutation]", "review_change"),
    ("", "Script exited with code 1\nstdout:\nMotta blokkade: Behandeling/prijs/duur/formulieren gewijzigd; eerst beoordelen.", "exit"),
])
def test_failure_reason_does_not_expose_arbitrary_text(script, error, reason):
    from api import cron_notifications as notify
    job = dict(id="test", script=script, last_status="error", last_error=error+"\nsecret@example.test")
    info = notify.decorate_completion({"status":"error"}, job)["failure"]
    assert info["reason"] == reason
    assert "secret" not in repr(info)


def test_build_sync_requires_same_store_and_same_run(tmp_path, monkeypatch):
    import os
    from api import cron_notifications as notify
    stamp = "2026-10-12T10:00:00Z"
    job = dict(id="sync", script="build_engine_actions_sync_job.sh", last_status="error",
               last_run_at=stamp, last_error="Script exited with code 1", owner_profile="sales")
    monkeypatch.setattr(cron_bots, "home_for_profile", lambda profile: tmp_path / profile)
    monkeypatch.setattr(delivery, "delivery_state_for_job", lambda *_: ("muted", None))
    home = tmp_path / "sales"
    log = home / "state/build_engine_actions_sync.err"
    log.parent.mkdir(parents=True)
    log.write_text("RuntimeError: onverwacht antwoord: Lovable API error: 503 database_paused: private\n")
    now = delivery.parse_run_at(stamp).timestamp()
    os.utime(log, (now, now))
    row = feed._task_notice(job, home, {"store":"sales"}, {True:True, False:True}, {})
    assert row["failure"] == {"reason":"projects_paused", "exit":1}
    def recent():
        return notify.decorate_completion({"status":"error"}, job)["failure"]
    assert recent() == row["failure"]
    job["owner_profile"] = "other"
    assert recent()["reason"] == "exit"
    job["owner_profile"] = "sales"
    os.utime(log, (now-600, now-600))
    assert recent()["reason"] == "exit"
    with log.open("a") as out:
        out.write("ValueError: unrelated\n")
    os.utime(log, (now, now))
    assert recent()["reason"] == "exit"
