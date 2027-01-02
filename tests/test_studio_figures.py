"""The Quickscan figures are inline, standalone, and have no external dependencies."""
import base64
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

from api.studio_figures import flow, matrix, network

SVG = "{http://www.w3.org/2000/svg}"


def labels(svg):
    tree = ET.fromstring(svg)
    assert tree.tag == SVG + "svg"
    return " ".join(x.text or "" for x in tree.iter(SVG + "text"))


def test_proposed_swimlanes_with_and_without_evidence():
    f = flow(1, 'Orders <script> & "mail"', [], [["Bepaal leverdag", "Zoek datum in order"]])
    assert "<script>" not in f
    text = labels(f)
    for label in ("Bepaal leverdag", "Zoek datum", "Voorstel", "Ja", "Nee", "Jullie team", "De AI-agent"):
        assert label in text
    assert "stroke-dasharray" in f
    steps = [{"label": "Kies klant", "actor": "Team", "building_block": "human"},
             {"label": "Analyseer order", "actor": "Orderbot", "building_block": "bot"},
             {"label": "Vrijgeven", "actor": "Team", "building_block": "human"}]
    text = labels(flow(2, "Bestellen", steps, []))
    assert "Kies klant" in text and "Analyseer order" in text and "Vrijgeven" in text
    assert "Voorstel" in labels(flow(3, "", [], []))


def test_matrix_shared_coordinates_and_dutch_levels():
    rows = [[i, "Verbetering", i, "Hoog", "Laag", "Snelle winst", "t1"] for i in range(1, 21)]
    rows.append([21, "Andere", 0, "Matig", "Middel", "Lagere prioriteit", "tl"])
    tree = ET.fromstring(matrix(rows))
    circles = list(tree.iter(SVG + "circle"))
    assert len({(n.get("cx"), n.get("cy")) for n in circles}) == len(rows)
    assert "#1c3060" == circles[0].get("fill")
    assert set(str(i) for i in range(1, 22)) <= {t.text for t in tree.iter(SVG + "text")}
    assert "Impact" in labels(matrix([]))
    assert "Inspanning" in labels(matrix([[1, "X", 1, 5, 2, "snelle winst", "t1"]]))


def test_network_local_logo_and_untrusted_inputs():
    def icon(source):
        return "data:image/svg+xml;base64," + base64.b64encode(source.encode()).decode()
    logo = icon('<svg xmlns="http://www.w3.org/2000/svg"><path d="M1 1L4 2"/></svg>')
    active = icon('<svg xmlns="http://www.w3.org/2000/svg" onload="bad()"></svg>')
    svg = network({"Mail & Agenda": logo, "<tag>": active, "Service": "https://example.test/x",
                   "Kantoor": "data:image/png;base64,%%", "Scanner": icon("<svg><script>1</script></svg>")})
    text = labels(svg)
    assert "Mail & Agenda" in text and "Service" in text and "<tag>" in text
    assert "<tag>" not in svg and active not in svg and "example.test" not in svg
    assert len(list(ET.fromstring(svg).iter(SVG + "image"))) == 1
    assert "Super Agent" in labels(network({}))
    assert "Tool 19" in labels(network({f"Tool {i}": "" for i in range(20)}))


def test_concurrent_reports_do_not_mix_titles():
    with ThreadPoolExecutor(max_workers=4) as pool:
        rendered = list(pool.map(lambda i: flow(i, f"Scan_{i:03d}", [], []), range(30)))
    for i, svg in enumerate(rendered):
        assert f"Scan_{i:03d}" in labels(svg) and svg.count("<svg ") == 1


def test_existing_human_approval_precedes_booking_and_only_one_decision():
    steps = [
        {"label":"Analyseer aanvraag", "building_block":"bot"},
        {"label":"Beoordeel voorstel", "building_block":"human", "routes":["Ja → stap 3","Nee → stap 1"]},
        {"label":"Boek en bevestig", "building_block":"task", "routes":["→ einde"]},
    ]
    svg = flow(1, "Order", steps, [])
    assert svg.count("Boek en bevestig") == 1
    assert svg.index("Beoordeel") < svg.index('fill="#d7f6e5"') < svg.index("Boek en bevestig")
    assert labels(svg).count("akkoord?") == 1
    long_flow = flow(2, "Overzicht", steps[:1]*17 + steps, [])
    assert int(ET.fromstring(long_flow).attrib["height"]) <= 1150
