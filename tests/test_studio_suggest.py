"""Which playbook belongs to a task: the scorer, the model pass and what is never said (api/studio_suggest.py)."""
from __future__ import annotations

import json
import re
import threading
import time

import pytest

import api.studio as studio
import api.studio_library as lib
import api.studio_store as store
import api.studio_suggest as suggest

ME = "tom.bakkers@example.com"
OTHER = "eve@example.com"


def pb(n, title, summary="", *, trigger="", steps=(), bots=(), skills=(), category=""):
    return {"id": f"pb_{n:012x}", "title": title, "summary": summary, "trigger": trigger, "category": category, "steps": len(steps),
            "flow": [{"title": s, "actor": "bot"} for s in steps], "links": {"bots": list(bots), "tasks": [], "skills": list(skills)}}


BOOKS = [
    pb(1, "Openstaande facturen opvolgen", "Betalingsherinneringen voor klanten die te laat betalen", steps=["Facturen ophalen", "Herinnering schrijven"], bots=["finbot"]),
    pb(2, "Offertes maken voor nieuwe aanvragen", "Van intake naar prijsvoorstel", steps=["Aanvraag lezen", "Prijs berekenen"], category="commercieel"),
    pb(3, "Artikelen schrijven voor de website", "Blogs met een vaste stijl", steps=["Onderwerp kiezen", "Tekst schrijven"], skills=["blog-stijl"]),
    pb(4, "Vergaderingen vastleggen", "Notulen en actiepunten na elk overleg", steps=["Opname uitwerken"]),
]


def job(job_id, name, *, task="", prompt="", **extra):
    return {"id": job_id, "name": name, "value": {"task": task}, "prompt": prompt, "enabled": True, "owner_profile": "default"} | extra


@pytest.fixture(autouse=True)
def env(monkeypatch, tmp_path):
    import api.config as config

    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    (tmp_path / "state").mkdir()
    monkeypatch.setattr(lib, "known_people", lambda: {ME, OTHER, "sales@example.com", "renée.van.dijk@example.com"})
    monkeypatch.setattr(studio, "_ask_json", lambda system, user: pytest.fail("the model was asked"))


def wait():
    for thread in threading.enumerate():
        if thread.name == "studio-suggest":
            thread.join(5)
            assert not thread.is_alive()


def asked(monkeypatch, answer):
    """Fake the model: ``answer(text)`` gives the reply. Returns the list of calls."""
    calls = []

    def fake(system, user):
        assert "Koppel taken aan playbooks" in system
        calls.append(user)
        return answer(user)

    monkeypatch.setattr(studio, "_ask_json", fake)
    return calls


def number_of(text, title):
    return int(re.search(rf"^(\d+)\. {re.escape(title)}", text, re.M).group(1))


def words(jobs, books=BOOKS, linked=(), rejected=(), who=ME):
    return suggest.suggestions(who, jobs, books, set(linked), set(rejected))


def found(result):
    return {i["job_id"]: [(m["id"], m["by"]) for m in i["matches"]] for i in result["items"]}


# ── Words ────────────────────────────────────────────────────────────────────

def test_a_clear_match_is_shown_and_an_unrelated_task_is_not():
    out = words([job("a", "Factuurherinneringen", task="Openstaande facturen opvolgen"), job("b", "Temperatuur in de serverruimte meten")])
    assert found(out) == {"a": [(BOOKS[0]["id"], "words")]}
    match = out["items"][0]["matches"][0]
    assert match == {"kind": "playbook", "id": BOOKS[0]["id"], "title": BOOKS[0]["title"], "why": ["openstaande", "facturen", "opvolgen"],
                     "same_bot": False, "by": "words"}
    assert out["ai"] == {"state": "idle", "at": None, "checked": 0}


def test_compounds_match_without_a_shared_word_and_weak_matches_stay_hidden(monkeypatch):
    tasks = [job("a", "Blogartikelen websiteteksten"), job("b", "Overzicht van klanten")]
    out = words(tasks)
    assert found(out) == {"a": [(BOOKS[2]["id"], "words")]} and out["items"][0]["matches"][0]["why"] == []
    monkeypatch.setattr(suggest, "WORDS_MIN", 0.01)
    assert "b" in found(words(tasks))           # it does look a little like one, but not enough to bother someone


def test_bot_skill_and_category_raise_the_score():
    def score(**extra):
        rows = suggest._rank([job("a", "Overzicht", **extra)], BOOKS, set(), set())["a"]
        return {r["pb"]["id"]: r["score"] for r in rows}

    plain = score()
    assert score(assigned_bot="finbot")[BOOKS[0]["id"]] == pytest.approx(plain[BOOKS[0]["id"]] + 0.12)
    assert score(skills=["marketing/blog-stijl"])[BOOKS[2]["id"]] == pytest.approx(plain[BOOKS[2]["id"]] + 0.08)
    assert score(category="Sales")[BOOKS[1]["id"]] == pytest.approx(plain[BOOKS[1]["id"]] + 0.03)
    everyone = [dict(b, links={"bots": ["default"]}) for b in BOOKS]
    assert suggest._rank([job("a", "Overzicht")], everyone, set(), set())["a"][0]["same_bot"] is False     # the shared bot says nothing


def test_same_bot_is_reported():
    out = words([job("a", "Facturen opvolgen", assigned_bot="finbot")])
    assert out["items"][0]["matches"][0]["same_bot"] is True


def test_tasks_that_never_get_a_suggestion():
    name = "Openstaande facturen opvolgen"
    tasks = [job("linked", name), job("scout", name, managed_by="scout"), job("off", name, enabled=False), job("paused", name, state="paused"),
             *(job(c, name, category=c.title()) for c in ("platform", "family", "trading")), job("ok", name), {"name": name}]
    assert set(found(words(tasks, linked=["linked"]))) == {"ok"}
    assert found(words([job("ok", name)], rejected=[("ok", BOOKS[0]["id"])])) == {}
    assert found(words([job("other", name)], rejected=[("ok", BOOKS[0]["id"])])) != {}


def test_at_most_three_matches_best_first():
    books = [pb(n, "Facturen opvolgen" + extra) for n, extra in enumerate(("", " klant", " klant bank", " klant bank land", " klant bank land auto"), 1)]
    out = words([job("a", "Facturen opvolgen")], books)
    assert [m["id"] for m in out["items"][0]["matches"]] == [b["id"] for b in books[:3]]


def test_why_never_quotes_the_prompt_or_names_a_person():
    books = [pb(1, "Facturen opvolgen", "Renée en Dijk bellen de debiteuren over wanbetaling elke maand opnieuw")]
    out = words([job("a", "Facturen opvolgen voor Renée Dijk", task="debiteuren", prompt="Vraag naar wanbetaling")], books)
    assert out["items"][0]["matches"][0]["why"] == ["facturen", "opvolgen", "debiteuren"]
    out = words([job("a", "Facturen Renée", prompt="Vraag naar wanbetaling van debiteuren")], books)
    assert out["items"][0]["matches"][0]["why"] == ["facturen"]
    assert suggest.people_names() == {"tom", "bakkers", "eve", "renee", "dijk"}         # sales@ is a mailbox, "van" is no name
    assert suggest.people_names(but=ME) == {"eve", "renee", "dijk"}


# ── The model pass ───────────────────────────────────────────────────────────

def test_the_model_gets_numbers_a_short_prompt_and_no_secrets(monkeypatch):
    calls = asked(monkeypatch, lambda text: {"tasks": [{"task": 1, "playbooks": [number_of(text, BOOKS[1]["title"])]}]})
    secret = "sk-ant-api03-" + "A" * 40
    task = job("job-secret-id", "Prijsvoorstel klaarzetten", task="Offertes maken", prompt=f"Sleutel {secret} " + "woord " * 60 + "STAART", owner_email=ME)
    status = suggest.start_ai(ME, [task], BOOKS, set(), set())
    assert status["state"] == "running"
    wait()
    assert len(calls) == 1 and "Prijsvoorstel klaarzetten" in calls[0] and "Offertes maken" in calls[0] and "woord" in calls[0]
    for private in (secret, "STAART", "job-secret-id", "pb_", ME):
        assert private not in calls[0]
    out = words([task])
    assert found(out)["job-secret-id"] == [(BOOKS[1]["id"], "ai")]
    assert out["ai"]["state"] == "done" and out["ai"]["checked"] == 1 and out["ai"]["at"] > 0


def test_the_shortlist_has_at_most_eight_and_skips_tasks_that_resemble_nothing(monkeypatch):
    books = [pb(n, f"Facturen opvolgen {'abcdefghijkl'[n] * 5}") for n in range(12)]
    calls = asked(monkeypatch, lambda text: {"tasks": [{"task": 1, "playbooks": []}]})
    suggest.start_ai(ME, [job("a", "Facturen opvolgen"), job("b", "Zwembad")], books, set(), {("a", books[0]["id"])})
    wait()
    assert "Zwembad" not in calls[0]
    assert len(re.search(r"Kandidaten: (.*)", calls[0]).group(1).split(", ")) == 8
    assert books[0]["title"] not in calls[0]        # refused by this person, so not offered again


def test_a_playbook_offered_for_another_task_does_not_count(monkeypatch):
    tasks = [job("a", "Facturen opvolgen"), job("b", "Zwembad schoonmaken")]
    books = [pb(1, "Facturen opvolgen"), pb(2, "Zwembad schoonmaken")]
    calls = asked(monkeypatch, lambda text: {"tasks": [{"task": n, "playbooks": [number_of(text, books[1]["title"])]} for n in (1, 2)]})
    suggest.start_ai(ME, tasks, books, set(), set())
    wait()
    assert calls[0].count("Kandidaten: ") == 2
    assert found(words(tasks, books)) == {"b": [(books[1]["id"], "ai")], "a": [(books[0]["id"], "words")]}


def test_an_empty_answer_also_hides_the_word_match_until_something_changes(monkeypatch):
    task = job("a", "Openstaande facturen opvolgen")
    assert found(words([task]))
    calls = asked(monkeypatch, lambda text: {"tasks": [{"task": 1, "playbooks": []}]})
    suggest.start_ai(ME, [task], BOOKS, set(), set())
    wait()
    assert found(words([task])) == {} and words([task])["ai"]["checked"] == 1
    assert suggest.start_ai(ME, [task], BOOKS, set(), set())["state"] == "done"         # nothing new: not sent again
    assert len(calls) == 1
    changed = dict(task, prompt="Nu ook voor leveranciers")
    assert found(words([changed]))                  # the old answer was about another task
    assert suggest.start_ai(ME, [changed], BOOKS, set(), set())["state"] == "running"
    wait()
    assert len(calls) == 2 and "leveranciers" in calls[1]


def test_what_the_model_turned_down_stays_away_when_the_shortlist_shifts(monkeypatch):
    task = job("a", "Facturen opvolgen")
    books = [pb(n, f"Facturen opvolgen {'abcdefghijkl'[n] * 5}") for n in range(12)]
    calls = asked(monkeypatch, lambda text: {"tasks": [{"task": 1, "playbooks": []}]})
    suggest.start_ai(ME, [task], books, set(), set())
    wait()
    offered = [b["id"] for b in books if b["title"] in calls[0]]
    assert len(offered) == 8 and not set(offered) & {m[0] for m in found(words([task], books))["a"]}
    refused = {("a", offered[0])}                           # a ninth playbook moves up
    assert not set(offered) & {m[0] for m in found(words([task], books, rejected=refused))["a"]}
    suggest.start_ai(ME, [task], books, set(), refused)
    wait()
    assert len(calls) == 2
    judged = [b for b in books if b["id"] in offered]
    assert found(words([task], judged)) == {}
    judged[1] = dict(judged[1], summary="Nu met de bank erbij")
    assert found(words([task], judged)) == {"a": [(judged[1]["id"], "words")]}              # the model read another text


def test_only_offered_numbers_count_and_at_most_two(monkeypatch):
    books = [*BOOKS, pb(9, "Zwembad schoonmaken")]
    tasks = [job("a", "Facturen opvolgen, offertes maken en artikelen schrijven"), job("b", "Zwembad schoonmaken"), job("c", "Vergaderingen vastleggen"),
             job("d", "Notulen uitwerken")]

    def answer(text):
        n = {b["title"]: number_of(text, b["title"]) for b in books}
        return {"tasks": [
            {"task": "1", "playbooks": [str(n[BOOKS[1]["title"]]), 999, None, True, n[BOOKS[1]["title"]], n[BOOKS[0]["title"]], n[BOOKS[2]["title"]]]},
            {"task": 2, "playbooks": [999, "²", "pb_1"]}, {"task": 3, "playbooks": "1"}, {"task": 77, "playbooks": [1]}, "onzin", {"playbooks": [1]}]}

    asked(monkeypatch, answer)
    monkeypatch.setattr(suggest, "WORDS_MIN", 9)            # only what the model said
    suggest.start_ai(ME, tasks, books, set(), set())
    wait()
    out = words(tasks, books)
    assert found(out) == {"a": [(BOOKS[1]["id"], "ai"), (BOOKS[0]["id"], "ai")]}
    assert out["ai"]["checked"] == 1            # b, c and d got no usable answer and are asked again next time


def test_twenty_tasks_per_call_and_a_failed_call_keeps_what_came_before(monkeypatch):
    tasks = [job(f"j{n:02}", f"Facturen opvolgen {chr(97 + n) * 6}") for n in range(25)]
    calls = []

    def answer(text):
        calls.append(text)
        if len(calls) == 2:
            raise RuntimeError("gateway down")
        first = number_of(text, BOOKS[0]["title"])
        return {"tasks": [{"task": n, "playbooks": [first]} for n in range(1, 26)]}

    asked(monkeypatch, answer)
    suggest.start_ai(ME, tasks, BOOKS, set(), set())
    wait()
    out = words(tasks)
    assert [c.count("Naam: ") for c in calls] == [20, 5]
    assert out["ai"]["state"] == "failed" and out["ai"]["checked"] == 20
    assert sum(m[0][1] == "ai" for m in found(out).values()) == 20
    suggest.start_ai(ME, tasks, BOOKS, set(), set())
    wait()
    assert calls[2].count("Naam: ") == 5 and words(tasks)["ai"] == {"state": "done", "at": words(tasks)["ai"]["at"], "checked": 25}


@pytest.mark.parametrize("answer", [{}, {"components": []}, {"tasks": "geen"}, {"tasks": []}, {"tasks": [{"task": 9, "playbooks": [1]}]}])
def test_a_garbage_answer_is_a_failure_not_a_no(monkeypatch, answer):
    task = job("a", "Openstaande facturen opvolgen")
    asked(monkeypatch, lambda text: answer)
    suggest.start_ai(ME, [task], BOOKS, set(), set())
    wait()
    out = words([task])
    assert out["ai"]["state"] == "failed" and out["ai"]["checked"] == 0 and found(out)["a"][0][1] == "words"


def test_stored_answers_are_filtered_by_what_the_caller_sees_and_links_now(monkeypatch):
    tasks = [job("a", "Prijsvoorstel klaarzetten voor aanvragen"), job("b", "Notulen vastleggen")]
    asked(monkeypatch, lambda text: {"tasks": [{"task": 1, "playbooks": [number_of(text, BOOKS[1]["title"])]},
                                                {"task": 2, "playbooks": [number_of(text, BOOKS[3]["title"])]}]})
    suggest.start_ai(ME, tasks, BOOKS, set(), set())
    wait()
    assert set(found(words(tasks))) == {"a", "b"}
    assert BOOKS[1]["title"] not in json.dumps(words(tasks, [b for b in BOOKS if b is not BOOKS[1]]))       # playbook withdrawn
    assert set(found(words(tasks[1:]))) == {"b"} and words(tasks[1:])["ai"]["checked"] == 1                 # task out of sight
    assert set(found(words(tasks, linked=["b"]))) == {"a"}
    assert (BOOKS[1]["id"], "ai") not in found(words(tasks, rejected=[("a", BOOKS[1]["id"])])).get("a", [])
    assert words(tasks, who=OTHER)["ai"] == {"state": "idle", "at": None, "checked": 0}                      # someone else's answers stay theirs


def test_one_run_at_a_time_and_a_stuck_run_expires(monkeypatch):
    task, gate, entered = job("a", "Openstaande facturen opvolgen"), threading.Event(), threading.Event()

    def slow(text):
        entered.set()
        assert gate.wait(5)
        return {"tasks": [{"task": 1, "playbooks": []}]}

    calls = asked(monkeypatch, slow)
    assert suggest.start_ai(ME, [task], BOOKS, set(), set())["state"] == "running"
    assert entered.wait(5)
    assert suggest.start_ai(ME, [task], BOOKS, set(), set())["state"] == "running" and len(calls) == 1
    path = suggest._path(ME)
    store.change(path, {}, lambda data: data.update(claimed_at=time.time() - 16 * 60))
    assert words([task])["ai"]["state"] == "failed"
    # A new run takes over; the first one comes back late and may not write anymore.
    newer = asked(monkeypatch, lambda text: {"tasks": [{"task": 1, "playbooks": [number_of(text, BOOKS[0]["title"])]}]})
    suggest.start_ai(ME, [task], BOOKS, set(), set())
    deadline = time.time() + 5
    while words([task])["ai"]["state"] == "running" and time.time() < deadline:
        time.sleep(0.01)
    assert len(newer) == 1 and found(words([task])) == {"a": [(BOOKS[0]["id"], "ai")]}
    gate.set()
    wait()
    assert found(words([task])) == {"a": [(BOOKS[0]["id"], "ai")]} and words([task])["ai"]["state"] == "done"


def test_nobody_without_an_address():
    with pytest.raises(PermissionError):
        words([job("a", "Facturen opvolgen")], who="")
