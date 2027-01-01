"""Pure generation against fictitious quickscans, no access to production projects."""
import copy
import json
import platform

import pytest

from api import studio_design as design
from api import studio_roadmap

OPTIONS = {"start_date": "2027-01-05", "weekly_hours": 8}


def scan(number=1, **extra):
    return dict({"id": f"uc_{number:012x}", "owner": "ops@example.org", "title": "Orders",
                 "goals": [{"name": "Sneller", "kpi": "Minuten", "target": "5"}],
                 "opportunities": [
                     {"id": "o1", "title": "Verwerking", "goal": "Sneller", "evidence": "Veel handwerk",
                      "solutions": [{"id": "o1s1", "title": "Orders verzamelen", "impact": 5, "effort": 1,
                                     "test": "Controleer steekproef"}]},
                     {"id": "o2", "title": "Mail", "impact": 2, "effort": 4}],
                 "selected": "o1s1",
                 "process": {"as_is": [{"step": "Lees data", "actor": "Inkoop", "minutes": 5,
                                           "tools": ["Mail"], "decision": True}],
                             "to_be": [{"step": "Orders verwerken", "actor": "Bot", "minutes": 1,
                                        "building_block": "bot", "replaces": [1]}],
                             "exceptions": [{"when": "Geen nummer", "action": "Vraag na", "owner": "Ada"}],
                             "data_sensitivity": "internal"}}, **extra)


def plan(docs, previous=None, **options):
    return design.generate(docs, {**OPTIONS, **options}, [], previous)


def test_deterministic_multi_scan_valid_native_document_no_mutation():
    docs = [scan(), scan(2)]
    before = copy.deepcopy(docs)
    result = plan(docs)
    assert docs == before and json.loads(json.dumps(result)) == plan(docs)
    route = result["roadmap"]
    assert route["start_date"] == "2027-01-04" and not route["blockers"]
    assert studio_roadmap.clean_roadmap(route["document"]) == route["document"]
    assert len({r["id"] for r in route["rows"]}) == len(route["rows"])
    assert {r["source_id"] for r in route["rows"]} == {d["id"] for d in docs}
    assert [r["evidence"] for r in route["rows"] if r["opportunity_id"] == "o1"] == ["Veel handwerk"] * 2
    assert {r["opportunity_id"] for r in route["rows"]} >= {"o1", "o2"}
    ends = {}
    for r in route["rows"]:
        assert all(ends[x] <= r["start_week"] for x in r["depends_on"])
        ends[r["id"]] = r["start_week"] + r["weeks"]


def test_manual_priority_conflicts_and_regeneration():
    docs = [scan(), scan(2)]
    a, b = [r["id"] for r in plan(docs)["roadmap"]["rows"] if r["opportunity_id"] == "o1"]
    fixed = {a: {"fixed_week": 9, "hours": 10}, b: {"fixed_week": 10, "hours": 8}}
    first = plan(docs, overrides=fixed)
    assert first["roadmap"]["blockers"]
    second = plan(docs, first, overrides={b: {"fixed_week": None}}, start_date="2027-01-11")
    assert not second["roadmap"]["blockers"]
    pinned = next(r for r in second["roadmap"]["rows"] if r["id"] == a)
    assert pinned["fixed"] and pinned["start_week"] == 8 and pinned["weeks"] == 2
    assert not next(r for r in second["roadmap"]["rows"] if r["id"] == b)["fixed"]


def test_no_cycle_or_unknown_dependency_or_invalid_hours():
    docs = [scan()]
    a, b = [r["id"] for r in plan(docs)["roadmap"]["rows"]][:2]
    for patch in ({a: {"depends_on": [b]}, b: {"depends_on": [a]}},
                  {a: {"depends_on": ["ghost"]}}, {a: {"hours": True}}, {"ghost": {}}):
        with pytest.raises(ValueError):
            plan(docs, overrides=patch)


def test_no_invented_confirmed_hours_or_owner():
    route = design.generate([scan(owner="")], {}, [])["roadmap"]
    assert route["blockers"] and route["issues"]
    assert all(r["provisional"] for r in route["rows"])
    assert all(r["hours"] is None for r in route["rows"])


def test_process_traceability_dangling_references_and_reordering():
    d = scan()
    g = plan([d])["graph"]
    old = g["as_is"][0]["id"]
    assert g["to_be"][0]["replaces"] == [old]
    assert g["exceptions"][0]["owner"] == "Ada"
    assert len({e["label"] for e in g["edges"] if e["from"] == old}) >= 2
    parked = plan([d], positions={old: {"x": 4, "y": 2}})
    d["process"]["as_is"].insert(0, {"step": "Open", "actor": "Inkoop"})
    d["process"]["to_be"][0]["replaces"] = [15]
    g = plan([d], parked)["graph"]
    assert g["as_is"][1]["id"] == old and g["as_is"][1]["position"] == {"x": 4, "y": 2}
    assert g["blockers"] and not g["to_be"][0]["replaces"]


def test_graph_rejects_closed_loops_and_allows_named_retry():
    d = scan()
    key = plan([d])["graph"]["as_is"][0]["id"]
    loop = {"to": key, "label": "Opnieuw"}
    with pytest.raises(ValueError):
        plan([d], routes={key: [loop]})
    graph = plan([d], routes={key: [loop, {"to": "end_as_is", "label": "Gereed"}]})["graph"]
    assert any(e["to"] == key and e["label"] == "Opnieuw" for e in graph["edges"])


def test_no_stale_plans_or_duplicate_sources():
    result = plan([scan(process_solution="old", plan_solution="old")])
    assert not result["graph"]["to_be"] and result["graph"]["issues"]
    assert not result["resources"]
    with pytest.raises(ValueError):
        plan([scan(), scan()])


def test_resource_choice_governance_privacy_architecture_and_short_names():
    doc = scan()
    doc["process"]["to_be"].extend([
        {"step": "Controleer dagelijks op wijzigingen", "building_block": "task"},
        {"step": "CSV export via CLI", "building_block": "custom"},
        {"step": "Beoordeel parallel onafhankelijke analyses en combineer", "building_block": "bot"},
        {"step": "Betaling goedkeuren", "building_block": "human"}])
    bot = dict(type="bot", name="Orders", id="orders", allowed=True, available=True)
    catalog = [bot, dict(bot, id="denied", allowed=False), dict(bot, id="off", available=False),
               dict(bot, id="private", data_levels=["public"]),
               dict(bot, type="cli", id="wrong", name="CSV export", arch="other"),
               dict(bot, type="cli", id="csv", name="CSV export", arch=platform.machine())]
    resources = design.generate([doc], OPTIONS, catalog)["resources"]
    assert [r["type"] for r in resources] == ["bot", "scout", "cli", "swarm", "human"]
    assert resources[0]["ref"] == "orders" and resources[0]["action"] == "reuse"
    assert resources[2]["ref"] == "csv" and resources[2]["action"] == "reuse"
    assert resources[-1]["action"] == "manual"
    doc["process"]["data_sensitivity"] = "personal"
    assert not design.generate([doc], OPTIONS, catalog)["resources"][0]["ref"]


def test_adapter_fails_closed_for_anonymous_users():
    from api.org_structure import ViewScope

    assert design.accessible_catalog(ViewScope()) == []


def test_recheck_all_refs_and_alternatives_on_every_read(monkeypatch):
    from api.org_structure import ViewScope

    view = ViewScope(email="m@example.org")
    entry = dict(type="bot", name="Orders", id="orders", allowed=True, available=True)
    backup = dict(entry, name="Orders verwerken", id="orders-b")
    resources = [entry, backup]
    monkeypatch.setattr(design, "accessible_catalog", lambda _: resources)
    version = design.generate([scan()], OPTIONS, resources)
    empty = plan([scan()])
    assert design.versions_visible(view, [version, empty]) == [version, empty]
    resources.pop(0)
    assert design.versions_visible(view, [version, empty]) == [empty]
    resources.append(entry)
    resources[0] = dict(backup, data_levels=["public"])
    assert design.versions_visible(view, [version, empty]) == [empty]
    resources[0] = dict(backup, name="Changed")
    assert design.versions_visible(view, [version, empty]) == [empty]


def test_admin_legacy_snapshot_original_unchanged_revoked_access_hidden(monkeypatch):
    from api.org_structure import ViewScope, SCOPE_ALL

    admin = ViewScope(email="m@example.org", scope=SCOPE_ALL)
    member = ViewScope(email="u@example.org")
    original = {"report_version": "1.2", "start_date": "2027-01-04", "weeks": 6,
                "groups": [{"name": "C", "rows": [{"name": "One", "start_week": 2,
                                                     "links": [{"type": "bot", "ref": "orders"}]}]}],
                "phases": [{"name": "Intro"}], "steering_weeks": [4]}
    before = copy.deepcopy(original)
    resources = [dict(type="bot", id="orders", name="Orders", allowed=True, available=True)]
    monkeypatch.setattr(design, "accessible_catalog", lambda _: resources)
    with pytest.raises(PermissionError):
        design.legacy_roadmap(member, original, resources)
    with pytest.raises(PermissionError):
        design.legacy_roadmap(admin, original, [])
    version = design.legacy_roadmap(admin, original, resources)
    assert before == original
    assert version["roadmap"]["rows"][0]["fixed"]
    assert version["roadmap"]["document"] == studio_roadmap.clean_roadmap(original)
    assert version["roadmap"]["legacy_digest"] == design.legacy_roadmap(admin, original, resources)["roadmap"]["legacy_digest"]
    assert design.versions_visible(admin, [version]) == [version]
    assert design.versions_visible(member, [version]) == []
    resources.clear()
    assert design.versions_visible(admin, [version]) == []


def test_prevent_untrusted_cli_discovery_or_credentials_in_output(monkeypatch, tmp_path):
    monkeypatch.setattr(design.studio, "_dir", lambda: tmp_path)
    entry = dict(type="cli", id="orders", name="Orders", users=["ops@example.org"], available=True,
                 command="never echo this", token="TEST_ONLY")
    (tmp_path / "resource-catalog.json").write_text(json.dumps([entry]))
    assert design._registered("other@example.org") == []
    rows = design._registered("ops@example.org")
    assert rows == [dict(type="cli", id="orders", name="Orders", available=True, allowed=True)]


def test_stale_step_route_targets_reset_to_safe_default():
    doc = scan()
    doc["process"]["as_is"].append({"step": "Stage 2", "actor": "Ada"})
    first, second = plan([doc])["graph"]["as_is"]
    original = plan([doc], routes={first["id"]: [{"to": second["id"], "label": "OK"},
                                                 {"to": "escalate_as_is", "label": "Fout"}]})
    doc["process"]["as_is"].pop()
    graph = plan([doc], original)["graph"]
    assert graph["issues"] and not graph["routes"]
    assert not any(e["to"] == second["id"] for e in graph["edges"])


def test_slots_use_real_remaining_capacity_distinct_roles_independent():
    docs = [scan(), scan(2), scan(3, owner="finance")]
    first, second, third = [r["id"] for r in plan(docs)["roadmap"]["rows"] if r["kind"] == "fundament"]
    patches = {first: {"hours": 3}, second: {"hours": 5}, third: {"hours": 8}}
    route = plan(docs, capacity={"finance": 4}, overrides=patches)["roadmap"]
    tasks = {r["id"]: r for r in route["rows"]}
    assert [tasks[k]["start_week"] for k in patches] == [1, 1, 1]
    assert [tasks[k]["weeks"] for k in patches] == [1, 1, 2]


def test_catalog_scopes(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from api import cron_scope, bot_scout, org_structure
    from api.governance import enforce, loader, resolver, resource_scope

    monkeypatch.setattr(design.studio, "_dir", lambda: tmp_path)
    monkeypatch.setattr(loader, "get_policy", lambda: SimpleNamespace(enabled=True))
    monkeypatch.setattr(enforce, "subject_from_identity", lambda *a: object())
    monkeypatch.setattr(resolver, "resolve_effective_access", lambda *a: SimpleNamespace(has_permission=lambda p: True))
    monkeypatch.setattr(enforce, "evaluate_request", lambda *a: SimpleNamespace(allow=True))
    monkeypatch.setattr(enforce, "is_profile_allowed_for", lambda i, name: name != "hidden")
    monkeypatch.setattr(studio_roadmap.World, "bots", lambda self: {"public", "hidden"})
    monkeypatch.setattr(studio_roadmap.World, "skills", lambda self: {"book": True, "secret": True, "off": False})
    monkeypatch.setattr(resource_scope, "allowed", lambda access, kind, name: name == "book")
    jobs = {"a": ("bot", dict(name="Job", enabled=True)),
            "b": ("bot", dict(name="Scope", enabled=True)),
            "c": ("bot", dict(name="Scout", enabled=True, managed_by=bot_scout.MANAGED_BY,
                               owner_email="ops@example.org")),
            "d": ("bot", dict(name="Other", enabled=True, managed_by=bot_scout.MANAGED_BY,
                               owner_email="other@example.org"))}
    monkeypatch.setattr(studio_roadmap.World, "jobs", lambda self: jobs)
    monkeypatch.setattr(cron_scope, "identity_sees_cron_row", lambda i, job, **kw: job["name"] != "Scope")
    got = design.accessible_catalog(org_structure.ViewScope(email="ops@example.org"))
    assert {(c["type"], c["name"]) for c in got} == {("bot", "public"), ("skill", "book"),
                                                     ("task", "Job"), ("scout", "Scout")}


def test_arch_and_data_bound_registry_with_cost_tiebreak():
    d = scan()
    d["process"]["to_be"] = [dict(step="CSV export via CLI", building_block="custom")]
    tool = dict(type="cli", id="expensive", name="Export CSV", allowed=True, available=True,
                cost_cents=20, reliability=99)
    registry = [dict(tool, id="not-arm", arch="other"), tool, dict(tool, id="cheap", cost_cents=10),
                dict(tool, id="flaky", reliability=75, cost_cents=1)]
    choice = design.generate([d], OPTIONS, registry)["resources"][0]
    assert choice["ref"] == "cheap"
    assert choice["alternative_refs"] == ["expensive", "flaky"]


def test_native_diagram_escapes_all_source_and_rejects_bad_options():
    d = scan()
    d["process"]["as_is"][0].update(step='click x "https://x" <b> %%{init', actor='call f()')
    presentation = plan([d])["roadmap"]["document"]
    assert all("<" not in diag["source"] and "click" not in diag["source"] for diag in presentation["diagrams"])
    with pytest.raises(ValueError):
        plan([d], start_date="2027-01-04malformed")
