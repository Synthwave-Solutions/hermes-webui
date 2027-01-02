import base64
import re
import xml.etree.ElementTree as ET

from api import studio_results as r


def test_template_graphs_and_isolation():
    doc = dict(
        id="uc_a",
        title="Klant",
        owner="private@example.org",
        opportunities=[
            dict(
                id="o1",
                title="Overtypen",
                pain="Traag",
                cause="Losse bestanden",
                evidence="PRIVÉ",
                solutions=[
                    dict(
                        id="o1s1",
                        title="Mail analyseren",
                        how="Vergelijk Excel met Outlook",
                        impact=4,
                        effort=2,
                    )
                ],
            )
        ],
    )
    data = r.generate([doc], {}, {})
    page = r.export(data, "html")[2].decode()
    assert "PRIVÉ" not in page and "private@example.org" not in page
    assert "Losse bestanden" in page and "Voorstel ter bespreking" in page
    assert (
        'class="workflow"' in page and 'class="sa"' in page and 'class="quad"' in page
    )
    assert 'src="http' not in page and 'href="http' not in page
    figures = re.findall(
        r'<figure [^>]+><img src="data:image/svg\+xml;base64,([^"]+)', page
    )
    assert len(figures) == 3
    flow, matrix, network = [
        " ".join(ET.fromstring(base64.b64decode(v)).itertext()) for v in figures
    ]
    assert "Jullie team" in flow and "De AI-agent" in flow and "Nee" in flow
    assert "Inspanning" in matrix and "Impact" in matrix
    assert "Outlook" in network and "Excel" in network
    assert "Nog te controleren" not in page
    assert "doc-cover__photo" in page and "Reviewconcept" in page
    assert r.export(data, "html")[2].decode() == page
    # Saved historical versions retain their original export route.
    del data["quickscan"]
    assert 'class="workflow"' not in r.export(data, "html")[2].decode()
