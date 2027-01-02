"""Generate project deliverables from already-authorized Studio sources.

Generation is a dry run. The server supplies a scoped catalog. No command, tool
arguments, prompt, token or unavailable resource is copied into recommendations.
Week numbers are one-based relative to the Monday stored on each roadmap.
"""
from __future__ import annotations

import hashlib
import json
import logging
import platform
import re
from collections import Counter
from datetime import date

from api import org_structure, studio, studio_library, studio_portfolio, studio_roadmap, studio_routing

log = logging.getLogger(__name__)
MAX_WEEK = studio_roadmap.MAX_WEEKS


def _text(value, size=120):
    # The import validator takes plain text only, including for goals like "<5 min".
    text = " ".join(str(value or "").split()).replace("<", "‹").replace(">", "›")
    return re.sub(r"[—–]", "-", re.sub(r"[\x00-\x1f\x7f]", "", text))[:size].strip()


def _key(*parts):
    return "r" + hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:20]


def _mapping(data):
    if not isinstance(data, dict):
        raise ValueError("Expected an object")
    return data


def _number(value, maximum=168, minimum=1):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"Expected a whole number between {minimum} and {maximum}")
    return value


def _packages(doc, warnings):
    """Use the selected matrix solution, then highest impact minus effort."""
    source = doc["id"]
    settings = doc.get("roadmap_settings") or {}
    owner = settings.get("assignee") or doc.get("owner") or ""
    opportunities = studio.clean_opportunities(doc.get("opportunities"))
    selected, solution = studio.selection(dict(doc, opportunities=opportunities))
    selected_id = (solution or {}).get("id")
    valid_plan = not doc.get("plan_solution") or doc["plan_solution"] == selected_id
    plan = studio._automation_plan(doc.get("automation_plan") if valid_plan else {})
    goals = [g for g in studio.clean_goals(doc.get("goals")) if g["chosen"]]
    title = _text(doc.get("title")) or source
    rows = []

    def add(key, name, kind, requires, criteria="", **data):
        item = dict(id=_key(source, key), source_id=source, opportunity_id="", name=_text(name),
                    kind=kind, owner=_text(owner), criteria=_text(studio._plan_text(criteria), 1200),
                    evidence="", goal="", reason="", depends_on=requires, weeks=1,
                    impact=0, effort=0, selected=False)
        item.update(data)
        rows.append(item)
        return item["id"]

    start = add("setup", f"{title} · Voorbereiding, data en toegang", "fundament", [],
                "Doel, eigenaar, gegevens en toegang bevestigd",
                reason=_text(", ".join(plan["dependencies"]), 300), pinned=settings.get("start"))
    pilots = []
    for opp in opportunities:
        chosen = selected == opp
        sol = solution if chosen else max(opp["solutions"], key=studio_portfolio._priority)
        goal = next((g for g in goals if g["name"] == opp["goal"]), goals[0] if goals else {})
        criterion = sol["test"] or " ".join([goal.get("kpi", ""), goal.get("target", "")]).strip()
        reason = "Gekozen voor pilot" if chosen else "Voorgesteld op basis van impact en inspanning"
        if not opp["evidence"]:
            reason = "Eerst onderzoeken, onderbouwing ontbreekt"
            warnings.append(f'{opp["title"]} · onderbouwing ontbreekt')
        origin = {"case": source, "solution": sol["id"], "title": sol["title"]}
        pinned = (doc.get("option_starts") or {}).get(studio_portfolio.fork_id(origin))
        pilots.append(add(("pilot", opp["id"], sol["id"]), f'Pilot · {sol["title"]}', "agent",
                          [start], criterion, opportunity_id=opp["id"], solution_id=sol["id"],
                          evidence=_text(opp["evidence"], 240), goal=_text(opp["goal"] or goal.get("name")),
                          impact=sol["impact"], effort=sol["effort"], selected=chosen, reason=reason,
                          weeks=studio_library.item_weeks({"weeks": settings.get("weeks") if chosen else None,
                                                           "effort": sol["effort"]}), pinned=pinned))
    if not pilots:
        warnings.append(f"{title} · kansen nog uit te werken")
        add("explore", "Workshop · kansen en meetpunten bepalen", "werksessie", [start],
            "Kansenboom en nulmeting bevestigd")
    else:
        handover = add("review", "Werksessie · pilot toetsen en ingebruikname", "werksessie", pilots,
                       ", ".join(plan["pilot_criteria"]) or "Proceseigenaar bevestigt pilotresultaten")
        add("measure", "Beheer, overdracht en evaluatie", "borging", [handover],
            "Beheerder, meting en evaluatiedatum vastgelegd")
    phase = dict(id=_key(source), name=title, summary=plan["outcome"] or ", ".join(g["name"] for g in goals)[:600],
                 prerequisites=plan["dependencies"], pilot_criteria=plan["pilot_criteria"],
                 human_role=_text(owner), steps=[s["action"] for s in plan["stages"]],
                 ready_when=(plan["stages"] or [{}])[-1].get("ready_when", ""))
    return rows, phase


def _schedule(rows, options, previous, monday, blockers, warnings):
    ids = {row["id"] for row in rows}
    if len(ids) != len(rows):
        raise ValueError("Duplicate opportunity identifiers")
    patches = _mapping(options.get("overrides", {}))
    if patches.keys() - ids:
        raise ValueError("Unknown work package. Refresh the planning.")
    saved = previous.get("overrides", {})
    old_start = date.fromisoformat(previous.get("start_date") or monday.isoformat())
    default = options.get("weekly_hours")
    if default is not None:
        _number(default)
    capacity = _mapping(options.get("capacity", previous.get("capacity", {})))
    if len(capacity) > len(rows) + 32:
        raise ValueError("Too many capacity settings")
    capacity = {name.casefold(): _number(hours) for name, hours in capacity.items()}
    demands, overrides = {}, {}
    for row in rows:
        key = row["id"]
        patch = dict(saved.get(key, {}))
        if set(patch.get("depends_on", [])) - ids:
            # Never keep dangling links when upstream opportunities are removed.
            patch.pop("depends_on")
            warnings.append(f'{row["name"]} · eerdere afhankelijkheden gewijzigd, controleer de volgorde')
        if patch.get("fixed_week"):
            patch["fixed_week"] += (old_start - monday).days // 7
        patch.update(_mapping(patches.get(key, {})))
        if patch.keys() - {"fixed_week", "owner", "hours", "depends_on"}:
            raise ValueError("Unknown planning override")
        patch = {k: v for k, v in patch.items() if v is not None}
        if patch:
            overrides[key] = patch
        if "owner" in patch:
            if not isinstance(patch["owner"], str):
                raise ValueError("Invalid owner")
            row["owner"] = patch["owner"] = _text(patch["owner"])
        if not row["owner"]:
            blockers.append(f'{row["name"]} · eigenaar ontbreekt')
        if "depends_on" in patch:
            deps = patch["depends_on"]
            if (not isinstance(deps, list) or len(deps) > len(rows) or
                    any(not isinstance(d, str) or d not in ids for d in deps)):
                raise ValueError("Unknown planning dependency")
            row["depends_on"] = list(dict.fromkeys(deps))
        pinned = row.pop("pinned", None)
        fixed = patch.get("fixed_week")
        if fixed is not None:
            _number(fixed, MAX_WEEK)
        elif pinned:
            fixed = 1 + (date.fromisoformat(pinned) - monday).days // 7
            if not 1 <= fixed <= MAX_WEEK:
                raise ValueError(f"Fixed start {pinned} is outside the planning horizon")
        row["start_week"], row["fixed"] = fixed, fixed is not None
        owner = row["owner"].casefold()
        limit = capacity.get(owner, default)
        hours = patch.get("hours")
        row["hours"] = hours
        row["provisional"] = not (hours and limit and row["owner"])
        if hours is not None:
            _number(hours, 168 * MAX_WEEK)
        # Without confirmed input use relative effort and reserve the slot.
        if hours and limit:
            row["weeks"] = (hours + limit - 1) // limit
            demand = [min(limit, hours - w * limit) for w in range(row["weeks"])]
        else:
            demand = [limit or 1] * row["weeks"]
        demands[key] = (owner, limit or 1, demand)
    if any(row["provisional"] for row in rows):
        warnings.append("Voorlopige planning. Bevestig capaciteit en werkuren per pakket.")

    occupied = Counter()

    def fits(row, start, reserve=False):
        owner, limit, demand = demands[row["id"]]
        ok = True
        for week, hours in enumerate(demand, start):
            if occupied[owner, week] + hours > limit:
                ok = False
            if reserve:
                occupied[owner, week] += hours
        return ok

    for row in rows:
        if row["fixed"] and not fits(row, row["start_week"], True):
            blockers.append(f'{row["name"]} · onvoldoende capaciteit op vastgezette datum')

    # Prioritise predecessors of fixed appointments over unrelated flexible work.
    deadlines = {r["id"]: r["start_week"] for r in rows if r["fixed"]}
    pending = {r["id"]: r for r in rows}
    queue = list(deadlines)
    while queue:
        key = queue.pop()
        for dep in pending[key]["depends_on"]:
            due = max(0, deadlines[key] - pending[dep]["weeks"])
            if due < deadlines.get(dep, MAX_WEEK + 1):
                deadlines[dep] = due
                queue.append(dep)
    result, ends = [], {}
    while pending:
        ready = [r for r in pending.values() if all(d in ends for d in r["depends_on"])]
        if not ready:
            raise ValueError("Cyclic planning dependencies")
        row = max(ready, key=lambda r: (-deadlines.get(r["id"], MAX_WEEK + 1), r["selected"],
                                         studio_portfolio._priority(r)))
        earliest = max((ends[d] for d in row["depends_on"]), default=1)
        if row["fixed"]:
            if row["start_week"] < earliest:
                blockers.append(f'{row["name"]} · afhankelijkheid eindigt na de vaste start')
        else:
            while earliest <= MAX_WEEK and not fits(row, earliest):
                earliest += 1
            row["start_week"] = earliest
            fits(row, earliest, True)
        end = row["start_week"] + row["weeks"]
        if end > MAX_WEEK + 1:
            raise ValueError(f"Planning beyond {MAX_WEEK} weeks. Adjust capacity or split the scope.")
        ends[row["id"]] = end
        result.append(pending.pop(row["id"]))
    return dict(rows=result, weeks=max(4, max(ends.values()) - 1), capacity=capacity,
                weekly_hours=default, overrides=overrides, start_date=monday.isoformat())


def _roadmap(docs, options, previous):
    if not 1 <= len(docs) <= studio_roadmap.MAX_GROUPS:
        raise ValueError("Choose between 1 and 16 quickscans")
    if len({doc["id"] for doc in docs}) != len(docs):
        raise ValueError("Duplicate quickscan")
    blockers, warnings, rows, phases = [], [], [], []
    for doc in docs:
        items, phase = _packages(doc, warnings)
        rows.extend(items)
        phases.append(phase)
    pinned = [r["pinned"] for r in rows if r.get("pinned")]
    start = options.get("start_date") or previous.get("start_date") or min(pinned + [date.today().isoformat()])
    if not isinstance(start, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", start):
        raise ValueError("Expected a date in YYYY-MM-DD format")
    monday = date.fromisoformat(studio_portfolio.start_week(start))
    result = _schedule(rows, options, previous, monday, blockers, warnings)
    groups, systems = [], {}
    for doc, phase in zip(docs, phases, strict=True):
        group = dict(id=phase["id"], name=phase["name"], phase=phase["id"], rows=[])
        for r in result["rows"]:
            if r["source_id"] == doc["id"]:
                item = {key: r[key] for key in ("id", "name", "kind", "start_week", "weeks")}
                item["links"] = [{"type": "use_case", "ref": doc["id"]}]
                item["note"] = _text(" · ".join(filter(None, [r["owner"], r["reason"], r["criteria"]])), 400)
                group["rows"].append(item)
        groups.append(group)
        for step in (doc.get("process") or {}).get("as_is", []):
            for name in step.get("tools") or []:
                if label := _text(name, 80):
                    systems[label] = dict(name=label, status="alleen_genoemd")
    weeks = result["weeks"]
    steering = sorted(set(range(4, weeks + 1, 4)) | {weeks})
    result["blockers"] = blockers
    result["issues"] = blockers + warnings
    result["document"] = studio_roadmap.clean_roadmap(dict(
        title=_text(options.get("title")) or phases[0]["name"], report_version="1.0",
        start_date=monday.isoformat(), weeks=weeks, groups=groups, phases=phases,
        steering_weeks=steering, systems=list(systems.values())[:studio_roadmap.MAX_SYSTEMS],
        open_points=[_text(s, 300) for s in result["issues"][:studio_roadmap.MAX_LIST]]))
    return result


def _graph(doc, process, options, previous):
    """Retain bindings by semantic identity when steps move.

    User routes replace proposed successors. A loop is valid only when there
    is at least one route out to the end or an explicit escalation.
    """
    blockers, warnings = [], []
    graph = dict(source_id=doc["id"], edges=[], exceptions=process["exceptions"], routes={},
                 frequency=process["frequency"], metrics=process["metrics"],
                 data_sensitivity=process["data_sensitivity"], blockers=blockers)
    positions = _mapping(options.get("positions", {}))
    routes = _mapping(options.get("routes", {}))
    nodes = set()
    for side in ("as_is", "to_be"):
        existing = {n["id"]: n for n in previous.get(side, [])}
        series = graph[side] = []
        seen = Counter()
        for index, step in enumerate(process[side]):
            key = (doc["id"], side, step["step"], step["actor"])
            seen[key] += 1
            uid = _key(*key, seen[key])
            nodes.add(uid)
            replaced = step.get("replaces", [])
            sources = [graph["as_is"][i - 1]["id"] for i in replaced if 1 <= i <= len(graph["as_is"])]
            if len(sources) < len(replaced):
                blockers.append(f'{step["step"]} · verwijzing naar ontbrekende stap')
            node = dict(id=uid, label=_text(step["step"], 160), actor=_text(step["actor"]),
                        source=f'{doc["id"]}/process/{side}/{index}', minutes=step["minutes"],
                        tools=[_text(t) for t in step.get("tools", [])], replaces=sources,
                        note=_text(step.get("note") or step.get("pain"), 240),
                        decision=step.get("decision", False), building_block=step.get("building_block", "human"))
            pos = positions.get(uid, existing.get(uid, {}).get("position"))
            if pos is not None:
                node["position"] = {axis: _number(_mapping(pos).get(axis), 10000, -10000) for axis in ("x", "y")}
            series.append(node)
        if not series:
            continue
        end, escalation = "end_" + side, "escalate_" + side
        ids = {n["id"] for n in series}
        edges = []
        saved_routes = previous.get("routes", {})
        if [n["id"] for n in series] != list(existing):
            if existing.keys() & saved_routes.keys():
                warnings.append("Stapvolgorde gewijzigd. Bevestig de nieuwe beslisroutes.")
            saved_routes = {}
        for i, node in enumerate(series):
            uid = node["id"]
            successor = series[i + 1]["id"] if i + 1 < len(series) else end
            branch = routes.get(uid, saved_routes.get(uid))
            if branch is None:
                branch = [{"to": successor, "label": "Verder" if node["decision"] else ""}]
                if node["decision"]:
                    branch.append({"to": escalation, "label": "Ter beoordeling"})
                    warnings.append(f'{node["label"]} · bevestig voorgestelde beslisroutes')
            else:
                if not isinstance(branch, list) or not 1 <= len(branch) <= 8:
                    raise ValueError("Provide 1 to 8 routes")
                branch = [{"to": _mapping(b).get("to"), "label": _text(b.get("label"), 80)} for b in branch]
                if len(branch) > 1:
                    node["decision"] = True
                labels = {b["label"].casefold() for b in branch}
                if node["decision"] and (len(branch) < 2 or "" in labels or len(labels) != len(branch)):
                    raise ValueError("Decisions require distinct named outcomes")
                graph["routes"][uid] = branch
            for b in branch:
                if not isinstance(b["to"], str) or b["to"] not in ids | {end, escalation}:
                    raise ValueError("Unknown process route. Reset or update the decision.")
                edges.append({"from": uid, **b})
        reachable, can_finish = {series[0]["id"]}, {end, escalation}
        for _ in series:
            reachable.update(e["to"] for e in edges if e["from"] in reachable)
            can_finish.update(e["from"] for e in edges if e["to"] in can_finish)
        if ids - reachable or ids - can_finish:
            raise ValueError("Every step needs a path from the start and an exit or escalation")
        graph["edges"].extend(edges)
    if positions.keys() - nodes or routes.keys() - nodes:
        raise ValueError("Unknown process step")
    graph["issues"] = blockers + warnings + process["questions"]
    if not graph["to_be"]:
        graph["issues"].append("Proces-deepdive nog uit te werken")
    return graph


def _diagrams(graph):
    """Mermaid labels contain only words and spaces. IDs are generated."""
    def words(value):
        return re.sub(r"(?i)\b(click|href|call|javascript)\b", "", re.sub(r"[^\w ]", " ", value))[:50].strip() or "?"

    result = []
    for side, title in (("as_is", "AS-IS"), ("to_be", "TO-BE")):
        nodes = graph[side]
        if not nodes:
            continue
        ids = {n["id"] for n in nodes}
        text = ["flowchart LR"]
        for i, actor in enumerate(dict.fromkeys(n["actor"] for n in nodes)):
            text.append(f'subgraph lane{i}["{words(actor)}"]')
            for n in nodes:
                if n["actor"] == actor:
                    left, right = ("{", "}") if n["decision"] else ("[", "]")
                    text.append(f'{n["id"]}{left}"{words(n["label"])}"{right}')
            text.append("end")
        for e in graph["edges"]:
            if e["from"] in ids:
                label = f'|{words(e["label"])}|' if e["label"] else ""
                target = e["to"]
                if target not in ids:
                    target += '["Einde"]' if target.startswith("end_") else '["Escalatie"]'
                text.append(f'{e["from"]} -->{label} {target}')
        source = "\n".join(text)
        if len(source) > studio_roadmap.MAX_DIAGRAM_CHARS:
            graph["issues"].append(f"{title} · te groot voor de compacte roadmapweergave")
        else:
            result.append(dict(id=side, title=title, source=source))
    return result


def _registered(email):
    """Optional server-curated inventory of installed, approved adapters.

    Never accept executable details or project-supplied catalog entries.
    Access is per named user. Registry availability is an operator assertion.
    """
    path = studio._dir() / "resource-catalog.json"
    if not path.is_file() or path.stat().st_size > 512000:
        return []
    entries = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(entries, list):
        return []
    fields = ("type", "id", "name", "description", "available", "arch", "data_levels", "reliability", "cost_cents")
    return [dict({k: row[k] for k in fields if k in row}, allowed=True)
            for row in entries if isinstance(row, dict) and row.get("type") in ("swarm", "cli", "connection", "tool")
            and isinstance(row.get("users"), list) and email in row["users"]]


def accessible_catalog(view):
    """Read only resources the acting person can see, under their own identity."""
    if not view.email:
        return []
    from api import bot_scout, cron_scope
    from api.governance import enforce, loader, resolver, resource_scope

    identity = {"email": view.email}
    catalog = []
    try:
        policy = loader.get_policy()
        if not policy.enabled:
            return []
        access = resolver.resolve_effective_access(policy, enforce.subject_from_identity(identity, policy))
        if not access.has_permission("chat:use"):
            return []
        world = studio_roadmap.World(view=view)
        if enforce.evaluate_request(identity, "GET", "/api/profiles").allow:
            for name in sorted(world.bots()):
                if enforce.is_profile_allowed_for(identity, name):
                    catalog.append(dict(type="bot", id=name, name=name, allowed=True, available=True))
        if (enforce.evaluate_request(identity, "GET", "/api/skills").allow
                and enforce.is_profile_allowed_for(identity, "default")):
            for name, enabled in world.skills().items():
                if enabled and resource_scope.allowed(access, "skills_view", name):
                    catalog.append(dict(type="skill", id=name, name=name, allowed=True, available=True))
        if enforce.evaluate_request(identity, "GET", "/api/crons").allow:
            for ref, (profile, job) in world.jobs().items():
                if not job.get("enabled") or not cron_scope.identity_sees_cron_row(identity, job, store_profile=profile):
                    continue
                scout = bool(bot_scout.scout_jobs([job]))
                if scout and bot_scout.job_person(job) != view.email:
                    continue
                catalog.append(dict(type="scout" if scout else "task", id=ref, name=job.get("name") or ref,
                                    allowed=True, available=True))
        catalog.extend(_registered(view.email))
        if hasattr(access, "grants"):
            catalog.extend(studio_routing.live_tools(identity, access, policy,
                           lambda route: enforce.evaluate_request(identity, "GET", route).allow))
    except Exception:
        log.warning("Studio capability lookup incomplete. Unverified resources excluded.")
    return catalog


def _kind(block, label):
    words = label.casefold()
    if block == "human" or re.search(r"\b(goedkeuren|ondertekenen|approve|sign off)\b", words):
        return "human", "Menselijke beslissing vereist"
    if block in studio_routing.ADVISORY and block != "custom":
        return block, studio_routing.WHY[block]
    if block == "connection":
        return block, "Gegevensuitwisseling met een extern systeem"
    if re.search(r"\b(bot[ -]?screen|schermovername)\b", words):
        return "screen", studio_routing.WHY["screen"]
    if re.search(r"\bmcp\b", words):
        return "mcp", studio_routing.WHY["mcp"]
    if re.search(r"\b(cli|command.line|opdrachtregel)\b", words):
        return "cli", "Controleer de geregistreerde adapter en toegestane parameters"
    if re.search(r"\b(monitor\w*|bewaak\w*|signaleer\w*|wijzigingen|afwijkingen|alerts?|changes|scout)\b", words):
        return "scout", "Bewaking van wijzigingen met opvolging"
    if (re.search(r"\b(parallel|onafhankelijke|independent)\b", words)
            and re.search(r"\b(combine\w*|bundel\w*|samenvoeg\w*|synthesi\w*|vergelijk\w*|merge)\b", words)):
        return "swarm", "Onafhankelijke deeltaken kunnen parallel met één gezamenlijke controle"
    if block == "custom":
        return block, studio_routing.WHY[block]
    return {"bot": ("bot", "Specialistische beoordeling met projectcontext"),
            "skill": ("skill", "Herbruikbare bewerking"),
            "task": ("task", "Herhaalde uitvoering met een vaste uitvoerder")}.get(
                block, ("skill", "Beoordeel of deze bewerking herbruikbaar is"))


def _eligible(entry, sensitivity):
    if entry.get("allowed") is not True or entry.get("available") is not True:
        return False
    if not all(isinstance(entry.get(k), str) and entry[k].strip() for k in ("name", "id")):
        return False
    machine = platform.machine().lower()
    aliases = {"arm64": "aarch64", "amd64": "x86_64"}
    arch = str(entry.get("arch") or machine).lower()
    if aliases.get(arch, arch) != aliases.get(machine, machine):
        return False
    levels = entry.get("data_levels", ["public", "internal"])
    return isinstance(levels, list) and sensitivity in studio.DATA_LEVELS and sensitivity in levels


def _resources(doc, process, graph, catalog, extra=()):
    """Rank approved candidates per step. Missing authority always requires review."""
    items = []
    for node, step in zip(graph["to_be"], process["to_be"], strict=True):
        items.append((node["id"], node["label"], node["building_block"], node["note"], step.get("reuse", [])))
    for c in studio.clean_components((doc.get("playbook") or {}).get("components")):
        if c["include"] and not any(c["name"] == item[1] and c["type"] == item[2] for item in items):
            items.append(("component_" + c["key"], _text(c["name"] or c["key"]),
                          c["type"], c.get("description") or c.get("why", ""), [c.get("reuse"), c.get("provider")]))
    items.extend(extra)
    result = []
    level = process.get("data_sensitivity")
    permitted = [c for c in catalog if _eligible(c, level)]

    def score(entry, key, default, limit):
        v = entry.get(key)
        return v if type(v) is int and 0 <= v <= limit else default

    for key, label, block, note, requested in items:
        kind, reason = _kind(block, f"{label} {note}")
        if key.startswith("solution_") and kind != "human":
            kind, reason = block, studio_routing.WHY[block]
        search = studio._stems(f"{label} {note}")
        exact = {name.casefold() for name in [label, *requested] if name}
        matches = []
        for candidate in permitted:
            if kind == "human" or candidate.get("type") != kind:
                continue
            name, ref = candidate["name"], candidate["id"]
            similarity = studio_routing.match_score(search, name, f"{label} {note}")
            if kind == "mcp":
                # A server match alone cannot distinguish reading from deleting.
                similarity = studio_routing.mcp_score(ref, f"{label} {note}")
            if name.casefold() in exact or ref.casefold() in exact:
                similarity += 100
            if not similarity:
                continue
            matches.append((-similarity, -score(candidate, "reliability", 0, 100),
                            score(candidate, "cost_cents", 1000000000, 1000000000), _text(name), ref))
        matches.sort()
        action = "manual" if kind == "human" else "create"
        name, ref = label, ""
        if matches:
            action, name, ref = "reuse", matches[0][3], matches[0][4]
            reason += ". Beschikbaar voor hergebruik"
        elif kind != "human" and (kind in ("cli", "connection", "swarm", "screen", "mcp", "tool", "custom") or level not in ("internal", "public")):
            action = "review"
            reason += ". Controleer beschikbaarheid, rechten en dataclassificatie"
        result.append(dict(step_id=key, step=label, type=kind, name=name, ref=ref, action=action,
                           reason=reason, alternatives=[m[3] for m in matches[1:4]],
                           alternative_refs=[m[4] for m in matches[1:4]]))
    return result


def generate(docs: list[dict], options: dict, catalog: list[dict], previous: dict | None = None) -> dict:
    """Generate an importable project roadmap and the primary scan's process design."""
    previous = previous or {}
    active = []
    for source in docs:
        doc = dict(source)
        _, solution = studio.selection(dict(doc, opportunities=studio.clean_opportunities(doc.get("opportunities"))))
        selected = (solution or {}).get("id")
        if doc.get("process_solution") and doc["process_solution"] != selected:
            doc["process"] = {}
        if doc.get("plan_solution") and doc["plan_solution"] != selected:
            doc["playbook"] = {}
        active.append(doc)
    roadmap = _roadmap(active, options, previous.get("roadmap", {}))
    doc = active[0]
    process = studio.clean_process(doc.get("process"))
    graph = _graph(doc, process, options, previous.get("graph", {}))
    roadmap["document"] = studio_roadmap.clean_roadmap(dict(roadmap["document"], diagrams=_diagrams(graph)))
    # Assign evidence to one solution only, even when multiple scans reuse local IDs.
    resources = _resources(doc, process, graph, catalog)
    index = 0
    for source in active:
        extra = []
        for point in studio.clean_opportunities(source.get("opportunities")):
            index += 1
            for number, sol in enumerate(point["solutions"], 1):
                execution = sol["execution"]
                if not execution:
                    continue
                prefix = f"solution_{index}_{number}_"
                extra.append((prefix + "role", sol["title"], sol["building_block"], "", []))
                for k, tool in enumerate(execution["tools"]):
                    extra.append((prefix + str(k), tool["name"], tool["type"], "", []))
        # Never infer a companion scan's classification from the primary one.
        if extra:
            resources.extend(_resources({}, dict(process, to_be=[]), {"to_be":[]},
                                        catalog if source is doc else [], extra))
    return dict(roadmap=roadmap, graph=graph, resources=resources)


def _check_legacy_links(view, document, catalog):
    """Legacy installation documents carry arbitrary installation-wide data."""
    if not view.email or view.scope != org_structure.SCOPE_ALL:
        raise PermissionError("Only organisation administrators can access legacy imports")
    world = studio_roadmap.World(view=view)
    refs = {(c["type"], c["id"]) for c in catalog if c.get("allowed") is True and c.get("available") is True}
    rows = [r for g in document["groups"] for r in g["rows"]]
    for item in rows + document["phases"]:
        for link in item["links"]:
            kind, ref = link["type"], link["ref"]
            if kind in ("use_case", "playbook"):
                studio_roadmap.check_links([link], world)
                continue
            if kind == "job":
                if ":" not in ref:
                    hit = world.job(ref)
                    if hit:
                        ref = f"{hit[0]}:{ref}"
                if ("task", ref) in refs or ("scout", ref) in refs:
                    continue
            elif (kind, ref) in refs:
                continue
            raise PermissionError("Legacy roadmap includes an unavailable resource")


def legacy_roadmap(view, raw, catalog):
    """Create an independent, repeatable snapshot. Caller must load the server's own file."""
    if not view.email or view.scope != org_structure.SCOPE_ALL:
        raise PermissionError("Administrator required")
    if not raw:
        raise ValueError("No existing roadmap")
    doc = studio_roadmap.clean_roadmap(raw)
    _check_legacy_links(view, doc, catalog)
    digest = hashlib.sha256(json.dumps(doc, sort_keys=True).encode()).hexdigest()
    rows = []
    for group in doc["groups"]:
        for row in group["rows"]:
            source = next((link["ref"] for link in row["links"] if link["type"] == "use_case"), "")
            rows.append(dict(row, source_id=source, opportunity_id="", goal=group["name"], evidence="",
                             reason=row["note"], fixed=True, hours=None, provisional=True,
                             criteria="", owner="", depends_on=[]))
    roadmap = dict(document=doc, rows=rows, start_date=doc["start_date"], weeks=doc["weeks"],
                   legacy_digest=digest, issues=doc["open_points"], blockers=[], overrides={})
    graph = dict(as_is=[], to_be=[], edges=[], exceptions=[], issues=[], blockers=[])
    return dict(roadmap=roadmap, graph=graph, resources=[])


def versions_visible(view, versions):
    """Deny whole snapshots, including exports, if a named resource was revoked.

    Caller checks all project and source permissions separately. Don't probe
    the installation catalog while reading a version with no resource refs.
    """
    if not view.email:
        return []
    visible, catalog = [], None
    for v in versions:
        roadmap = v.get("roadmap") or {}
        matches = [r for r in v.get("resources", []) if r.get("ref") or r.get("alternatives")]
        if not matches and not roadmap.get("legacy_digest"):
            visible.append(v)
            continue
        if catalog is None:
            catalog = accessible_catalog(view)
        if roadmap.get("legacy_digest"):
            try:
                _check_legacy_links(view, roadmap["document"], catalog)
            except (ValueError, PermissionError, KeyError):
                continue
        sensitivity = v.get("graph", {}).get("data_sensitivity")
        current = {(c["type"], c["id"], _text(c["name"])) for c in catalog if _eligible(c, sensitivity)}

        def allowed(r, current=current):
            if (r["type"], r["ref"], r["name"]) not in current:
                return False
            refs, names = r.get("alternative_refs", []), r.get("alternatives", [])
            return len(refs) == len(names) and all((r["type"], ref, name) in current
                                                  for ref, name in zip(refs, names, strict=True))

        if all(allowed(r) for r in matches):
            visible.append(v)
    return visible
