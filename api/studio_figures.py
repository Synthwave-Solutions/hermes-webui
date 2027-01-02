"""Portable AI Quickscan figures. All SVG markup is local and all labels are data."""
from __future__ import annotations

import base64
import html
import math
import re
import textwrap
import xml.etree.ElementTree as ET
from collections import Counter

NAVY = "#1c3060"
BLUE = "#0074ca"
COLORS = (NAVY, BLUE, "#008388", "#1e7546", "#663e8e", "#4b5d78")


def _text(value):
    clean = re.sub(r"[\x00-\x1f\ud800-\udfff\ufffe\uffff]", " ", str(value or ""))
    return " ".join(clean.split())[:600]


def _lines(value, chars, count):
    lines = textwrap.wrap(_text(value), chars)
    if len(lines) > count:
        lines = lines[:count]
        lines[-1] = lines[-1][:chars-1].rstrip() + "…"
    return lines


class _Figure:
    def __init__(self, height, title):
        self.items = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="650" height="{height}" viewBox="0 0 650 {height}" role="img">',
            f'<title>{html.escape(_text(title))}</title>',
        ]

    def add(self, markup):
        self.items.append(markup)

    def done(self):
        return "".join(self.items) + "</svg>"

    def rect(self, x, y, w, h, color, stroke="none", r=12):
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{color}" '
                 f'stroke="{stroke}" stroke-width="1.5"/>')

    def label(self, x, y, value, color=NAVY, size=16, weight=500, width=260, count=1):
        lines = _lines(value, max(4, int(width / (size * .58))), count)
        for i, line in enumerate(lines):
            offset = y + size * .33 + (i - (len(lines) - 1) / 2) * (size + 4)
            self.add(f'<text x="{x}" y="{offset:g}" font-family="Arial,sans-serif" font-size="{size}" '
                     f'fill="{color}" font-weight="{weight}" text-anchor="middle">{html.escape(line)}</text>')

    def arrow(self, path, dashed=False):
        dash = ' stroke-dasharray="6 5"' if dashed else ""
        self.add(f'<path d="{path}" stroke="#385273" stroke-width="2" fill="none" marker-end="url(#arr)"{dash}/>')


def flow(index, title, steps, actions):
    """Describe the proposed sequence, then show an explicit human review loop.

    Named outgoing routes stay with their originating step. The final gate is
    labelled a proposal rather than asserting it is a current business rule.
    """
    nodes = []
    for step in steps:
        label = _text(step.get("label") or step.get("step"))
        if not label:
            continue
        actor = _text(step.get("actor"))
        team = step.get("building_block") in ("human", "mens") or (
            not step.get("building_block") and actor.lower() in ("mens", "medewerker", "team"))
        routes = " / ".join(_text(x) for x in step.get("routes") or [] if x)
        nodes.append((team, actor, label, routes))
    # Reuse a recorded human check as the gate. Never put booking, sending,
    # or other final actions before approval and then ask for approval again.
    review = ""
    result = "Leg het goedgekeurde resultaat vast."
    for j in range(len(nodes)-1, -1, -1):
        team, _, label, routes = nodes[j]
        if team and re.search(r"beoord|goedkeur|akkoord|keur |beslis|contro|toets|review|approve|\bja\b|\bnee\b", label+" "+routes, re.I):
            review = label
            if nodes[j+1:]:
                result = nodes[-1][2]
                if j+2 < len(nodes):
                    result = f"Na {len(nodes)-j-2} vervolgstappen · {result}"
            nodes = nodes[:j]
            break
    if not review and nodes and re.match(r"(boek|bevestig|verstuur|verzend|publiceer|send|publish)\b", nodes[-1][2], re.I):
        result = nodes.pop()[2]
    if not nodes and steps:
        nodes.append((True, "Medewerker", "Open het voorstel en de bijbehorende bronnen.", ""))
    if not nodes:
        nodes.append((True, "Medewerker", "Kies een dossier en bevestig de toegestane bronnen.", ""))
        for action in actions:
            if isinstance(action, (list, tuple)) and action:
                name, detail = _text(action[0]), _text(action[1] if len(action) > 1 else "")
                if name or detail:
                    nodes.append((False, name if detail else "AI-agent", detail or name, ""))
        if len(nodes) == 1:
            nodes.append((False, "AI-agent", "Maak een voorstel en markeer ontbrekende gegevens.", ""))
    # Detailed steps and branch labels are also printed in the report text.
    # Give long workflows a bounded overview, never shrink the labels.
    if len(nodes) > 4:
        nodes = [nodes[0], (True, "Overzicht", f"{len(nodes)-2} tussenstappen, zie procesbeschrijving.", ""), nodes[-1]]
    compact = len(nodes) >= 3
    if compact:
        nodes = [(team, _lines(actor, 27, 1)[0] if actor else "",
                  " ".join(_lines(label, 24, 2)), " ".join(_lines(routes, 29, 1)) if not routes.startswith("→") else "")
                 for team, actor, label, routes in nodes]
    y = 131
    boxes = []
    for team, actor, label, routes in nodes:
        height = 28 + 20 * len(_lines(label, 24, 4))
        height += 19 * len(_lines(actor, 27, 2)) + 18 * len(_lines(routes, 29, 3))
        boxes.append((160 if team else 490, y, height, actor, label, routes))
        y += height + (26 if compact else 40)
    gate = y + 80
    bottom = gate + 322
    f = _Figure(bottom + 58, title)
    f.add('<defs><marker id="arr" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto">'
          '<path d="M0 0L6 3L0 6Z" fill="#385273"/></marker></defs>')
    f.label(325, 14, f"Voorstel · pijnpunt {_text(index)}", BLUE, 14, 700)
    f.label(325, 47, title or "Procesvoorstel", NAVY, 20, 700, 618, 2)
    f.rect(2, 78, 315, bottom-78, "#fff6e2")
    f.rect(333, 78, 315, bottom-78, "#eaf5ff")
    f.label(160, 104, "Jullie team", "#89540b", 19, 700)
    f.label(490, 104, "De AI-agent", BLUE, 19, 700)
    for i, (x, top, height, actor, label, routes) in enumerate(boxes):
        f.rect(x-122, top, 244, height, "white", "#e4bc79" if x == 160 else "#a9c5e1")
        pos = top + 14
        for value, size, weight, color, limit, chars in (
            (actor, 14, 700, "#89540b" if x == 160 else BLUE, 2, 27),
            (label, 16, 600, NAVY, 4, 24),
            (routes, 13, 500, "#385273", 3, 29),
        ):
            for line in _lines(value, chars, limit):
                f.label(x, pos+size/2, line, color, size, weight, 233)
                pos += size+4
        nx, ny = boxes[i+1][:2] if i+1 < len(boxes) else (160, gate-78)
        f.arrow(f"M{x} {top+height}V{ny-20}H{nx}V{ny}")
    f.add(f'<path d="M160 {gate-78}L300 {gate}L160 {gate+78}L20 {gate}Z" stroke="#be8427" '
          'stroke-width="2" fill="white"/>')
    if review:
        f.label(160, gate-13, review, NAVY, 15, 700, 174, 2)
        if "akkoord" not in review.lower():
            f.label(160, gate+23, "akkoord?", NAVY, 16, 700)
    else:
        f.label(160, gate, "Medewerker akkoord?", NAVY, 16, 700, 148, 2)
    f.arrow(f"M300 {gate}H368")
    f.label(333, gate-16, "Nee", "#92400e", 16, 700)
    f.rect(368, gate-40, 244, 80, "white", "#a9c5e1")
    f.label(490, gate, "Pauzeer de uitvoering en toon de afwijking.", NAVY, 16, 600, 224, 3)
    f.arrow(f"M160 {gate+78}V{gate+112}")
    f.label(181, gate+94, "Ja", "#10754a", 16, 700)
    f.rect(38, gate+112, 244, 80, "#d7f6e5", "#39a66d")
    f.label(160, gate+152, result, NAVY, 16, 600, 224, 3)
    f.arrow(f"M490 {gate+40}V{gate+252}H282")
    f.rect(38, gate+212, 244, 80, "#fff3d4", "#d29c45")
    f.label(160, gate+252, "Corrigeer de gegevens en toets opnieuw.", NAVY, 16, 600, 224, 3)
    f.arrow(f"M38 {gate+252}H10V{131 + boxes[0][2]//2}H{boxes[0][0]-122}", True)
    f.arrow(f"M20 {bottom+28}H64")
    f.label(110, bottom+28, "Vervolg", NAVY, 15)
    f.arrow(f"M178 {bottom+28}H225", True)
    f.label(293, bottom+28, "Opnieuw toetsen", NAVY, 15)
    f.rect(385, bottom+18, 20, 20, "#fff3d4", "#d29c45", 5)
    f.label(440, bottom+28, "Team", NAVY, 15)
    f.rect(498, bottom+18, 20, 20, "#d7f6e5", "#39a66d", 5)
    f.label(570, bottom+28, "Afgerond", NAVY, 15)
    return f.done()


def matrix(rows):
    """Keep the original four impact levels. Expand crowded cells vertically."""
    effects = ["Zeer hoog", "Hoog", "Matig", "Laag"]
    efforts = ["Zeer laag", "Laag", "Middel", "Hoog", "Zeer hoog"]
    dots, counts = [], Counter()
    for number, _, pain, impact, effort, *_ in rows:
        y = effects.index(impact) if impact in effects else max(0, min(3, 5-int(impact)))
        x = efforts.index(effort) if effort in efforts else max(0, min(4, int(effort)-1))
        dots.append((x, y, counts[x, y], int(number), int(pain)))
        counts[x, y] += 1
    heights = [max(72, 38*math.ceil(max(counts[x, y] for x in range(5))/2)) for y in range(4)]
    mid = 70 + sum(heights[:2])
    end = mid + 40 + sum(heights[2:])
    f = _Figure(end+90, "Impact en inspanning")
    for x, y, color, label in [(130,30,"#dcf7ee","Snelle winst"), (330,30,"#e3efff","Grotere projecten"),
                               (130,mid,"#f1f5fa","Kleine verbeteringen"), (330,mid,"#fff2dc","Lagere prioriteit")]:
        w = 195 if x == 130 else 295
        f.rect(x, y, w, (mid if y == 30 else end)-y-5, color)
        f.label(x+w/2, y+21, label, NAVY, 16, 700)
    starts = [70, 70+heights[0], mid+40, mid+40+heights[2]]
    for y, label in enumerate(effects):
        f.label(65, starts[y]+heights[y]/2, label)
    for x, label in enumerate(efforts):
        f.label(178+x*99, end+22, label, NAVY, 15)
    f.label(65, 46, "Impact", BLUE, 17, 700)
    f.label(375, end+65, "Inspanning", BLUE, 17, 700)
    for x, y, i, number, pain in dots:
        total = counts[x, y]
        cx = 178+99*x + (0 if total%2 and i == total-1 else (-20 if i%2 == 0 else 20))
        cy = starts[y]+heights[y]/2 + 38*(i//2-(math.ceil(total/2)-1)/2)
        color = COLORS[(pain-1) % len(COLORS)] if pain else "#0f172a"
        border = color if pain else BLUE
        f.add(f'<circle cx="{cx}" cy="{cy}" r="16" stroke="{border}" stroke-width="2" fill="{color}"/>')
        f.label(cx, cy, str(number), "white", 13 if number >= 100 else 16, 700)
    return f.done()


def _logo(value):
    """Only raster data or static SVG geometry. Reject external and active content."""
    if not isinstance(value, str) or len(value) > 1_500_000:
        return None
    prefix, _, data = value.partition(",")
    if prefix not in ("data:image/png;base64", "data:image/jpeg;base64", "data:image/webp;base64",
                      "data:image/svg+xml;base64"):
        return None
    try:
        raw = base64.b64decode(data, validate=True)
        if "svg+xml" in prefix:
            if b"<!" in raw or b"<?" in raw or b"\0" in raw:
                return None
            root = ET.fromstring(raw.decode("utf-8"))
            if root.tag != "{http://www.w3.org/2000/svg}svg":
                return None
            elements = {"svg", "path", "g", "circle", "rect", "polygon", "polyline", "defs", "line",
                        "ellipse", "title", "linearGradient", "radialGradient", "stop", "clipPath", "mask"}
            for node in root.iter():
                if node.tag.rsplit("}", 1)[-1] not in elements:
                    return None
                for key, text in node.attrib.items():
                    key = key.rsplit("}", 1)[-1].lower()
                    if key.startswith("on") or key in ("style", "href", "src", "base") or "\\" in text:
                        return None
                    if "url" in text.lower() and not re.fullmatch(r"url\(#[\w.-]+\)", text):
                        return None
        elif not raw.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"RIFF")):
            return None
        return value
    except (ValueError, ET.ParseError):
        return None


def network(apps):
    """Two columns of logos or text labels, connected to the proposed hub."""
    count = len(apps)
    rows = max(1, (count+1)//2)
    h = max(490, 147*rows+78)
    cy = (h-48)//2
    f = _Figure(h, "De Super Agent en jullie systemen")
    f.add('<defs><radialGradient id="bg"><stop stop-color="#155895"/><stop offset="1" stop-color="#091932"/>'
          '</radialGradient><pattern id="grid" width="15" height="15" patternUnits="userSpaceOnUse">'
          '<circle cx="7" cy="7" r="1" fill="#ffffff38"/></pattern></defs>')
    f.rect(0, 0, 650, h, "url(#bg)")
    f.rect(0, 0, 650, h, "url(#grid)")
    for r in [125,185,246]:
        f.add(f'<circle cx="325" cy="{cy}" r="{r}" stroke="#83cffb" stroke-dasharray="3 7" fill="none"/>')
    coords = []
    for i, (name, data) in enumerate(apps.items()):
        x = 535 if i%2 else 115
        y = (i//2+.5)*(h-48)/rows
        coords.append((x,y,name,_logo(data)))
        f.add(f'<path d="M{x} {y}L325 {cy}" stroke="#79d8fa" stroke-width="3"/>')
    f.add(f'<circle cx="325" cy="{cy}" r="86" fill="#0c3059" stroke="#6de1ff" stroke-width="3"/>')
    f.label(325, cy, "Super Agent", "white", 23, 700, 115, 2)
    for x, y, name, src in coords:
        if src:
            f.rect(x-41,y-58,82,82,"white")
            f.add(f'<image x="{x-29}" y="{y-46}" width="58" height="58" href="{src}"/>')
            f.label(x,y+47,name,"white",16,700,208,2)
        else:
            f.rect(x-96,y-38,192,76,"white")
            f.label(x,y,name,NAVY,16,700,179,3)
    f.label(325, h-26, "Voorgestelde koppelingen voor de pilot" if count else "Koppelingen nog te bevestigen",
            "#c8eaff", 16, 500, 530)
    return f.done()
