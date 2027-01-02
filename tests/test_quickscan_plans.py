"""Client-facing implementation plans stay with their own pain point."""
import re

from api import studio_results


def fixture():
    doc = dict(id="uc_a", title="Aanvragen", owner="private@example.invalid",
               opportunities=[dict(id=f"o{i}", title=f"Knelpunt {i}", pain="Overtypen", cause="Losse bestanden",
                                   solutions=[dict(id=f"o{i}s1", title="Aanvraag beoordelen", how="Vergelijk Excel met Outlook",
                                                   impact=4, effort=2)]) for i in [1, 2]])
    result = studio_results.generate([doc], {}, {})
    for diagram in result["quickscan"]["diagrams"]:
        diagram.pop("plans", None)
    return result


def page(data):
    return studio_results.export(data, "html")[2].decode()


def test_template_keeps_legacy_reports_without_inventing_plans():
    old = page(fixture())
    assert 'class="qs-plan"' not in old
    assert old.count('class="workflow"') == 2


def test_template_plans_and_captions_keep_order_and_escape_inputs():
    data = fixture()
    for i, d in enumerate(data["quickscan"]["diagrams"], 1):
        d["plans"] = [
            dict(title=f"Pilot {i}.{j}", role="Controlebot", trigger="Bij een nieuw bericht",
                 owner="Team Service", tools=["Outlook", "Excel"], action="Zoek het dossier",
                 test="Toets een foutieve code", review="Controleer de bron", fallback="Zet apart",
                 why="Vermijdt dubbel werk", resources=["Toegang te bevestigen", "<script>bad()</script>"])
            for j in [1, 2]
        ]
    rendered = page(data)
    assert rendered.count('class="qs-plan"') == 4
    for part in ("Controlebot", "Bij een nieuw bericht", "Team Service", "Outlook", "Excel", "Zoek het dossier",
                 "Toets een foutieve code", "Controleer de bron", "Zet apart", "Vermijdt dubbel werk",
                 "Toegang te bevestigen", "Voorgesteld", "&lt;script&gt;bad()&lt;/script&gt;"):
        assert part in rendered
    assert "<script>" not in rendered
    order = [rendered.index(s) for s in ("Pilot 1.1", "Pilot 1.2", "Figuur 1.", "Pilot 2.1", "Pilot 2.2", "Figuur 2.")]
    assert sorted(order) == order
    assert re.findall(r"<figcaption>Figuur (\d+)\.", rendered) == ["1", "2", "3", "4"]


def test_missing_details_and_many_matrix_pages():
    data = fixture()
    d = data["quickscan"]["diagrams"][0]
    d["plans"] = [dict(title="Concept")]
    idx = next(i for i, item in enumerate(data["blocks"]) if item[0] == "priority")
    data["blocks"][idx+1:idx+1] = [["priority", i, f"Optie {i}", 1, 4, 3, "Project"] for i in range(3, 15)]
    rendered = page(data)
    assert "Nog te bevestigen" in rendered
    assert re.findall(r"<figcaption>Figuur (\d+)\.", rendered) == ["1", "2", "3", "4", "5"]
