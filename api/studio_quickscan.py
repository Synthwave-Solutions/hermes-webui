"""Portable This Memento export from the same frozen, redacted data as Studio advice."""

import base64
import re
from jinja2 import Environment, StrictUndefined
from api import studio_figures as figures


def _svg(source):
    return "data:image/svg+xml;base64," + base64.b64encode(source.encode()).decode()


def _logos(assets, uri, text):
    # Only ship trusted local connector icons, never URLs or paths from a dossier.
    brands = assets.parents[1] / "static" / "connector-brands"
    apps = {}
    for key, name in (
        ("outlook", "Outlook"),
        ("microsoft-excel", "Excel"),
        ("microsoft-teams", "Teams"),
        ("google-drive", "Google Drive"),
        ("google-mail", "Gmail"),
        ("google-sheet", "Google Sheets"),
        ("hubspot", "HubSpot"),
        ("slack", "Slack"),
        ("notion", "Notion"),
        ("jira", "Jira"),
        ("salesforce", "Salesforce"),
        ("github", "GitHub"),
    ):
        path = brands / (key + ".svg")
        if path.is_file() and re.search(r"\b" + re.escape(name) + r"\b", text, re.I):
            apps[name] = uri(path, "image/svg+xml")
    return apps


def render(result, skill, assets, score_table, uri):
    blocks = result["blocks"]
    scan = result["quickscan"]
    groups = []
    for kind, *values in blocks:
        if kind == "chapter":
            groups.append([])
        else:
            groups[-1].append((kind, values))

    def items(group, kind):
        return [v for k, v in groups[group] if k == kind]

    points, apps = [], {}
    for summary, source in zip(items(1, "summary"), scan["diagrams"], strict=True):
        i, title, now, after = summary
        actions, steps = source["actions"], source["steps"]
        tools = items(i + 1, "tool")[0][0]
        paragraphs = items(i + 1, "p")
        context = paragraphs[0][0] if groups[i + 1][1][0] == "p" else ""
        logos = _logos(
            assets,
            uri,
            " ".join([tools, now, context, *[s for a in actions for s in a]]),
        )
        apps.update(logos)
        points.append(
            dict(
                titel=title,
                nu=now.removeprefix("Vandaag · "),
                straks=after.removeprefix("Met AI · ") or "Nog te bepalen",
                kern=items(i + 1, "pain")[0][0],
                context=context,
                acties=actions
                or [["Eerste stap", "Werk een voorstel uit met de proceseigenaar."]],
                tools=tools,
                plannen=source.get("plans") or [],
                apps=list(logos),
                stappen=[
                    [
                        num,
                        role if actor in ("agent", "mens", "") else actor,
                        label,
                        route,
                    ]
                    for num, role, actor, label, route in items(i + 1, "flow")
                ],
                uitzonderingen=source["exceptions"],
                flow=_svg(figures.flow(i, title, steps, actions)),
                bijschrift=title
                + (
                    " · Voorgestelde workflow uit de deepdive."
                    if steps
                    else " · Voorstel ter bespreking. Bevestig de stappen en uitzonderingen in de deepdive."
                ),
            )
        )
    n = len(points)
    goals = items(1, "goal")[0][0]
    priorities = items(n + 2, "priority")[1:]
    matrices = [
        _svg(figures.matrix(priorities[i : i + 12]))
        for i in range(0, len(priorities), 12)
    ]
    rows = [
        [
            j,
            name,
            point,
            ("Laag", "Laag", "Matig", "Hoog", "Zeer hoog")[impact - 1],
            ("Zeer laag", "Laag", "Middel", "Hoog", "Zeer hoog")[effort - 1],
            quad,
            ("t1" if effort < 3 else "t2") if impact >= 4 else "tl",
        ]
        for j, name, point, impact, effort, quad in priorities
    ]
    css = "".join(
        "@font-face{font-family:%s;font-weight:%s;src:url(%s)}"
        % (*f.stem.split("-"), uri(f, "font/woff2"))
        for f in sorted(assets.glob("*.woff2"))
    )
    css += "".join(
        (assets / (file + ".css")).read_text(encoding="utf-8")
        for file in (
            "colors",
            "typography",
            "spacing",
            "effects",
            "base",
            "document-kit",
            "reference",
        )
    )
    css += (skill / "quickscan.css").read_text(encoding="utf-8")
    css += """
    .doc-body{overflow-wrap:anywhere}.doc-frame{table-layout:fixed}
    .doc .ovt,.doc .step{break-inside:avoid}
    .doc .doc-table th{overflow-wrap:normal}.doc .doc-table td{word-break:normal}
    .doc .together,.doc .why{break-inside:avoid}
    .doc .tag{white-space:normal}.doc .ovt-grid{break-inside:auto}
    .doc .qs-steps table{table-layout:fixed}
    .doc .qs-steps th:first-child{width:9%}
    .doc .qs-steps th:nth-child(2){width:25%}
    .doc .qs-steps th:nth-child(3){width:39%}
    .doc .qs-steps td:nth-child(2){overflow-wrap:break-word}
    .doc .qs-steps tr,.doc .qs-plan tr,.doc .qs-plan li{break-inside:avoid}
    .doc .qs-plan{break-before:page}
    .doc .qs-plan .qs-status{font:700 12px Montserrat,sans-serif;color:#075985;
        letter-spacing:.06em;text-transform:uppercase;break-after:avoid}
    .doc .qs-plan h3{margin:10px 0 15px;font-size:23px}
    .doc .qs-plan h4{font:700 16px Montserrat,sans-serif;margin:20px 0 8px;break-after:avoid}
    .doc .qs-plan .qs-action{padding:14px 18px;background:#e7f5ff;border-left:4px solid #009dff;
        border-radius:0 10px 10px 0;break-inside:avoid}
    .doc .qs-plan .qs-action p{margin:6px 0 0}
    .doc .qs-plan .doc-table{table-layout:fixed}
    .doc .qs-plan .doc-table th:first-child{width:26%}
    .doc .qs-plan .doc-table td:first-child{font-weight:700;color:#0f172a}
    .doc .qs-plan .doc-table td{font-size:15px;line-height:1.55;padding:9px 13px}
    .doc .qs-plan .doc-list{margin-top:5px}
    .doc .qs-plan .doc-list li{margin:3px 0}
    .doc .qs-plan .qs-resources{break-inside:avoid}
    .doc figure.workflow img{max-height:228mm}
    .doc figure.workflow figcaption{break-before:avoid}
    @media print{.score-data{display:none}}
    """
    template = Environment(autoescape=True, undefined=StrictUndefined).from_string(
        (skill / "quickscan.html.j2").read_text(encoding="utf-8")
    )
    return template.render(
        css=css,
        synthwave=uri(assets.parents[1] / "static" / "synthwave-logo.png", "image/png"),
        klant=result["title"],
        cover=uri(assets / "cover.png", "image/png"),
        logo="",
        datum=scan["date"],
        roadmap="",
        inleiding=[
            "Dank voor jullie inbreng. Het doel van deze quickscan is om samen te bepalen waar een eerste proef het meeste oplevert.",
            goals.rstrip(".") + ".",
            (
                (points[0]["context"] or points[0]["nu"]).rstrip(".") + "."
                if points
                else "Breng eerst de knelpunten met de betrokken medewerkers in kaart."
            ),
        ],
        leeswijzer=items(0, "p")[1][0],
        overzicht="Vergelijk de huidige werkwijze met het voorstel per knelpunt.",
        doel=goals,
        punten=points,
        apps=apps,
        verbinding="De Super Agent kan de controles en overdracht tussen stappen begeleiden.",
        afweging="Impact volgt uit de scan. De inspanning is een inschatting. Toets beide in de pilot. De nummers verwijzen naar de tabel.",
        matrices=matrices,
        scores=score_table(blocks),
        oplossingen=rows,
        advies="Begin met de randvoorwaarden en toets elke stap aan de nulmeting.",
        stappen=scan["plan"],
        adoptie=items(n + 3, "p")[-2][0],
        keuzes=[items(n + 3, "p")[-1][0]],
        fundament=items(n + 4, "p")[0][0],
        agentbeeld=_svg(figures.network(apps)),
        koppelingen=items(n + 4, "link"),
        voordelen=[
            [
                "Broncontrole",
                "Controleer het voorstel naast de oorspronkelijke aanvraag.",
            ],
            [
                "Beslissing",
                "De verantwoordelijke medewerker beslist over vrijgave en herstel.",
            ],
        ],
        conclusie=[items(n + 5, "p")[0][0]],
        begrippen=[v[0].split(" · ", 1) for v in items(n + 6, "p")[:-1]],
        colofon=items(n + 6, "p")[-1][0],
    )
