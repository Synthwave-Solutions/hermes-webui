"""Backlog ideas from a person's own work, and above all: only from their own work (api/studio_proposals.py)."""
from __future__ import annotations

import json
import re
import threading
import time
from collections import OrderedDict

import pytest

import api.cron_bots as cron_bots
import api.cron_webui_delivery as delivery
import api.models as models
import api.org_structure as org
import api.studio as studio
import api.studio_library as lib
import api.studio_proposals as ideas
import api.studio_store as store
from api.governance.models import GovernancePolicy

ME = "tom.bakkers@example.com"
OTHER = "eve@example.com"
ADMIN = "boss@example.com"
TEAM = "finance/debiteuren"
DAY = 86400


@pytest.fixture
def env(monkeypatch, tmp_path):
    import api.config as config
    import api.routes as routes

    state = tmp_path / "state"
    (state / "sessions").mkdir(parents=True)
    monkeypatch.delenv("SP_STUDIO_PROPOSALS", raising=False)
    monkeypatch.setattr(config, "STATE_DIR", state)
    monkeypatch.setattr(models, "SESSION_DIR", state / "sessions")
    monkeypatch.setattr(models, "SESSION_INDEX_FILE", state / "sessions" / "_index.json")
    monkeypatch.setattr(models, "SESSIONS", OrderedDict())
    policy = GovernancePolicy(bootstrap_admins=(ADMIN,), installation_kind="hq")
    monkeypatch.setattr(org, "_policy", lambda: policy)
    admin = org.scope_for(ADMIN, policy=policy)
    org.apply(admin, {"op": "department.save", "key": "finance", "name": "Finance"})
    org.apply(admin, {"op": "team.save", "department": "finance", "name": "Debiteuren", "members": [ME]})
    org.apply(admin, {"op": "department.save", "key": "sales", "name": "Sales"})
    org.apply(admin, {"op": "team.save", "department": "sales", "name": "Inside", "members": [OTHER]})
    monkeypatch.setattr(routes, "_chat_profile_target_allowed", lambda handler, profile: profile != "revoked")
    monkeypatch.setattr(routes, "_is_isolated_profile_mode", lambda: False)
    monkeypatch.setattr(cron_bots, "bot_label", lambda profile: profile.title())
    monkeypatch.setattr(studio, "_ask_json", lambda system, user: pytest.fail("the model was asked"))
    return policy


@pytest.fixture
def tom(env):
    return org.scope_for(ME, policy=env)


def chat(sid, title, first="", *, owner=ME, index=None, days=1, **extra):
    """A stored chat. ``index`` changes only the index row, as when the index lags behind the chat."""
    at = time.time() - days * DAY
    session = models.Session(session_id=sid, title=title, owner_email=owner, profile=extra.pop("profile", "default"), created_at=at, updated_at=at,
                             messages=extra.pop("messages", None) or [{"role": "user", "content": first or title, "timestamp": at}], **extra)
    session.save(touch_updated_at=False, skip_index=True)
    path = models.SESSION_INDEX_FILE
    rows = json.loads(path.read_text()) if path.exists() else []
    path.write_text(json.dumps([*rows, session.compact() | (index or {})]))
    return session


def scout(bot, *bodies, owner=ME, listed=ME, **extra):
    """A Scout's own chat with its delivered reports."""
    job = {"id": "scout-" + bot, "name": "Scout", "managed_by": "scout"}
    messages = []
    for day, body in enumerate(bodies, 1):
        run_at = f"2026-12-{day:02}T07:00:00Z"
        messages.append({"role": "assistant", "content": delivery.build_update_text(job | {"last_run_at": run_at}, body=body, run_ok=True, run_error=None),
                         "cron_delivery": {"job_id": job["id"], "profile": bot, "run_at": run_at, "status": "ok"}})
    chat("sc" + bot, "Scout van " + bot, owner=owner, profile=bot, messages=messages, cron_job={"job_id": job["id"], "profile": bot, "kind": "scout"}, **extra)
    chats = cron_bots._load_chats()
    chats["chats"][cron_bots._chat_key(job["id"], bot)] = {"session_id": "sc" + bot, "owner_email": listed}
    cron_bots._save_chats(chats)


def wait():
    for thread in threading.enumerate():
        if thread.name == "studio-proposals":
            thread.join(5)
            assert not thread.is_alive()


def idea(title, sources, **extra):
    return {"title": title, "pain": "Kost elke week tijd", "why": "Dan is het klaar", "goal": "Op tijd klaar", "impact": 4, "effort": 2,
            "building_block": "task", "sources": sources} | extra


def asked(monkeypatch, *rows, answer=None):
    calls = []

    def fake(system, user):
        assert "Haal verbeterideeen uit terugkerend werk" in system
        calls.append(user)
        return {"ideas": list(rows)} if answer is None else answer

    monkeypatch.setattr(studio, "_ask_json", fake)
    return calls


def refreshed(view):
    """What the person sees once the search they opened the page for is done."""
    ideas.proposals(view, None)
    wait()
    return ideas.proposals(view, None)


def titles(result):
    return [i["title"] for i in result["items"]]


def age(view, **fields):
    store.change(ideas._path(view.email), {}, lambda data: data.update(fields))


def three_chats():
    for n in range(1, 4):
        chat(f"own{n}", f"Omzetoverzicht week {n}", "Maak het overzicht van de omzet")


# ── Privacy: what never reaches the model, and never the result ──────────────

FOREIGN = {
    "another person's chat": dict(owner=OTHER),
    "a chat without an owner in the index": dict(owner=OTHER, index={"owner_email": None}),
    "a chat with a colleague in it": dict(participants=[OTHER]),
    "a chat shared by link": dict(share_token="tok"),
    "a chat of a shared project": dict(project_shared=True, project_id="p1"),
    "a task's own chat": dict(cron_job={"job_id": "j1", "profile": "default"}),
    "a run of a scheduled task": dict(source_tag="cron"),
    "a run of a scheduled task, other field": dict(session_source="cron"),
    "a side task a bot started": dict(source_tag="subagent"),
    "a copy left by compression": dict(pre_compression_snapshot=True),
    "a chat with a bot this person may not use anymore": dict(profile="revoked"),
    "an old chat": dict(days=31),
    # The index lags behind: it still says the chat is private and Tom's.
    "stale index, other owner": dict(owner=OTHER, index={"owner_email": ME}),
    "stale index, colleague added": dict(participants=[OTHER], index={"participants": []}),
    "stale index, shared by link": dict(share_token="tok", index={"share_token": None}),
    "stale index, moved to a project": dict(project_shared=True, project_id="p1", index={"project_shared": False}),
    "stale index, became a task chat": dict(cron_job={"job_id": "j1", "profile": "default"}, index={"cron_job": None}),
    "stale index, other bot": dict(profile="revoked", index={"profile": "default"}),
}


@pytest.mark.parametrize("case", FOREIGN)
def test_only_chats_of_this_person_alone_reach_the_model(env, tom, monkeypatch, case):
    three_chats()
    chat("foreign", "GEHEIMTITEL", "GEHEIMREGEL", **FOREIGN[case])
    calls = asked(monkeypatch, idea("Omzetoverzicht elke week klaarzetten", [1, 2, 3]))
    out = refreshed(tom)
    assert len(calls) == 1 and "Omzetoverzicht week 3" in calls[0]
    assert "GEHEIM" not in calls[0] and "GEHEIM" not in json.dumps(out)
    assert titles(out) == ["Omzetoverzicht elke week klaarzetten"]


def test_a_chat_that_a_task_reports_in_is_left_out_by_the_registry_too(tom, monkeypatch):
    three_chats()
    chat("foreign", "GEHEIMTITEL", "GEHEIMREGEL")           # the chat itself does not say it belongs to a task
    cron_bots._save_chats({"chats": {cron_bots._chat_key("j1", "default"): {"session_id": "foreign", "owner_email": ME}}})
    calls = asked(monkeypatch)
    refreshed(tom)
    assert len(calls) == 1 and "GEHEIM" not in calls[0]


def test_an_unreadable_registry_stops_the_search(tom, monkeypatch):
    three_chats()
    cron_bots._chats_path().write_text("{")
    assert refreshed(tom)["state"] == "failed"              # the model fake fails the test when it is asked


def test_a_missing_index_is_not_the_same_as_no_chats(tom, monkeypatch):
    three_chats()
    asked(monkeypatch, idea("Omzetoverzicht elke week klaarzetten", [1, 2, 3]))
    before = refreshed(tom)["items"]
    models.SESSION_INDEX_FILE.unlink()
    ideas.refresh(tom, None)
    wait()
    out = ideas.proposals(tom, None)
    assert out["state"] == "failed" and out["items"] == before


def test_an_admin_gets_ideas_from_their_own_chats_only(env, monkeypatch):
    three_chats()
    boss = org.scope_for(ADMIN, policy=env)
    assert boss.scope == org.SCOPE_ALL
    assert titles(refreshed(boss)) == []                    # and the model was never asked about Tom's chats


def test_only_the_persons_own_scout_reports(env, tom, monkeypatch):
    scout("mine", "Terugkerend: offertes nabellen", "Weer drie offertes zonder antwoord")
    scout("theirs", "GEHEIM rapport", owner=OTHER, listed=OTHER)
    scout("taken", "GEHEIM rapport", owner=OTHER)           # the registry lags behind the chat
    scout("listed", "GEHEIM rapport", listed=OTHER)
    scout("revoked", "GEHEIM rapport")
    scout("shared", "GEHEIM rapport", project_shared=True, project_id="gone")
    calls = asked(monkeypatch, idea("Offertes nabellen voorbereiden", [1, 2]))
    out = refreshed(tom)
    assert "offertes nabellen" in calls[0] and "GEHEIM" not in calls[0] + json.dumps(out)
    assert [(i["source"], i["evidence_count"], i["evidence_label"]) for i in out["items"]] == [("scout", 2, "Mine")]


def test_ideas_from_a_bots_reports_go_away_with_the_access_to_that_bot(tom, monkeypatch):
    import api.routes as routes

    scout("hrbot", "Terugkerend: verzuimgesprekken plannen")
    asked(monkeypatch, idea("Verzuimgesprekken voorbereiden", [1]))
    item, = refreshed(tom)["items"]
    assert "bots" not in item                               # what the server remembers for this check stays there
    monkeypatch.setattr(routes, "_chat_profile_target_allowed", lambda handler, profile: profile != "hrbot")
    assert ideas.proposals(tom, None)["items"] == []
    with pytest.raises(KeyError):
        ideas.keep(tom, None, {"id": item["id"], "team": TEAM})
    assert lib.backlog_items() == []


def test_secrets_and_long_texts_are_cut_before_the_model_sees_them(tom, monkeypatch):
    secret = "sk-ant-api03-" + "A" * 30
    three_chats()
    chat("own4", f"Sleutel {secret}", "x")
    scout("mine", f"Sleutel {secret} " + "woord " * 400 + "STAART", *[f"Rapport {n}" for n in range(2, 16)])
    scout("long", "woord " * 400 + "STAART")
    calls = asked(monkeypatch)
    refreshed(tom)
    assert secret not in calls[0] and "STAART" not in calls[0]
    reports = calls[0].split("Rapporten:")[1].strip().splitlines()
    assert len(reports) == 12 and max(map(len, reports)) < 920


def test_messages_a_task_put_in_a_chat_are_not_the_persons_words(tom, monkeypatch):
    three_chats()
    chat("own4", "Dagstart", messages=[{"role": "user", "content": "GEHEIM uitkomst", "cron_context": {"job_id": "j"}},
                                       {"role": "user", "content": "GEHEIM levering", "cron_delivery": {"job_id": "j"}},
                                       {"role": "user", "content": "Wat staat er vandaag open?"}])
    calls = asked(monkeypatch)
    refreshed(tom)
    assert "Dagstart | Wat staat er vandaag open?" in calls[0] and "GEHEIM" not in calls[0]


def test_at_most_120_chats_newest_first(tom, monkeypatch):
    for n in range(125):
        chat(f"c{n:03}", f"Titel nummer {n:03}", days=1 + n / 10)
    calls = asked(monkeypatch)
    refreshed(tom)
    lines = re.findall(r"^\d+\. (Titel nummer \d+)$", calls[0], re.M)
    assert len(lines) == 120 and lines[0] == "Titel nummer 000" and lines[-1] == "Titel nummer 119"


def test_names_of_colleagues_and_addresses_never_come_back_in_an_idea(tom, monkeypatch):
    three_chats()
    asked(monkeypatch, idea("Vragen van Eve beantwoorden", [1, 2, 3]), idea("Rapport klaarzetten", [1, 2, 3], why="Dan hoeft Eve niet te wachten"),
          idea("Mail sturen naar klant@example.org", [1, 2, 3]), idea("Weekcijfers van Tom verzamelen", [1, 2, 3]))
    assert titles(refreshed(tom)) == ["Weekcijfers van Tom verzamelen"]


# ── Evidence and cleaning ────────────────────────────────────────────────────

def test_an_idea_from_chats_needs_three_different_ones(tom, monkeypatch):
    three_chats()
    scout("mine", "Rapport")                                # numbers 1 to 3 are chats, 4 is the report
    asked(monkeypatch, idea("Alpha rapportage maken", [1, 2]), idea("Bravo rapportage maken", [1, 1, 2, "2"]), idea("Charlie rapportage maken", [1, 2, 99, 0, -1, True, None]),
          idea("Delta rapportage maken", "1, 2, 3"), idea("Echo planning maken", ["1", 2, 3, 3]), idea("Foxtrot overzicht maken", [1, 4]), idea("Golf agenda maken", []))
    out = {i["title"]: (i["source"], i["evidence_count"]) for i in refreshed(tom)["items"]}
    assert out == {"Echo planning maken": ("chats", 3), "Foxtrot overzicht maken": ("scout", 1)}


def test_every_field_is_cleaned_and_five_ideas_is_the_most(tom, monkeypatch):
    three_chats()
    words = ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf"]
    rows = [idea(f"Rapport {w} \u2014 {w}", [1, 2, 3]) for w in words]
    rows[0] |= {"impact": 99, "effort": "veel", "building_block": "raket", "pain": ["lijst"], "why": "x\n" * 900, "extra": "weg"}
    asked(monkeypatch, "onzin", {"title": ""}, *rows)
    out = refreshed(tom)["items"]
    assert len(out) == 5
    first = next(i for i in out if "alpha" in i["title"])
    assert first == {"id": first["id"], "title": "Rapport alpha - alpha", "pain": "", "why": first["why"], "goal": "Op tijd klaar", "impact": 5, "effort": 1,
                     "building_block": "task", "source": "chats", "evidence_count": 3, "evidence_label": ""}
    assert len(first["why"]) <= 300 and "\n" not in first["why"]


@pytest.mark.parametrize("answer", [{}, {"components": []}, {"ideas": "geen"}, {"ideas": None}])
def test_a_garbage_answer_keeps_the_old_ideas_and_waits_a_day(tom, monkeypatch, answer):
    three_chats()
    asked(monkeypatch, idea("Omzetoverzicht elke week klaarzetten", [1, 2, 3]))
    before = refreshed(tom)
    age(tom, generated_at=time.time() - 8 * DAY)
    chat("own4", "Nog een omzetoverzicht")
    calls = asked(monkeypatch, answer=answer)
    out = refreshed(tom)
    assert out["state"] == "failed" and out["items"] == before["items"] and len(calls) == 1
    assert refreshed(tom)["state"] == "failed" and len(calls) == 1          # not again today
    age(tom, claimed_at=time.time() - 25 * 3600)
    refreshed(tom)
    assert len(calls) == 2


# ── When a search runs ───────────────────────────────────────────────────────

def test_a_week_between_searches_and_no_model_without_new_input(tom, monkeypatch):
    three_chats()
    calls = asked(monkeypatch, idea("Omzetoverzicht elke week klaarzetten", [1, 2, 3]))
    out = refreshed(tom)
    assert out["state"] == "done" and out["generated_at"] > time.time() - 60 and len(calls) == 1
    chat("own4", "Nog een omzetoverzicht")
    age(tom, generated_at=time.time() - 6 * DAY)
    refreshed(tom)
    assert len(calls) == 1                                  # new input, but not a week yet
    models.Session.load("own4").path.unlink()
    age(tom, generated_at=time.time() - 8 * DAY)
    out = refreshed(tom)
    assert len(calls) == 1 and out["state"] == "done" and out["generated_at"] > time.time() - 60 and titles(out)     # same input
    chat("own5", "Nog een omzetoverzicht")
    age(tom, generated_at=time.time() - 8 * DAY)
    refreshed(tom)
    assert len(calls) == 2


def test_another_language_is_asked_for_and_gives_a_new_answer(tom, monkeypatch):
    three_chats()
    prompts = []
    monkeypatch.setattr(studio, "_ask_json", lambda system, user: prompts.append(system) or {"ideas": []})
    for lang in ("nl", "nl", "en"):
        ideas.refresh(tom, None, lang)
        wait()
    assert ["eenvoudig Nederlands" in prompts[0], "eenvoudig Engels" in prompts[1]] == [True, True] and len(prompts) == 2


def test_the_person_can_ask_for_a_search_now(tom, monkeypatch):
    three_chats()
    calls = asked(monkeypatch, answer={})
    assert refreshed(tom)["state"] == "failed"
    asked(monkeypatch, idea("Omzetoverzicht elke week klaarzetten", [1, 2, 3]))
    started = ideas.refresh(tom, None)
    assert started["ok"] and started["state"] in ("running", "done")
    wait()
    assert titles(ideas.proposals(tom, None)) == ["Omzetoverzicht elke week klaarzetten"] and len(calls) == 1


def test_one_search_at_a_time_and_a_stuck_one_expires(tom, monkeypatch):
    three_chats()
    gate, entered, calls = threading.Event(), threading.Event(), []

    def slow(system, user):
        calls.append(user)
        entered.set()
        assert gate.wait(5)
        return {"ideas": [idea("Te laat binnengekomen idee", [1, 2, 3])]}

    monkeypatch.setattr(studio, "_ask_json", slow)
    assert ideas.proposals(tom, None)["state"] == "running" and entered.wait(5)
    assert ideas.proposals(tom, None)["state"] == "running" and ideas.refresh(tom, None)["state"] == "running" and len(calls) == 1
    age(tom, claimed_at=time.time() - 16 * 60)
    assert ideas.run_state(store.read(ideas._path(ME), {})) == "failed"
    asked(monkeypatch, idea("Omzetoverzicht elke week klaarzetten", [1, 2, 3]))
    ideas.proposals(tom, None)                              # a run cut off by a restart does not wait a day
    deadline = time.time() + 5
    while ideas.proposals(tom, None)["state"] == "running" and time.time() < deadline:
        time.sleep(0.01)
    gate.set()
    wait()
    assert titles(ideas.proposals(tom, None)) == ["Omzetoverzicht elke week klaarzetten"]


def test_the_off_switch_and_too_little_input(tom, monkeypatch):
    chat("own1", "Omzetoverzicht")
    monkeypatch.setenv("SP_STUDIO_PROPOSALS", "0")
    assert ideas.proposals(tom, None) == {"items": [], "state": "off", "generated_at": None, "team": TEAM}
    assert ideas.refresh(tom, None) == {"ok": True, "state": "off"}
    monkeypatch.delenv("SP_STUDIO_PROPOSALS")
    out = refreshed(tom)                                    # one chat proves nothing: the model fake fails the test when asked
    assert out["state"] == "done" and out["items"] == []


def test_switched_off_only_the_intake_gives_ideas(tom, monkeypatch):
    three_chats()
    intake(ME, {"name": "Agenda plannen"})
    asked(monkeypatch, idea("Omzetoverzicht elke week klaarzetten", [1, 2, 3]))
    assert len(refreshed(tom)["items"]) == 2
    monkeypatch.setenv("SP_STUDIO_PROPOSALS", "0")
    assert titles(ideas.proposals(tom, None)) == ["Agenda plannen"]


# ── Intake ───────────────────────────────────────────────────────────────────

def intake(email, *tasks, **extra):
    (lib._dir() / "people").mkdir(exist_ok=True)
    lib._write(lib._person_file(email), {"tasks": list(tasks)} | extra)


@pytest.fixture
def quiet(monkeypatch):
    monkeypatch.setenv("SP_STUDIO_PROPOSALS", "0")


def test_intake_tasks_become_ideas_unless_they_stay_human(tom, quiet):
    intake(OTHER, {"name": "Geheime taak"})
    intake(ME, {"name": "Weekcijfers verzamelen", "cadence": "weekly", "minutes": 90, "kind": "automate"}, {"name": "Beoordelingen voeren", "kind": "human"},
           {"name": "Klantvragen beantwoorden", "cadence": "adhoc"},
           first_tasks={"personal": True, "tasks": [{"kind": "now", "title": "Lees dit document"}, {"kind": "ongoing", "title": "Zet elke maandag de planning klaar"}]})
    out = ideas.proposals(tom, None)["items"]
    assert titles({"items": out}) == ["Weekcijfers verzamelen", "Klantvragen beantwoorden", "Zet elke maandag de planning klaar"]
    assert out[0] == {"id": out[0]["id"], "title": "Weekcijfers verzamelen", "pain": "Gebeurt wekelijks, ongeveer 90 minuten per keer.", "why": "", "goal": "",
                      "impact": 4, "effort": 2, "building_block": "task", "source": "intake", "evidence_count": 1, "evidence_label": ""}
    assert out[1]["building_block"] == "skill"
    intake(ME, first_tasks={"personal": False, "tasks": [{"kind": "ongoing", "title": "Geef me elke werkdag een overzicht"}]})
    assert ideas.proposals(tom, None)["items"] == []        # the standard card everybody gets


def test_the_sentence_about_the_intake_follows_the_language(tom, quiet):
    intake(ME, {"name": "Weekcijfers verzamelen", "cadence": "weekly", "minutes": 90}, {"name": "Agenda plannen", "cadence": "adhoc"})
    dutch, english = ideas.proposals(tom, None)["items"], ideas.proposals(tom, None, "en")["items"]
    assert [i["pain"] for i in dutch] == ["Gebeurt wekelijks, ongeveer 90 minuten per keer.", "Gebeurt af en toe."]
    assert [i["pain"] for i in english] == ["Happens weekly, about 90 minutes each time.", "Happens now and then."]
    assert [i["id"] for i in dutch] == [i["id"] for i in english]


def test_what_is_already_in_the_backlog_is_not_proposed(env, tom, quiet):
    intake(ME, {"name": "Weekcijfers verzamelen"}, {"name": "Klantvragen beantwoorden"}, {"name": "Agenda plannen"})
    lib.save_item(tom, {"title": "Wekelijks de weekcijfers automatisch verzamelen", "team": TEAM})
    lib.save_item(org.scope_for(OTHER, policy=env), {"title": "Klantvragen beantwoorden", "team": "sales/inside"})      # Tom does not see this one
    assert titles(ideas.proposals(tom, None)) == ["Klantvragen beantwoorden", "Agenda plannen"]


def test_work_that_already_runs_is_not_proposed(tom, quiet):
    intake(ME, {"name": "Weekcijfers verzamelen"}, {"name": "Agenda plannen"})
    assert titles(ideas.proposals(tom, None, "nl", ["Automatisch weekcijfers verzamelen", ""])) == ["Agenda plannen"]


# ── Keep, drop, undo ─────────────────────────────────────────────────────────

def test_keep_moves_one_idea_to_the_backlog_once(env, tom, quiet):
    intake(ME, {"name": "Weekcijfers verzamelen", "cadence": "weekly", "minutes": 90}, {"name": "Klantvragen beantwoorden"})
    out = ideas.proposals(tom, None)
    assert out["team"] == TEAM and lib.backlog_items() == []                    # nothing is shared before the click
    item_id = out["items"][0]["id"]
    with pytest.raises(ValueError):
        ideas.keep(tom, None, {"id": item_id, "team": "no/team"})
    assert lib.backlog_items() == [] and len(ideas.proposals(tom, None)["items"]) == 2
    saved = ideas.keep(tom, None, {"id": item_id, "team": TEAM})["item"]
    assert saved["title"] == "Weekcijfers verzamelen" and saved["team"] == TEAM and saved["owner"] == ME and saved["impact"] == 4 and saved["status"] == "idea" and saved["origin"] == "intake"
    assert ideas.keep(tom, None, {"id": item_id, "team": ""})["item"]["id"] == saved["id"]                    # a double click
    assert len(lib.backlog_items()) == 1 and lib.backlog_items()[0]["team"] == TEAM
    assert titles(ideas.proposals(tom, None)) == ["Klantvragen beantwoorden"]
    lib.save_item(tom, {"id": saved["id"], "delete": True})
    assert titles(ideas.proposals(tom, None)) == ["Klantvragen beantwoorden"]                           # decided once is decided
    with pytest.raises(KeyError):
        ideas.keep(tom, None, {"id": item_id, "team": TEAM})


def test_what_is_kept_is_what_the_person_read(tom, monkeypatch):
    three_chats()
    asked(monkeypatch, idea("Omzetoverzicht elke week klaarzetten", [1, 2, 3]))
    read = refreshed(tom)["items"][0]
    # A new search finds the same work and describes it in other words, while the page is still open.
    data = store.read(ideas._path(ME), {})
    data["items"][0] |= {"pain": "Tom levert te laat", "why": "Anders", "impact": 1}
    store.change(ideas._path(ME), {}, lambda now: now.update(data))
    seen = {key: read[key] for key in ("pain", "why", "goal", "impact", "effort")}
    saved = ideas.keep(tom, None, {"id": read["id"], "team": TEAM, "seen": seen | {"title": "Iets anders", "owner": OTHER, "status": "live"}})["item"]
    assert {key: saved[key] for key in seen} == seen
    assert saved["title"] == read["title"] and saved["owner"] == ME and saved["status"] == "idea"


def test_without_a_clear_team_the_person_has_to_choose(env, quiet):
    admin = org.scope_for(ADMIN, policy=env)
    intake(ADMIN, {"name": "Weekcijfers verzamelen"})
    out = ideas.proposals(admin, None)
    assert out["team"] == ""
    with pytest.raises(ValueError):
        ideas.keep(admin, None, {"id": out["items"][0]["id"]})                        # would show it to everyone without saying so
    assert lib.backlog_items() == []
    assert ideas.keep(admin, None, {"id": out["items"][0]["id"], "team": ""})["item"]["team"] == ""


def test_the_own_team_is_the_default(tom, quiet):
    intake(ME, {"name": "Weekcijfers verzamelen"})
    assert ideas.keep(tom, None, {"id": ideas.proposals(tom, None)["items"][0]["id"]})["item"]["team"] == TEAM


def test_a_dropped_idea_stays_away_in_other_words_until_it_is_undone(tom, monkeypatch):
    three_chats()
    asked(monkeypatch, idea("Omzetoverzicht elke week klaarzetten", [1, 2, 3]))
    item_id = refreshed(tom)["items"][0]["id"]
    assert ideas.drop(tom, {"id": item_id}) == {"ok": True} and ideas.drop(tom, {"id": item_id}) == {"ok": True}
    assert ideas.proposals(tom, None)["items"] == []
    chat("own4", "Nog een omzetoverzicht")
    asked(monkeypatch, idea("OMZETOVERZICHT elke week klaarzetten!", [1, 2, 3]), idea("Wekelijks omzetoverzicht klaarzetten voor het team", [1, 2, 3]),
          idea("Agenda plannen", [1, 2, 3]))
    ideas.refresh(tom, None)
    wait()
    assert titles(ideas.proposals(tom, None)) == ["Agenda plannen"]
    assert ideas.undrop(tom, {"id": item_id}) == {"ok": True}
    assert "OMZETOVERZICHT elke week klaarzetten!" in titles(ideas.proposals(tom, None))


def test_an_idea_that_is_not_offered_anymore_can_still_be_removed(tom, monkeypatch):
    three_chats()
    asked(monkeypatch, idea("Omzetoverzicht elke week klaarzetten", [1, 2, 3]))
    item_id = refreshed(tom)["items"][0]["id"]
    saved = lib.save_item(tom, {"title": "Elke week het omzetoverzicht klaarzetten", "team": TEAM})
    assert ideas.proposals(tom, None)["items"] == []
    with pytest.raises(KeyError):
        ideas.keep(tom, None, {"id": item_id, "team": TEAM})
    assert ideas.drop(tom, {"id": item_id}) == {"ok": True}
    lib.save_item(tom, {"id": saved["id"], "delete": True})
    assert ideas.proposals(tom, None)["items"] == []
    assert ideas.drop(tom, {"id": "gone"}) == {"ok": True} and ideas._decided(store.read(ideas._path(ME), {}), "dropped")["gone"]["title"] == ""


def test_nobody_reaches_someone_elses_ideas(env, tom, quiet):
    intake(ME, {"name": "Weekcijfers verzamelen"})
    item_id = ideas.proposals(tom, None)["items"][0]["id"]
    for other in (OTHER, ADMIN):
        view = org.scope_for(other, policy=env)
        assert ideas.proposals(view, None)["items"] == []
        with pytest.raises(KeyError):
            ideas.keep(view, None, {"id": item_id, "team": ""})
        ideas.drop(view, {"id": item_id})
    assert titles(ideas.proposals(tom, None)) == ["Weekcijfers verzamelen"]
    with pytest.raises(PermissionError):
        ideas.proposals(org.ViewScope(), None)
