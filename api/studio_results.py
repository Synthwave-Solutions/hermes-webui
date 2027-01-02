"""Frozen Studio advice, its business case, and evidence from authorised runs.

Amounts crossing the API are EUR on input and integer cents on output.
Only the primary scan is monetised. Companion scans inform the roadmap.
"""
from __future__ import annotations

import base64
import html
from functools import lru_cache
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import zipfile
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

from api import value_tracking


def _round(number):
    return int(Decimal(str(number)).to_integral_value(rounding=ROUND_HALF_UP))


def _number(options, key, default=None, *, low=0, high=100000000, scale=1):
    raw = options.get(key)
    if raw is None or raw == "":
        return default
    try:
        if len(str(raw)) > 24 or 'e' in str(raw).lower():
            raise ValueError
        number = Decimal(str(raw)) * scale
        if not number.is_finite() or not (low * scale <= number <= high * scale) or number != int(number):
            raise ValueError
        return int(number)
    except (InvalidOperation, ValueError):
        raise ValueError(f"Ongeldige waarde voor {key}") from None


def _cost_lines(options):
    lines = options.get("cost_lines", [])
    if not isinstance(lines, list) or len(lines) > 100:
        raise ValueError("Ongeldige kostenregels")
    out = []
    for line in lines:
        if not isinstance(line, dict) or line.get("period") not in ("once", "month"):
            raise ValueError("Kostenperiode ontbreekt")
        amount = _number(line, "amount", scale=100)
        label = str(line.get("label") or "").strip()[:100]
        if amount is None or not label or line.get("currency", "EUR") != "EUR":
            raise ValueError("Vul per kostenregel een naam en bedrag in euro in")
        parts = line.get("shares", [])
        if not isinstance(parts, list) or len(parts) > 50:
            raise ValueError("Ongeldige kostenverdeling")
        shares, points, allocated = [], 0, 0
        for part in parts:
            if not isinstance(part, dict) or not str(part.get("name") or "").strip():
                raise ValueError("Kostenplaats ontbreekt")
            pct = _number(part, "pct", high=100, scale=100)
            if not pct:
                raise ValueError("Percentage ontbreekt")
            points += pct
            cumulative = _round(Decimal(amount * points) / 10000)
            shares.append({"name": str(part["name"])[:100], "pct": pct / 100, "cents": cumulative - allocated})
            allocated = cumulative
        if shares and points != 10000:
            raise ValueError("Kostenverdeling moet 100% zijn")
        out.append({"label": label, "cents": amount, "period": line["period"], "shares": shares})
    return out


def _roi(value, costs):
    if value is None or not costs:
        return None
    return _round(Decimal((value - costs) * 10000) / costs) / 100


def _forecast(doc, options):
    process = doc.get("process") or {}
    baseline = process.get("baseline") or {}
    freq = process.get("frequency") or {}
    amount = freq.get("count")
    count = None
    if amount:
        count = _round(amount * {"day": 5 * 52 / 12, "week": 52 / 12, "month": 1}.get(freq.get("per"), 1))
    before, after = baseline.get("minutes_before"), baseline.get("minutes_after")
    saved = None if before is None or after is None else _round((before - after) * 100)
    cases = _number(options, "monthly_cases", count, high=1000000)
    saved = _number(options, "minutes_saved", saved, low=-1440, high=1440, scale=100)
    repair = _number(options, "repair_minutes", 0, scale=100)
    rate = _number(options, "hourly_rate", scale=100, high=100000)
    monthly = _number(options, "monthly_cost", scale=100)
    once = _number(options, "implementation_cost", scale=100)
    cash = _number(options, "cash_monthly", scale=100)
    months = _number(options, "months", 12, low=1, high=120)
    minimum = _number(options, "min_cases", 10, low=1, high=1000000)
    threshold = _number(options, "threshold_pct", 20, low=1, high=100)
    lines = _cost_lines(options)
    if once is not None:
        once += sum(row["cents"] for row in lines if row["period"] == "once")
    if monthly is not None:
        monthly += sum(row["cents"] for row in lines if row["period"] == "month")
    minutes = cases * saved - repair if cases is not None and saved is not None else None
    value = _round(Decimal(minutes * rate) / 6000) if minutes is not None and rate is not None else None
    costs = once + months * monthly if once is not None and monthly is not None else None
    total = value * months if value is not None else None
    net = total - costs if costs is not None and total is not None else None
    payback = None
    if net is not None:
        payback = next((i for i in range(1, months + 1) if i * (value - monthly) >= once), None)
    return {
        "months": months, "hours_monthly": round(minutes / 6000, 4) if minutes is not None else None,
        "costs_cents": costs, "value_cents": total, "net_cents": net, "roi_pct": _roi(total, costs),
        "cash_roi_pct": _roi(cash * months if cash is not None else None, costs), "payback_months": payback,
        "cost_lines": lines, "monthly_value_cents": value,
        "assumptions": {"hourly_rate_cents": rate, "monthly_cases": cases, "cash_monthly_cents": cash,
                        "minutes_saved": saved / 100 if saved is not None else None, "repair_minutes": repair / 100,
                        "implementation_cents": once, "monthly_cents": monthly, "threshold_pct": threshold,
                        "min_cases": minimum, "primary_job": str(options.get("primary_job") or "").strip()[:160]},
    }


def outcomes(docs, forecast, *, now=None, since=None, allowed_jobs=None):
    """Last 30 days or shorter since publication. No inferred matches by name.

    Count a terminal job once per economic event, retaining all model spend.
    Where multiple jobs could report the same outcome, require disambiguation.
    """
    now = time.time() if now is None else float(now)
    period = 30 * 86400
    start = max(now - period, float(since or 0))
    doc = docs[0]
    owner = str(doc.get("owner") or "").strip().lower()
    a = forecast["assumptions"]
    pricing = value_tracking.load_pricing()
    seen, jobs, buckets = set(), set(), {}
    failed = unknown = quiet = work = 0
    ai_cost = Decimal(0)
    unpriced = 0
    first = value_tracking.ledger_since()
    coverage = max(0, now - max(start, first if first is not None else now)) / period
    last = value_tracking.last_collect_at()
    if last is not None and last < now - 3600:
        coverage = max(0, coverage - (now - last) / period)
    for run in value_tracking.runs_between(start, now):
        key = f"{run['store']}:{run['job_id']}"
        if not doc.get("id") or run.get("use_case") != doc["id"]:
            continue
        if allowed_jobs is not None:
            if key not in allowed_jobs:
                continue
        elif not owner or str(run.get("owner_email") or "").lower() != owner:
            continue
        if not run.get("exec_id") or run["exec_id"] in seen:
            continue
        seen.add(run["exec_id"])
        money = value_tracking.run_money(run, None, pricing)
        if money["ai_cost_eur"] is None:
            unpriced += 1
        else:
            ai_cost += Decimal(str(money["ai_cost_eur"]))
        if run["status"] != "ok":
            failed += 1
            continue
        if run.get("outcome") == "quiet":
            quiet += 1
            continue
        if run.get("outcome") != "work":
            unknown += 1
            continue
        jobs.add(key)
        work += 1
        if a["primary_job"] and key != a["primary_job"]:
            continue
        if run.get("before_minutes") is None or run.get("review_minutes") is None:
            unknown += 1
            continue
        per = run.get("value_per")
        bucket = (per, time.strftime("%Y-%j" if per == "day" else "%G-%V", time.gmtime(run["finished_at"]))) \
            if per in ("day", "week") else ("run", run["exec_id"])
        saved = run["before_minutes"] - run["review_minutes"]
        if bucket not in buckets or saved > buckets[bucket][0]:
            buckets[bucket] = (saved, run.get("value_confidence") == "confirmed")
    ambiguous = (len(jobs) > 1 and not a["primary_job"]) or bool(jobs and a["primary_job"] and a["primary_job"] not in jobs)
    if ambiguous:
        buckets.clear()
    cases = len(buckets)
    minutes = sum(m for m, _ in buckets.values()) - a["repair_minutes"] * coverage if cases else None
    if not cases and seen and not ambiguous and not unknown:
        minutes = 0
    rate = a["hourly_rate_cents"]
    value = _round(minutes * rate / 60) if rate is not None and minutes is not None else None
    cost = _round(ai_cost * 100)
    total = net = None
    if a["monthly_cents"] is not None and not unpriced:
        total = cost + _round(a["monthly_cents"] * coverage)
        if value is not None:
            net = value - total
    expected = forecast["hours_monthly"]
    hours = round(minutes / 60, 4) if minutes is not None else None
    deviation = round((hours - expected) * 100 / abs(expected), 2) if hours is not None and expected and coverage >= 1 else None
    return {
        "start": start, "end": now, "cases": cases, "failed": failed, "quiet": quiet,
        "unknown": unknown, "work_runs": work, "unpriced": unpriced, "runs": len(seen),
        "coverage_pct": int(coverage * 10000) / 100, "ambiguous": ambiguous, "hours": hours,
        "evidence_grade": ("unknown" if not cases else
                           "confirmed" if all(c for _, c in buckets.values()) and not unknown else "mixed"),
        "value_cents": value, "model_cost_cents": cost, "costs_cents": total, "net_cents": net,
        "expected_costs_cents": a["monthly_cents"],
        "roi_pct": _roi(value, total), "deviation_pct": deviation, "expected_hours": expected,
    }


def review(outcome, options):
    """Propose a review only on a complete window with enough observations."""
    threshold = _number(options, "threshold_pct", 20, low=1, high=100)
    minimum = _number(options, "min_cases", 10, low=1, high=1000000)
    if outcome["coverage_pct"] < 100 or outcome["ambiguous"] or outcome["unknown"]:
        return None
    count, failed = outcome["cases"], outcome["failed"]
    if count + failed < minimum:
        return None
    if failed * 100 >= threshold * (failed + outcome["work_runs"]):
        cause = "failures"
        evidence = f"{failed} mislukte uitvoeringen bij {outcome['work_runs']} uitvoeringen met werk in 30 dagen."
        suggestion = "Controleer de uitval, wijs een eigenaar aan en test de herstelroute opnieuw."
        lesson = "Toets het uitvalpercentage in een pilot voordat je de capaciteit vastlegt."
    elif count >= minimum and outcome.get("deviation_pct") is not None and outcome["deviation_pct"] <= -threshold:
        cause = "capacity"
        evidence = f"{count} gevallen leveren {outcome['hours']} uur op tegenover {outcome['expected_hours']} uur verwacht."
        suggestion = "Controleer volume, resterende handelingen en herstelduur. Herzie de prognose."
        lesson = f"Houd rekening met {abs(outcome['deviation_pct'])}% minder tijdwinst bij vergelijkbare processen."
    elif (count >= minimum and outcome.get("costs_cents") is not None
          and outcome.get("expected_costs_cents") is not None
          and outcome["costs_cents"] > outcome["expected_costs_cents"] * (1 + threshold / 100)):
        cause = "costs"
        evidence = f"De lasten inclusief modelgebruik bedragen {_eur(outcome['costs_cents'])} voor 30 dagen."
        suggestion = "Controleer de modelkeuze, het aantal stappen en de terugkerende kosten."
        lesson = "Reserveer apart budget voor de gemeten modelkosten van het proces."
    else:
        return None
    return {"cause": cause, "evidence": evidence, "suggestion": suggestion, "lesson": lesson,
            "expires_at": outcome["end"] + 180 * 86400}


def _plain(raw):
    # Prevent headings, raw HTML, Markdown images, links or table delimiters in imported fields.
    value = " ".join(str(raw or "").split())
    value = re.sub(r"[\x00-\x1f\ud800-\udfff\ufffe\uffff]", "", value)
    return value.translate(str.maketrans({"<": "‹", ">": "›", "[": "［", "]": "］", "|": "¦",
                                         "*": "∗", "`": "’", "\\": "∖", "#": "＃"}))


def _num(value, suffix=""):
    return "nog te bepalen" if value is None else format(value, ".10g").replace(".", ",") + suffix


def _eur(cents):
    return "nog te bepalen" if cents is None else "€ " + f"{cents / 100:,.2f}".translate(str.maketrans(".,", ",."))


_SKILL = Path(__file__).resolve().parents[1] / "skills" / "ai-quickscan-rapport" / "assets"


def _report_text(value):
    text = _plain(value).replace("!", ".").replace("—", ",").replace("–", "tot")
    text = re.sub(r"(?i)\b\S+@\S+|https?://\S+", "bron in dossier", text)
    return re.sub(r"(?i)(?:€|\bEUR)\s*[0-9.,]+|[0-9.,]+\s*(?:€|EUR\b)", "zie businesscase", text)


def generate(docs, options, design):
    """Run the packaged quickscan skill on structured, authorised Studio fields.

    One immutable sequence drives Markdown, HTML and PDF. Never copy transcripts,
    raw quotes, model instructions, resource identifiers or user email addresses.
    """
    from api import studio, studio_routing
    primary = docs[0]
    selected_point, selected = studio.selection(primary)
    if primary.get("process_solution") and primary["process_solution"] != (selected or {}).get("id"):
        primary = dict(primary, process={})
    forecast = _forecast(primary, options)
    template = json.loads((_SKILL / "quickscan.json").read_text(encoding="utf-8"))
    h = template["headings"]
    text = _report_text
    title = text(primary.get("title")) or "Procesverbetering"
    gaps = list(template["review"])
    graph = design.get("graph") or {}
    points = [(doc, o) for doc in docs for o in studio.clean_opportunities(doc.get("opportunities"))]
    goals = [text(g["name"]) for doc in docs for g in studio.clean_goals(doc.get("goals")) if g["chosen"]]
    if not goals:
        gaps.append("Leg het bedrijfsdoel en de nulmeting vast.")
    if not points:
        gaps.append("Koppel de knelpunten aan de gewenste bedrijfsuitkomst.")
    if any(not point["evidence"] for _, point in points):
        gaps.append("Onderbouw elk knelpunt met een controleerbare bron.")
    if not graph.get("to_be"):
        gaps.append("Vul het gewenste proces en de uitzonderingsroutes aan in de deepdive.")
    meta = dict(name=template["name"], version=template["version"], gaps=gaps,
                sources=[d["id"] for d in docs])
    blocks = []
    diagrams = []
    plan = []
    markdown = ["# AI Quickscan · " + title, "", "Reviewconcept"]

    def add(kind, *values):
        blocks.append([kind, *values])
        if kind == "chapter":
            markdown.append(f"## {values[0]} {values[1]}")
        elif kind == "heading":
            markdown.append("### " + values[0])
        elif kind in ("priority", "flow", "summary", "link"):
            markdown.append("- " + " · ".join(map(str, values)))
        else:
            markdown.append(str(values[0]))

    def chapter(i, label):
        add("chapter", f"{i:02}", label)

    chapter(1, h[0])
    add("p", template["intro"])
    add("heading", "Leeswijzer")
    add("p", "Eerst volgen de doelen en knelpunten. Daarna komen de prioriteiten, de invoering en de rol van de Super Agent aan bod.")
    add("heading", "Nog te controleren")
    for gap in gaps:
        add("p", gap)
    chapter(2, h[1])
    add("goal", " · ".join(goals) or "Doel nog te bevestigen")
    for i, (_, point) in enumerate(points, 1):
        add("summary", i, text(point["title"]), "Vandaag · " + text(point["pain"]),
            "Met AI · " + " / ".join(text(s["title"]) for s in point["solutions"]))
    rows = (design.get("roadmap") or {}).get("rows") or []
    rank = {(r.get("source_id"), r.get("solution_id")): i for i, r in enumerate(rows)}
    priorities = []
    for i, (doc, point) in enumerate(points, 1):
        chapter(i + 2, f"{h[2]} {i} · {text(point['title'])}")
        add("pain", text(point["pain"]))
        if point["cause"]:
            add("p", text(point["cause"]))
        add("heading", "Wat AI kan doen")
        for sol in point["solutions"]:
            add("p", ". ".join(text(sol[key]).rstrip(".") for key in ("title", "how", "test") if sol[key]) + ".")
            priorities.append((rank.get((doc["id"], sol["id"]), len(rows)), i, sol))
        active = doc is docs[0] and point["id"] == (selected_point or {}).get("id")
        tools = [text(tool) for step in (primary.get("process") or {}).get("as_is", []) for tool in step.get("tools", [])] if active else []
        add("tool", ", ".join(dict.fromkeys(tools)) or "Goedgekeurde toepassingen nog te bevestigen.")
        diagram = dict(actions=[[text(sol["title"]), " ".join(text(sol[k]) for k in ("how", "test") if sol[k])]
                                for sol in point["solutions"]], steps=[], exceptions=[])
        diagram["plans"] = []
        for number, sol in enumerate(point["solutions"], 1):
            prefix = f"solution_{i}_{number}_"
            chosen = active and sol["id"] == (selected or {}).get("id")
            candidates = [r for r in design.get("resources", [])
                          if r.get("step_id", "").startswith(prefix) or
                          (chosen and r.get("step_id") and not r["step_id"].startswith("solution_")
                           and (not sol["execution"] or r.get("action") == "reuse"))]
            proposal = studio_routing.plan(sol, candidates, text)
            diagram["plans"].append(proposal)
            add("heading", "Uitvoeringsplan · " + proposal["title"])
            for field in ("trigger", "role", "why", "owner", "action", "review", "fallback", "test"):
                add("p", proposal[field])
            for item in proposal["tools"] + proposal["resources"]:
                add("p", item)
        diagrams.append(diagram)
        if active and graph.get("to_be"):
            add("heading", "Voorgestelde workflow")
            nodes = graph["to_be"]
            index = {n["id"]: j for j, n in enumerate(nodes, 1)}
            for j, node in enumerate(nodes, 1):
                links = []
                for edge in graph.get("edges", []):
                    if edge["from"] == node["id"]:
                        to = edge["to"]
                        dest = f"stap {index[to]}" if to in index else ("einde" if to.startswith("end_") else "escalatie")
                        links.append(" ".join([text(edge.get("label")), "→", dest]).strip())
                role = "Team" if node.get("building_block", "human") == "human" else "Automatisering"
                diagram["steps"].append(dict(label=text(node["label"]), actor=text(node.get("actor")),
                                             building_block=text(node.get("building_block") or "human"), routes=links))
                add("flow", j, role, text(node.get("actor")), text(node["label"]), " / ".join(links))
            for exc in graph.get("exceptions", []):
                rule = " ".join(text(exc.get(k)).strip().rstrip(".") + "." for k in ("when", "action") if exc.get(k))
                diagram["exceptions"].append(rule)
                add("p", rule)
            add("p", "Bevestig welke gegevens mogen worden verwerkt en wie uitzonderingen beoordeelt.")
        else:
            add("p", "Werk de processtappen en de menselijke controle uit vóór de pilot.")
    n = len(points)
    chapter(n + 3, h[3])
    add("p", "De Studio-scores lopen van 1 tot 5. Toets de verwachte impact bij het team en de geschatte inspanning bij de uitvoerder. De geplande oplossingen staan vooraan.")
    add("priority", *template["priority"])
    for j, (_, i, sol) in enumerate(sorted(priorities, key=lambda x: x[0]), 1):
        impact, effort = sol["impact"], sol["effort"]
        quadrant = (0 if impact >= 4 else 2) + int(effort >= 3)
        add("priority", j, text(sol["title"]), i, impact, effort, template["quadrants"][quadrant])
    chapter(n + 4, h[4])
    positions = {r.get("id"): i for i, r in enumerate(rows, 1)}
    for i, r in enumerate(rows, 1):
        deps = ", ".join(str(positions[d]) for d in r.get("depends_on", []) if d in positions)
        when = f"week {r.get('start_week') or '?'}" + (" (voorlopig)" if r.get("provisional") else "")
        name = text(r.get("name")).replace(str(r.get("source_id") or "NO_SOURCE"), "Quickscan")
        plan.append([f"{name} · {when}" + (f" na stap {deps}" if deps else ""), text(r.get("criteria"))])
        add("p", f"{i}. {name} · {when}" + (f" na stap {deps}" if deps else "") + ". " + text(r.get("criteria")))
    add("heading", "Adoptie en AI-geletterdheid")
    add("p", template["adoption"])
    add("heading", "Keuzes bij de start")
    add("p", "Kies de eerste werkstroom, wijs de proceseigenaar aan en leg de stopcriteria vast.")
    chapter(n + 5, h[5])
    add("p", template["foundation"])
    for item in design.get("resources", []):
        if item.get("step_id", "").startswith("solution_"):
            continue  # These are already shown in their own implementation plans.
        add("link", text(item.get("step")), text(item.get("name") or item.get("type")), text(item.get("reason")))
    chapter(n + 6, h[6])
    add("p", f"Toets de pilot aan {goals[0] if goals else 'het gekozen doel'}. Laat de proceseigenaar de aanpak overdragen en pas na beoordeling over uitbreiding beslissen.")
    chapter(n + 7, h[7])
    for term, definition in template["glossary"]:
        add("p", term + " · " + definition)
    add("p", f"Synthwave Solutions · {meta['name']} · {meta['version']} · Reviewconcept")
    return {"forecast": forecast, "report": "\n\n".join(markdown) + "\n",
            "quickscan": dict(diagrams=diagrams, plan=plan, date=time.strftime("%d-%m-%Y")),
            "blocks": blocks, "skill": meta, "title": title}


def _matrix(blocks):
    """Use the same numbers, scores and order as the priority table."""
    entries = [b[1:] for b in blocks if b[0] == "priority"][1:]
    if not entries:
        return "<p>Deel eerst een onderbouwde oplossing in.</p>"
    out = []
    # Keep every number legible even when all scores occupy one cell.
    for offset in range(0, len(entries), 25):
        batch = entries[offset:offset + 25]
        out.append('<figure><table class="doc-table impact"><thead><tr><th>Impact ↑</th>')
        out.extend(f'<th>{i}</th>' for i in range(1, 6))
        out.append('</tr></thead><tbody>')
        for y in range(5, 0, -1):
            out.append(f'<tr><th>{y}</th>')
            for x in range(1, 6):
                color = ("#dcfce7" if x < 3 else "#e6f5ff") if y >= 4 else ("#f1f5f9" if x < 3 else "#fff7ed")
                numbers = ", ".join(str(int(row[0])) for row in batch if row[3:5] == [y, x])
                out.append(f'<td style="background:{color}">{numbers}</td>')
            out.append('</tr>')
        out.append('</tbody></table><figcaption>Inspanning → · Nummers verwijzen naar de tabel.</figcaption></figure>')
    return "".join(out)


def _skill_html(results):
    template = json.loads((_SKILL / "quickscan.json").read_text(encoding="utf-8"))
    out, table, chapter = [], False, False
    for kind, *data in results["blocks"]:
        fields = [html.escape(str(v)) for v in data]
        if table and kind != "priority":
            out.append("</tbody></table>")
            table = False
        if kind == "chapter":
            if chapter:
                out.append("</section>")
            layout = "doc-section" if fields[1] == "Conclusie" else "doc-section pb"
            out.append(f'<section class="{layout}">' + template["header"].format(number=fields[0], title=fields[1]))
            chapter = True
        elif kind == "priority":
            if not table:
                out.append(_matrix(results["blocks"]))
                out.append('<table class="doc-table prio"><thead><tr>' + ''.join(f'<th>{v}</th>' for v in fields) + '</tr></thead><tbody>')
                table = True
            else:
                out.append('<tr>' + ''.join(f'<td>{v}</td>' for v in fields) + '</tr>')
        elif kind in ("goal", "pain", "tool"):
            out.append(template[kind].format(text=fields[0]))
        elif kind == "summary":
            out.append(f'<div class="ovt" style="--pp:#1c3060"><div class="ovt__num">{fields[0]}</div>'
                       f'<div class="ovt__body"><h4>{fields[1]}</h4><p class="ovt__now">{fields[2]}</p>'
                       f'<p class="ovt__ai">{fields[3]}</p></div></div>')
        elif kind == "flow":
            color = "#fff7ed" if fields[1] == "Team" else "#e7f5ff"
            out.append(f'<div class="flow" style="background:{color}"><strong>{fields[0]} · {fields[1]} · {fields[2]}</strong>'
                       f'<p>{fields[3]}</p>{fields[4]}</div>')
        elif kind == "heading":
            out.append(f"<h3>{fields[0]}</h3>")
        else:
            out.append("<p>" + " · ".join(fields) + "</p>")
    out.append("</section>")
    return "".join(out)


_ASSETS = Path(__file__).with_name("studio_report_assets")
_RENDER = threading.BoundedSemaphore(1)


def _uri(path, mime):
    return "data:" + mime + ";base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def _html(results):
    """Embed the approved reference kit. Never interpret stored text as markup."""
    if results.get("quickscan"):
        from api.studio_quickscan import render
        return render(results, _SKILL, _ASSETS, _matrix, _uri)
    report = results["report"].splitlines()
    title = html.escape(report[0].removeprefix("# ")[:140])
    tags = []
    for line in report[1:]:
        if not line:
            continue
        tag = "p"
        if line.startswith("## "):
            tag, line = "h2", line[3:]
        elif line.startswith("### "):
            tag, line = "h3", line[4:]
        elif line.startswith("- "):
            line = "• " + line[2:]
        tags.append(f"<{tag}>{html.escape(line)}</{tag}>")
    fonts = []
    for font in sorted(_ASSETS.glob("*.woff2")):
        family, weight = font.stem.split("-")
        fonts.append(f"@font-face{{font-family:{family};font-weight:{weight};src:url({_uri(font, 'font/woff2')})}}")
    css = "".join(fonts) + "".join((_ASSETS / file).read_text(encoding="utf-8")
                                    for file in ("document-kit.css", "reference.css"))
    css += """
    :root{--font-body:Roboto,sans-serif;--font-display:Montserrat,sans-serif}
    .doc-body{overflow-wrap:anywhere}
    .doc h2,.doc h3{font-family:Montserrat;color:#0f172a}
    .doc h2{border-bottom:1px solid #d7dce2;padding-bottom:10px;font-size:25px}
    .doc h2:first-child{margin-top:0}
    .doc p{margin:8px 0}
    .doc-frame{table-layout:fixed}
    .doc-cover__meta dd{margin:0}
    """
    label = "Advies en businesscase"
    meta = f"{int(results['forecast']['months'])} maanden"
    if results.get("blocks"):
        tags = [_skill_html(results)]
        css += (_SKILL / "quickscan.css").read_text(encoding="utf-8")
        css += """
        .doc .impact{table-layout:fixed;text-align:center}
        .doc .impact td,.doc .impact th{text-align:center}
        .doc .flow{padding:14px 20px;margin-top:12px;border-radius:12px;break-inside:avoid}
        .doc .ov-goal{background:#0b1222;color:white}
        .doc .ov-goal p{color:white}
        .doc .ovt{margin:16px 0}
        .doc h2{border:0;padding:0;margin:0}
        .doc .doc-section__num{color:#0074ca;font:bold 20px Montserrat}
        """
        title = html.escape(results["title"])
        label = "AI Quickscan"
        meta = "Reviewconcept"
    cover = _uri(_ASSETS / "cover.png", "image/png")
    logo = _uri(_ASSETS.parent.parent / "static" / "synthwave-logo.png", "image/png")
    return f"""<!doctype html><html lang="nl"><head><meta charset="utf-8">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; font-src data:; style-src 'unsafe-inline'; base-uri 'none'">
    <meta name="synthwave-document-profile" content="2026-11-26-jci-reference">
    <title>{title}</title><style>{css}</style></head>
    <body class="doc-body"><div class="doc-stack">
    <section class="doc-cover"><img class="doc-cover__photo" src="{cover}" alt="">
    <div class="doc-cover__shade"></div><div class="doc-cover__top"><div class="doc-cover__logo">
    <img src="{logo}" alt="Synthwave Solutions"></div></div>
    <div class="doc-cover__center"><div class="ds-eyebrow">SynthPulse Studio</div>
    <h1 class="doc-cover__title">{label}</h1>
    <p class="doc-cover__sub">{title}</p><div class="doc-cover__rule"></div>
    <dl class="doc-cover__meta"><div class="doc-cover__meta-row"><dt>Rapport</dt>
    <dd>{meta}</dd></div></dl></div></section>
    <main class="doc"><table class="doc-frame"><thead><tr><td><div class="hdr-space"></div></td></tr></thead>
    <tbody><tr><td>{''.join(tags)}</td></tr></tbody>
    <tfoot><tr><td><div class="ftr-space"></div></td></tr></tfoot></table></main></div></body></html>"""


@lru_cache(maxsize=2)
def _sandbox_available(executable):
    """Check container sandbox support once, before offering server PDF."""
    try:
        with tempfile.TemporaryDirectory(prefix="studio-sandbox-") as tmp:
            check = subprocess.run([executable, "--headless", "--no-first-run",
                                    "--disable-background-networking", "--disable-extensions",
                                    "--user-data-dir=" + tmp + "/profile", "--dump-dom", "about:blank"],
                                   env={"HOME": tmp, "PATH": os.defpath, "LANG": "C.UTF-8"},
                                   timeout=8, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return check.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def pdf_available():
    executable = shutil.which("chromium") or shutil.which("google-chrome")
    return bool(getattr(os, "geteuid", lambda: 1)() != 0 and executable and
                (not Path("/.dockerenv").exists() or _sandbox_available(executable)))


def _pdf(results):
    executable = shutil.which("chromium") or shutil.which("google-chrome")
    unavailable = "PDF-renderer niet beschikbaar. Download het HTML-rapport en druk het af als PDF."
    if not executable or not pdf_available():
        raise ValueError(unavailable)
    if not _RENDER.acquire(blocking=False):
        raise ValueError("Er wordt al een rapport gemaakt. Probeer het zo opnieuw.")
    try:
        with tempfile.TemporaryDirectory(prefix="studio-pdf-") as tmp:
            src = Path(tmp) / "report.html"
            dest = src.with_suffix(".pdf")
            src.write_text(_html(results), encoding="utf-8")
            subprocess.run([executable, "--headless", "--no-first-run", "--disable-background-networking",
                            "--disable-extensions", "--disable-sync", "--disable-javascript",
                            "--no-pdf-header-footer", "--user-data-dir=" + tmp + "/profile",
                            "--print-to-pdf=" + str(dest), src.as_uri()],
                           check=True, timeout=30, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           env={"HOME": tmp, "PATH": os.defpath, "LANG": "C.UTF-8"})
            data = dest.read_bytes()
            if not data.startswith(b"%PDF-"):
                raise ValueError(unavailable)
            return data
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(unavailable) from exc
    finally:
        _RENDER.release()


def _xlsx(f):
    """One Office Open XML sheet. Use fixed formulas and typed numeric inputs.

    Cached values keep lightweight mobile viewers in agreement with the report.
    No imported string is interpreted as a spreadsheet expression.
    """
    a = f["assumptions"]
    cells = []

    def row(label, value, formula=None):
        n = len(cells) + 1
        text = f'<c r="A{n}" t="inlineStr"><is><t>{html.escape(label)}</t></is></c>'
        calc = f"<f>{html.escape(formula)}</f>" if formula else ""
        data = f"<v>{value}</v>" if value is not None else ""
        cells.append(f'<row r="{n}">{text}<c r="B{n}">{calc}{data}</c></row>')

    def eur(value):
        return value / 100 if value is not None else None

    row("Horizon in maanden", f["months"])
    row("Gevallen per maand", a["monthly_cases"])
    row("Minuten winst per geval", a["minutes_saved"])
    row("Herstelminuten per maand", a["repair_minutes"])
    row("Uurtarief in EUR", eur(a["hourly_rate_cents"]))
    row("Implementatie incl. kostenregels in EUR", eur(a["implementation_cents"]))
    row("Maandlasten incl. kostenregels in EUR", eur(a["monthly_cents"]))
    row("Kasbesparing per maand in EUR", eur(a["cash_monthly_cents"]))
    row("Uren per maand", f["hours_monthly"], 'IF(COUNT(B2:B4)=3,ROUND((B2*B3-B4)/60,4),"")')
    row("Capaciteitswaarde per maand in EUR", eur(f["monthly_value_cents"]),
        'IF(COUNT(B2:B5)=4,ROUND((B2*B3-B4)*B5/60,2),"")')
    row("Totale kosten in EUR", eur(f["costs_cents"]), 'IF(COUNT(B1,B6:B7)=3,ROUND(B6+B7*B1,2),"")')
    row("Totale capaciteitswaarde in EUR", eur(f["value_cents"]), 'IF(COUNT(B1,B10)=2,ROUND(B10*B1,2),"")')
    row("Nettoresultaat in EUR", eur(f["net_cents"]), 'IF(COUNT(B11:B12)=2,ROUND(B12-B11,2),"")')
    row("Economische ROI in procenten", f["roi_pct"], 'IF(AND(ISNUMBER(B13),B11>0),ROUND(B13/B11*100,2),"")')
    row("Kas-ROI in procenten", f["cash_roi_pct"],
        'IF(AND(COUNT(B8,B11)=2,B11>0),ROUND((B8*B1-B11)/B11*100,2),"")')
    row("Terugverdientijd in maanden", f["payback_months"],
        'IF(AND(ISNUMBER(B13),B13>=0),IF(B6=0,1,ROUNDUP(ROUND(B6*100,0)/ROUND((B10-B7)*100,0),0)),"")')
    for item in f["cost_lines"]:
        period = "maand" if item["period"] == "month" else "eenmalig"
        row(f"Inbegrepen ({period}) · {_plain(item['label'])}", eur(item["cents"]))
        for share in item["shares"]:
            row(f"   {_plain(share['name'])} · {share['pct']}%", eur(share["cents"]))

    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    namespace = "http://schemas.openxmlformats.org/package/2006"
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml"
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as out:
        out.writestr("[Content_Types].xml", f"""<Types xmlns="{namespace}/content-types">
        <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
        <Default Extension="xml" ContentType="application/xml"/>
        <Override PartName="/xl/workbook.xml" ContentType="{mime}.sheet.main+xml"/>
        <Override PartName="/xl/worksheets/sheet1.xml" ContentType="{mime}.worksheet+xml"/></Types>""")
        out.writestr("_rels/.rels", f"""<Relationships xmlns="{namespace}/relationships">
        <Relationship Id="rId1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>""")
        out.writestr("xl/_rels/workbook.xml.rels", f"""<Relationships xmlns="{namespace}/relationships">
        <Relationship Id="rId1" Type="{rel}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>""")
        out.writestr("xl/workbook.xml", f"""<workbook xmlns="{main}" xmlns:r="{rel}"><sheets>
        <sheet name="Businesscase" sheetId="1" r:id="rId1"/></sheets><calcPr fullCalcOnLoad="1"/></workbook>""")
        out.writestr("xl/worksheets/sheet1.xml", f"""<worksheet xmlns="{main}"><cols>
        <col min="1" max="1" width="56" customWidth="1"/><col min="2" max="2" width="24" customWidth="1"/>
        </cols><sheetData>{''.join(cells)}</sheetData></worksheet>""")
    return stream.getvalue()


def export(results, fmt):
    if fmt == "md":
        return "text/markdown; charset=utf-8", "advies.md", results["report"].encode("utf-8")
    if fmt == "html":
        return "text/html; charset=utf-8", "advies.html", _html(results).encode("utf-8")
    if fmt == "pdf":
        return "application/pdf", "advies.pdf", _pdf(results)
    if fmt == "xlsx":
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        return mime, "businesscase.xlsx", _xlsx(results["forecast"])
    raise ValueError("Onbekend exportformaat")
