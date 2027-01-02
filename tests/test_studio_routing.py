from types import SimpleNamespace
from api import (
    studio,
    studio_design as design,
    studio_routing as routing,
    studio_results,
)


def test_prompts_and_review_only_components():
    for prompt in [studio.DISCOVER, studio.DESIGN, studio.PLAYBOOK]:
        assert all(
            w in prompt.lower()
            for w in [
                "scheduled task",
                "swarm",
                "scout",
                "cli",
                "mcp",
                "bot screen",
                "skill",
                "mfa",
            ]
        )
    for kind in routing.ADVISORY:
        (c,) = studio.clean_components(
            [dict(type=kind, name="Orders", why="Controle", prompt="NO", schedule="NO")]
        )
        assert (
            c["type"] == kind
            and c["why"] == "Controle"
            and "prompt" not in c
            and "schedule" not in c
        )
    assert (
        studio.clean_components([dict(type="skill", reuse="private")])[0]["reuse"] == ""
    )
    assert (
        studio.clean_process(dict(to_be=[dict(step="Check", reuse=["private"])]))[
            "to_be"
        ][0]["reuse"]
        == []
    )


def test_scope_and_plans(monkeypatch):
    cfg = dict(
        id="uc_a",
        title="Bestellen",
        owner="a@example.com",
        process=dict(data_sensitivity="internal"),
        opportunities=[
            dict(
                id="o1",
                title="Ordercontrole",
                solutions=[
                    dict(
                        id="o1s1",
                        title="Ochtendrapport",
                        building_block="task",
                        how="Vergelijk aantallen",
                        execution=dict(
                            trigger="Maandag 09.00",
                            owner="Hoofd inkoop",
                            tools=[dict(type="mcp", name="ERP orders lezen")],
                            fallback="Leg ontbrekende orders apart",
                            why="Vast ritme",
                            review="Controleer de bron",
                        ),
                    ),
                    dict(
                        id="o1s2",
                        title="Wijzigingen volgen",
                        building_block="scout",
                        execution=dict(
                            trigger="Nieuwe status",
                            tools=[dict(type="screen", name="Inkoopbot")],
                        ),
                    ),
                ],
            )
        ],
    )
    entries = [
        dict(
            type="mcp", id="erp:" + op, name="ERP · " + op, available=True, allowed=True
        )
        for op in ("list_orders", "delete_orders")
    ]
    entries.append(
        dict(type="screen", id="inkoop", name="Inkoopbot", allowed=True, available=True)
    )
    plan = design.generate(
        [cfg], dict(start_date="2027-01-11", weekly_hours=8), entries
    )
    data = studio_results.generate([cfg], {}, plan)
    a, b = data["quickscan"]["diagrams"][0]["plans"]
    assert (
        a["trigger"] == "Maandag 09.00"
        and a["role"] == "Geplande taak"
        and b["role"] == "Scout"
    )
    assert (
        "list_orders" in str(a)
        and "list_orders" not in str(b)
        and "Inkoopbot" in str(b)
    )
    assert "delete_orders" not in str(data)
    html = studio_results.export(data, "html")[2].decode()
    assert "Hoofd inkoop" in html and "Leg ontbrekende orders apart" in html
    monkeypatch.setattr(design, "accessible_catalog", lambda _: entries)
    user = SimpleNamespace(email="a@example.com")
    assert design.versions_visible(user, [plan])
    entries.pop()
    assert not design.versions_visible(user, [plan])
    assert not routing.mcp_score("erp:delete_orders", "ERP orders lezen")
    assert not routing.mcp_score("erp:list_orders", "CRM orders lezen")
    assert "list_orders" not in routing.prompt_context(entries, "internal")


def test_catalog_is_passive_and_filtered(monkeypatch, tmp_path):
    from api import routes, bot_screens
    import shutil

    monkeypatch.setattr(
        routes, "get_config", lambda: dict(mcp_servers=dict(erp={}, hidden={}))
    )
    monkeypatch.setattr(routes, "_mcp_runtime_status_by_name", lambda: {})
    monkeypatch.setattr(
        routes,
        "_mcp_tools_from_runtime_status",
        lambda *_: [
            dict(name="get_orders", server=s, active=s != "offline", enabled=True)
            for s in ("erp", "hidden", "offline")
        ],
    )
    monkeypatch.setattr(
        routes,
        "_mcp_filter_inventory",
        lambda access, s, t: (s, [i for i in t if i["server"] != "hidden"]),
    )
    monkeypatch.setattr(bot_screens, "_screen_names", lambda: ["observer", "operator"])
    monkeypatch.setattr(
        bot_screens, "_rights", lambda email, name, i: dict(control=name == "operator")
    )
    monkeypatch.setattr(bot_screens, "_home", lambda name: tmp_path)
    (tmp_path / "bot-desktop").mkdir()
    monkeypatch.setattr(
        shutil, "which", lambda name: "/bin/" + name if name != "missing" else None
    )
    rights = SimpleNamespace(
        grants=SimpleNamespace(
            cli_commands={"*", "gws", "blocked", "missing"},
            cli_denied_commands={"blocked"},
        ),
        allows=lambda *_: True,
        has_permission=lambda *_: True,
    )
    items = list(
        routing.live_tools(
            dict(email="a@test.invalid"),
            rights,
            SimpleNamespace(roles={}, groups={}),
            lambda _: True,
        )
    )
    assert {i["id"] for i in items} == {"erp:get_orders", "operator", "gws"}


def test_long_explanation_and_acceptance_criteria_survive_round_trip():
    long = "Controleer ordergegevens en overleg met de werkplaats. " * 9 + "Noor beslist."
    sol = dict(title="Ordercontrole", how=long, test=long, execution=dict(review=long[:350]))
    points = studio.clean_opportunities([dict(title="Dubbele orders", solutions=[sol])])
    saved = studio.clean_opportunities(points)[0]["solutions"][0]
    assert saved["how"] == saved["test"] == long
    assert saved["execution"]["review"] == long[:350].strip()
    assert studio._plan_text(long * 4).endswith("…")
