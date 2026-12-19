"""Use Case Studio backend (api/studio.py): storage, scope, the three model steps."""
from __future__ import annotations

import pytest

import api.org_structure as org
import api.studio as studio
from api.governance.models import GovernancePolicy

OWNER = "tom@example.com"
OTHER = "eve@example.com"
ADMIN = "boss@example.com"


@pytest.fixture
def env(monkeypatch, tmp_path):
    import api.config as config

    monkeypatch.setattr(config, "STATE_DIR", tmp_path / "state")
    (tmp_path / "state").mkdir()
    policy = GovernancePolicy(bootstrap_admins=(ADMIN,), installation_kind="hq")
    monkeypatch.setattr(org, "_policy", lambda: policy)
    admin = org.scope_for(ADMIN, policy=policy)
    org.apply(admin, {"op": "department.save", "key": "finance", "name": "Finance"})
    org.apply(admin, {"op": "team.save", "department": "finance", "name": "Debiteuren", "members": [OWNER]})
    answers = {
        "discover": {"title": "Debiteuren", "goals": [{"name": "Minder openstaand", "kpi": "DSO 41 naar 30"}],
                     "opportunities": [{"id": "o1", "title": "Wekelijkse aanmaningen", "impact": 5, "effort": 2,
                                        "building_block": "task", "pain": "Handwerk", "why": "Sneller betaald"},
                                       {"id": "o2", "title": "Maatwerk portaal", "impact": 3, "effort": 5,
                                        "building_block": "custom"}]},
        "design": {"as_is": [{"step": "Lijst uit SnelStart", "actor": "mens", "minutes": 30}],
                   "to_be": [{"step": "Agent maakt aanmaningen", "actor": "agent", "building_block": "task"},
                             {"step": "Medewerker verstuurt", "actor": "mens", "building_block": "human"}],
                   "metrics": [{"name": "DSO", "baseline": "41", "target": "30"}]},
        "playbook": {"components": [
            {"type": "task", "name": "Aanmaningen maandag", "schedule": "0 8 * * 1", "prompt": "Maak concepten",
             "before_minutes": 45, "review_minutes": 5, "per": "run"},
            {"type": "skill", "name": "Aanmaning opstellen", "description": "Huisstijl", "content": "1. Lees"},
            {"type": "human", "name": "Nakijken", "who": OWNER, "what": "Concepten versturen"},
            {"type": "weird", "name": "x"}]},
    }

    def fake(system, user):
        key = "discover" if system is studio.DISCOVER else "design" if system is studio.DESIGN else "playbook"
        return answers[key]

    monkeypatch.setattr(studio, "_ask_json", fake)
    monkeypatch.setattr(studio, "_reuse_candidates", lambda text, limit=3: ["Taak: bestaande debiteurenlijst"])
    return policy


def _view(email, policy):
    return org.scope_for(email, policy=policy)


def test_full_flow_and_scope(env):
    owner = _view(OWNER, env)
    doc = studio.update(owner, {"team": "finance/debiteuren"})
    assert doc["owner"] == OWNER and doc["phase"] == "discover"
    doc = studio.run_step(owner, {"id": doc["id"], "step": "discover", "input": "Ik bel elke week facturen na"})
    assert [o["id"] for o in doc["opportunities"]] == ["o1", "o2"] and doc["title"] == "Debiteuren"
    assert doc["notes"][0]["role"] == "user" and doc["notes"][-1]["role"] == "agent"
    with pytest.raises(ValueError):
        studio.run_step(owner, {"id": doc["id"], "step": "design", "input": "x"})  # nothing chosen yet
    studio.update(owner, {"id": doc["id"], "selected": "o1"})
    doc = studio.run_step(owner, {"id": doc["id"], "step": "design", "input": "Eerst lijst, dan mails"})
    assert doc["process"]["to_be"][0]["reuse"] == ["Taak: bestaande debiteurenlijst"]
    doc = studio.run_step(owner, {"id": doc["id"], "step": "playbook", "input": ""})
    comps = doc["playbook"]["components"]
    assert [c["type"] for c in comps] == ["task", "skill", "human"]  # unknown type dropped
    assert comps[0]["before_minutes"] == 45 and comps[0]["per"] == "run" and doc["playbook"]["version"] == 1
    doc = studio.update(owner, {"id": doc["id"], "build_log": [{"key": comps[0]["key"], "type": "task", "status": "ok", "ref": "x"}]})
    assert doc["build_log"][0]["status"] == "ok"
    # Others do not see it; organisation admins do.
    assert studio.list_for(_view(OTHER, env)) == []
    assert [r["id"] for r in studio.list_for(_view(ADMIN, env))] == [doc["id"]]
    with pytest.raises(PermissionError):
        studio.update(_view(OTHER, env), {"id": doc["id"], "title": "hack"})


def test_invalid_input_is_refused(env):
    owner = _view(OWNER, env)
    with pytest.raises(ValueError):
        studio.update(owner, {"team": "nope/nope"})
    with pytest.raises(KeyError):
        studio.update(owner, {"id": "../etc/passwd"})
    doc = studio.update(owner, {})
    with pytest.raises(ValueError):
        studio.run_step(owner, {"id": doc["id"], "step": "launch"})


def test_voice_gets_studio_tools_only_in_its_own_use_case(env):
    from api import realtime_voice as rv
    from api.realtime_voice_runtime import STUDIO_TOOL_NAMES, VoiceController

    owner = _view(OWNER, env)
    doc = studio.update(owner, {"title": "Debiteuren", "voice_session": "sess_voice_1"})
    names = {t["name"] for t in rv.session_config(OWNER, "sess_voice_1")["tools"]}
    assert STUDIO_TOOL_NAMES <= names
    assert "Studio" in rv.session_config(OWNER, "sess_voice_1")["instructions"]
    assert not (STUDIO_TOOL_NAMES & {t["name"] for t in rv.session_config(OTHER, "sess_voice_1")["tools"]})
    assert not (STUDIO_TOOL_NAMES & {t["name"] for t in rv.session_config(OWNER, "other_session")["tools"]})

    class Bridge:
        actor, session_id = OWNER, "sess_voice_1"
        def __init__(self):
            self.calls = []
        def studio_use_case(self):
            return doc["id"]
        def studio(self, method, path, body=None, timeout=240):
            self.calls.append((path, body))
            if path == "/api/studio/step":
                return studio.run_step(owner, body)
            return studio.update(owner, body)

    ctl = VoiceController.__new__(VoiceController)
    ctl.bridge = Bridge()
    out = ctl._studio_tool("studio_capture", {"step": "discover", "input": "Ik bel facturen na"})
    assert [o["id"] for o in out["opportunities"]] == ["o1", "o2"]
    assert ctl._studio_tool("studio_choose", {"opportunity_id": "o1"})["chosen"] == "Wekelijkse aanmaningen"
    assert ctl._studio_tool("studio_show", {"view": "tree"})["view"] == "tree"
    out = ctl._studio_tool("studio_capture", {"step": "build_plan", "input": "maandag"})
    assert "Taak" in " ".join(out["components"]) or out["components"]
    with pytest.raises(ValueError):
        ctl._studio_tool("studio_capture", {"step": "build", "input": "x"})


def test_deep_dive_process_baseline_and_data():
    from api import studio
    p = studio.clean_process({
        "frequency": {"count": 15, "per": "week"},
        "as_is": [{"step": "Prijzen zoeken", "minutes": 20, "tools": ["Word", "", "Excel"], "pain": "Verspreid", "decision": "ja"},
                  {"step": "Offerte maken", "minutes": 25}],
        "to_be": [{"step": "Agent maakt concept", "actor": "agent", "building_block": "task", "minutes": 5, "replaces": [1, "2", -1, "x"]}],
        "data_sensitivity": "personal", "data_note": "Klantnamen", "questions": ["Waar staan de oude offertes?", ""]})
    assert p["as_is"][0]["tools"] == ["Word", "Excel"] and p["as_is"][0]["decision"] is True
    assert p["to_be"][0]["replaces"] == [1, 2]
    assert p["baseline"] == {"minutes_before": 45, "minutes_after": 5, "runs_per_week": 15,
                             "hours_week_before": 11.2, "hours_week_after": 1.2}
    assert p["data_sensitivity"] == "personal" and p["questions"] == ["Waar staan de oude offertes?"]
    # Idempotent: saving an edited process again keeps the same shape.
    assert studio.clean_process(p)["baseline"] == p["baseline"]
    q = studio.clean_process({"as_is": [{"step": "x", "minutes": 10}], "data_sensitivity": "geheim", "frequency": {"per": "jaar"}})
    assert q["data_sensitivity"] == "" and q["frequency"] == {"count": 0, "per": "week"}
    assert "hours_week_before" not in q["baseline"]


def test_reuse_needs_a_real_fit():
    from api import studio
    words = studio._stems("Maak een concept-offerte in de vaste huisstijl Concept-offertes automatisch opstellen")
    assert studio._reuse_score(words, "klant huisstijl document") == 0
    assert studio._reuse_score(words, "merk serres offerte writer") == 0
    assert studio._reuse_score(words, "offerte writer") > 0
    assert studio._reuse_score(words, "concept offertes maken huisstijl") > 0
    assert studio._reuse_score(studio._stems("debiteurenlijst maandag"), "Debiteurenlijst") > 0
    assert studio._reuse_score(studio._stems("Agent maakt lijst en concept-mails"), "manage agent") == 0


# ── Partners: the supplier's consultant, developer and qa (22 Nov 2026) ─────

CONSULTANT = "carla@partner.example"
DEVELOPER = "dev@partner.example"
QA = "quinn@partner.example"


def _assign(policy, *rows):
    admin = org.scope_for(ADMIN, policy=policy)
    for email, role, extra in rows:
        org.apply(admin, dict({"op": "partner.save", "email": email, "name": email.split("@")[0].title(), "role": role}, **extra))


def test_partner_sees_and_edits_team_use_cases_but_not_private_ones(env):
    _assign(env, (CONSULTANT, "consultant", {}), (DEVELOPER, "developer", {}))
    owner = _view(OWNER, env)
    team_doc = studio.update(owner, {"team": "finance/debiteuren", "title": "Aanmaningen"})
    private = studio.update(owner, {"title": "Alleen van Tom"})          # no team
    for email in (CONSULTANT, DEVELOPER):
        partner = _view(email, env)
        assert partner.scope == org.SCOPE_NONE and partner.partner_role in ("consultant", "developer")
        assert [r["id"] for r in studio.list_for(partner)] == [team_doc["id"]]
        assert studio._visible(partner, private) is False
        with pytest.raises(PermissionError):
            studio.update(partner, {"id": private["id"], "title": "x"})
    carla = _view(CONSULTANT, env)
    assert studio.update(carla, {"id": team_doc["id"], "title": "Aanmaningen v2"})["title"] == "Aanmaningen v2"
    # A partner runs the Studio steps on a customer's use case; the owner stays the owner.
    doc = studio.run_step(carla, {"id": team_doc["id"], "step": "discover", "input": "Ik bel elke week facturen na"})
    assert doc["owner"] == OWNER and [o["id"] for o in doc["opportunities"]] == ["o1", "o2"]
    # Their own use case without a team is theirs alone.
    own = studio.update(carla, {"title": "Voorbereiding"})
    assert {r["id"] for r in studio.list_for(carla)} == {team_doc["id"], own["id"]}
    assert studio._visible(_view(DEVELOPER, env), own) is False
    # Deleting a customer's use case stays with the owner and the organisation admin.
    assert studio._deletable(carla, team_doc) is False and studio._deletable(carla, own) is True


def test_qa_partner_reads_only(env):
    _assign(env, (QA, "qa", {}))
    doc = studio.update(_view(OWNER, env), {"team": "finance/debiteuren", "title": "Aanmaningen"})
    qa = _view(QA, env)
    assert qa.partner_role == "qa" and qa.partner_edits is False and qa.partner_read_only is True
    assert [r["id"] for r in studio.list_for(qa)] == [doc["id"]]
    with pytest.raises(PermissionError):
        studio.update(qa, {"id": doc["id"], "title": "x"})
    with pytest.raises(PermissionError):
        studio.run_step(qa, {"id": doc["id"], "step": "discover", "input": "x"})


def test_expired_or_removed_partner_loses_rights_at_once(env):
    import time as _time

    yesterday = _time.strftime("%Y-%m-%d", _time.gmtime(_time.time() - 2 * 86400))
    tomorrow = _time.strftime("%Y-%m-%d", _time.gmtime(_time.time() + 86400))
    _assign(env, (CONSULTANT, "consultant", {"ends_at": tomorrow}), (DEVELOPER, "developer", {"ends_at": yesterday}),
            (QA, "qa", {"starts_at": tomorrow}))
    doc = studio.update(_view(OWNER, env), {"team": "finance/debiteuren", "title": "Aanmaningen"})
    assert _view(CONSULTANT, env).partner_role == "consultant"
    for gone in (DEVELOPER, QA):                       # ended, and not started yet
        view = _view(gone, env)
        assert view.partner_role is None and studio.list_for(view) == []
        with pytest.raises(PermissionError):
            studio.update(view, {"id": doc["id"], "title": "x"})
    # Removed: the very next request has nothing.
    org.apply(org.scope_for(ADMIN, policy=env), {"op": "partner.remove", "email": CONSULTANT})
    view = _view(CONSULTANT, env)
    assert view.partner_role is None and studio.list_for(view) == []
    with pytest.raises(PermissionError):
        studio.update(view, {"id": doc["id"], "title": "x"})


def test_consultant_field_must_be_a_current_partner(env):
    _assign(env, (CONSULTANT, "consultant", {}))
    owner = _view(OWNER, env)
    doc = studio.update(owner, {"team": "finance/debiteuren", "title": "Aanmaningen"})
    with pytest.raises(ValueError):
        studio.update(owner, {"id": doc["id"], "consultant": OTHER})          # a colleague is not a partner
    with pytest.raises(ValueError):
        studio.update(owner, {"id": doc["id"], "consultant": "not-an-address"})
    assert studio.update(owner, {"id": doc["id"], "consultant": CONSULTANT})["consultant"] == CONSULTANT
    assert studio.list_for(owner)[0]["consultant"] == CONSULTANT
    # A partner and the organisation admin set it too; somebody else cannot.
    assert studio.update(_view(CONSULTANT, env), {"id": doc["id"], "consultant": ""})["consultant"] == ""
    assert studio.update(_view(ADMIN, env), {"id": doc["id"], "consultant": CONSULTANT})["consultant"] == CONSULTANT
    with pytest.raises(PermissionError):
        studio.update(_view(OTHER, env), {"id": doc["id"], "consultant": CONSULTANT})


def test_workshop_persists_followups_exceptions_and_pilot_without_inventing_time(env, monkeypatch):
    owner = _view(OWNER, env)
    uc = studio.update(owner, {"title": "Offertes"})
    stages = iter([
        {"questions": ["Wie controleert afwijkingen?"], "opportunities": [{"title": "Wachten op controle"}]},
        {"as_is": [{"step": "Lees aanvraag", "minutes": 10}, {"step": "Controleer prijs"}],
         "to_be": [{"step": "Beoordeel concept"}], "frequency": {"count": 8, "per": "week"},
         "exceptions": [{"when": "Prijs ontbreekt", "action": "Vraag handmatige controle", "owner": "Inkoop"}]},
        {"automation_plan": {"outcome": "Offertes op tijd", "stages": [
            {"name": "Pilot", "action": "Toets concepten aan het dossier", "owner": "Inkoop", "ready_when": "Elke afwijking beoordeeld"}],
            "dependencies": ["Toegang bevestigen"], "pilot_criteria": ["Iedere offerte gecontroleerd"]},
         "components": [{"type": "human", "name": "Controle", "who": "Inkoop"}]},
    ])
    monkeypatch.setattr(studio, "_ask_json", lambda *_: next(stages))
    def run(step):
        return studio.run_step(owner, {"id": uc["id"], "step": step, "input": "Een praktijkvoorbeeld"})
    assert run("discover")["questions"] == ["Wie controleert afwijkingen?"]
    studio.update(owner, {"id": uc["id"], "selected": "o1s1"})
    process = run("design")["process"]
    assert process["exceptions"][0]["owner"] == "Inkoop"
    assert process["baseline"]["minutes_before"] is None
    assert "hours_week_before" not in process["baseline"]
    plan = run("playbook")["automation_plan"]
    assert plan["stages"][0]["ready_when"] == "Elke afwijking beoordeeld"
    assert studio.update(owner, {"id": uc["id"], "components": []})["automation_plan"] == plan


def test_scoped_quickscans_and_matrix_roadmap(env):
    from api import studio_portfolio as portfolio
    owner = _view(OWNER, env)
    admin = _view(ADMIN, env)
    team = "finance/debiteuren"
    cases = []
    for name, impact, effort in [("Portaal", 2, 5), ("Controle", 5, 1)]:
        cases.append(studio.update(owner, {"scan_scope": "team", "team": team, "title": name,
            "opportunities": [{"id": "o1", "title": name, "solutions": [{"id": "o1s1", "title": name,
                "impact": impact, "effort": effort}]}], "goals": [{"name": "Minder correcties"}]}))
    draft = studio.update(owner, {"scan_scope": "department", "department": "finance", "title": "Afdeling"})
    personal = studio.update(owner, {"scan_scope": "individual", "title": "Mijn scan"})
    colleague = org.ViewScope(email="peer@example.com", scope=org.SCOPE_TEAMS, member_teams={team})
    rows = {r["id"]: r for r in portfolio.items_for(colleague)}
    assert set(rows) == {draft["id"], *(d["id"] for d in cases)}
    assert rows[cases[1]["id"]]["plan"]["start"] < rows[cases[0]["id"]]["plan"]["start"]
    assert rows[draft["id"]]["plan"] is None
    assert not portfolio.items_for(_view(OTHER, env))
    assert len(portfolio.items_for(admin)) == 4
    with pytest.raises((PermissionError, ValueError)):
        studio.update(_view(OTHER, env), {"scan_scope": "department", "department": "finance"})
    with pytest.raises(PermissionError):
        studio.update(colleague, {"id": draft["id"], "scan_scope": "individual"})
    studio.update(owner, {"id": cases[1]["id"], "roadmap_settings": {"workstream": "Offertes", "weeks": 2,
        "start": "2027-01-12", "assignee": OWNER}})
    row = next(r for r in portfolio.items_for(owner) if r["id"] == cases[1]["id"])
    assert (row["workstream"], row["plan"]["start"], row["plan"]["auto"]) == ("Offertes", "2027-01-11", False)
    assert personal["scan_scope"] == "individual"


def test_roadmap_selected_score_and_concurrent_schedule(env):
    from api import studio_portfolio as portfolio
    view = _view(OWNER, env)
    case = studio.update(view, {"opportunities": [{"id": "o1", "title": "Offertes controleren", "solutions": [
        {"id": "o1s1", "title": "Snelle check", "impact": 5, "effort": 1},
        {"id": "o1s2", "title": "Proceswijziging", "impact": 4, "effort": 4}]}]})
    assert portfolio.items_for(view)[0]["solution"] == "Snelle check"
    changed = studio.update(view, {"id": case["id"], "selected": "o1s2"})
    row, = portfolio.items_for(view)
    assert (row["solution_id"], row["chosen"], row["plan"]["weeks"]) == ("o1s2", True, 5)
    with pytest.raises(ValueError):
        studio.update(view, {"id": case["id"], "revision": case["updated_at"], "roadmap_settings": {"workstream": "Oud"}})
    assert studio._load(case["id"])["updated_at"] == changed["updated_at"]


def test_matrix_roadmap_all_options_and_reusable_independent_case(env):
    from api import studio_portfolio as portfolio
    owner = _view(OWNER, env)
    src = studio.update(owner, {"title": "Quickscan", "scan_scope": "team", "team": "finance/debiteuren",
        "goals": [{"name": "Minder correcties"}], "opportunities": [{"id": "o1", "title": "Handwerk",
        "goal": "Minder correcties", "solutions": [{"id": "o1s1", "title": "Check", "impact": 5, "effort": 1},
        {"id": "o1s2", "title": "Concept", "impact": 3, "effort": 3}]}], "selected": "o1s1"})
    rows = portfolio.items_for(owner, matrix=True)
    assert len(rows) == 2 and all(r["plan"] for r in rows)
    alternate = next(r for r in rows if r.get("alternative"))
    assert alternate["outcome"] == "Minder correcties"
    body = {"from_matrix": src["id"], "solution_id": "o1s2", "revision": src["updated_at"]}
    with pytest.raises((KeyError, PermissionError)):
        studio.fork_matrix(_view(OTHER, env), body)
    fork = studio.fork_matrix(owner, body)
    assert studio.fork_matrix(owner, body)["id"] == fork["id"]
    assert fork["id"] != src["id"] and fork["selected"] == "o1s2" and fork["team"] == src["team"]
    assert studio._load(src["id"])["selected"] == "o1s1"
    assert {r["id"] for r in portfolio.items_for(owner, matrix=True)} == {src["id"], fork["id"]}


def test_roadmap_lenses_are_authorized_and_keep_the_same_schedule(env):
    from api import studio_portfolio as portfolio
    owner = _view(OWNER, env)
    team = "finance/debiteuren"
    shared = studio.update(owner, {"title": "Teamwerk", "scan_scope": "team", "team": team})
    private = studio.update(owner, {"title": "Privé"})
    peer = org.ViewScope(email="peer@example.com", scope=org.SCOPE_TEAMS, member_teams={team})
    mine = portfolio.projection(peer, level="person")
    assert mine["target"] == peer.email and mine["items"] == []
    assert "org" not in mine["levels"]
    assert [r["id"] for r in portfolio.projection(peer, level="team")["items"]] == [shared["id"]]
    for level, target in [("org", ""), ("team", "other/team"), ("person", OWNER)]:
        with pytest.raises(PermissionError):
            portfolio.projection(peer, level=level, target=target)
    orgwide = portfolio.projection(_view(ADMIN, env), level="org")
    assert {r["id"] for r in orgwide["items"]} == {shared["id"], private["id"]}
    assert {r["id"] for r in portfolio.projection(_view(ADMIN, env), level="person", target=OWNER)["items"]} == {shared["id"], private["id"]}


def test_matrix_option_can_be_moved_without_moving_source_or_creating_case(env):
    from api import studio_portfolio as portfolio
    owner = _view(OWNER, env)
    src = studio.update(owner, {"title": "Quickscan", "opportunities": [{"title": "Intake", "solutions": [
        {"id": "o1s1", "title": "Controle", "impact": 5, "effort": 1},
        {"id": "o1s2", "title": "Concept", "impact": 3, "effort": 2}]}]})
    alt = next(r for r in portfolio.items_for(owner, matrix=True) if r.get("alternative"))
    move = {"id": src["id"], "revision": src["updated_at"], "option_schedule": {"id": alt["id"], "start": "2027-02-10"}}
    with pytest.raises(PermissionError):
        studio.update(_view(OTHER, env), move)
    changed = studio.update(owner, move)
    rows = portfolio.items_for(owner, matrix=True)
    assert len(studio.list_for(owner)) == 1 and next(r for r in rows if r["id"] == src["id"])["plan"]["auto"]
    moved = next(r for r in rows if r.get("alternative"))
    assert (moved["plan"]["start"], moved["plan"]["auto"]) == ("2027-02-08", False)
    with pytest.raises(ValueError):
        studio.update(owner, move)
    fork = studio.fork_matrix(owner, {"from_matrix": src["id"], "solution_id": alt["solution_id"], "revision": changed["updated_at"]})
    assert fork["roadmap_settings"]["start"] == "2027-02-08"
    with pytest.raises(ValueError):
        studio.update(owner, dict(move, revision=changed["updated_at"]))


def test_live_interview_is_bound_to_owner_session_and_case(env):
    from api import realtime_voice as rv
    from api.realtime_voice_runtime import STUDIO_TOOL_NAMES
    doc = studio.update(_view(OWNER, env), {"title": "Orders", "voice_session": "sess_case"})
    config = rv._live_session(OWNER, "sess_case", doc["id"])
    assert config["model"] == "gpt-live-1.2"
    assert "Orders" in config["instructions"]
    assert {t["name"] for t in config["delegation"]["responses"]["tools"]} == STUDIO_TOOL_NAMES
    assert "delegation" not in rv._live_session(OWNER, "sess_case")
    for actor, sid, case in [(OTHER, "sess_case", doc["id"]), (OWNER, "other", doc["id"]), (OWNER, "sess_case", "wrong")]:
        with pytest.raises(PermissionError):
            rv._live_session(actor, sid, case)
