"""A live, permission-filtered projection of Studio use cases onto the weekly planner."""
from __future__ import annotations

import hashlib
import json

from api import org_structure as org


def audiences(view, structure=None):
    data = structure if structure is not None else org.load()
    teams = {k: t.get("name") or k for k, t in (data.get("teams") or {}).items()
             if isinstance(t, dict) and view.sees_team(k, t)}
    member_depts = {k.split("/", 1)[0] for k in view.member_teams | view.lead_teams}
    depts = {k: d.get("name") or k for k, d in org.departments(data).items()
             if view.sees_department(k) or k in member_depts or view.email in (d.get("members") or [])}
    return {"team": teams, "department": depts}


def participant(view, doc, groups=None):
    kind = doc.get("scan_scope")
    return kind in ("team", "department") and doc.get(kind) in (groups or audiences(view))[kind]


def set_scope(view, doc, body):
    kind = body.get("scan_scope")
    if kind not in ("individual", "team", "department"):
        raise ValueError("Unknown quickscan audience")
    if doc["owner"] != view.email and view.scope != org.SCOPE_ALL:
        raise PermissionError("Only the owner or administrator can change the audience")
    target = str(body.get(kind) or "") if kind != "individual" else ""
    if kind != "individual" and target not in audiences(view)[kind]:
        raise PermissionError("This quickscan audience is unavailable")
    doc.update(scan_scope=kind, team=target if kind == "team" else "",
               department=target if kind == "department" else "")


def start_week(value):
    from api import studio_library as lib
    day = lib._day(value)
    if value and (day is None or day.year > 9997):
        raise ValueError("Invalid start date")
    return lib._monday(day).isoformat() if day else ""


def set_settings(doc, raw):
    from api import studio, studio_library as lib
    if not isinstance(raw, dict):
        raise ValueError("Invalid roadmap settings")
    settings = dict(doc.get("roadmap_settings") or {})
    if "workstream" in raw:
        settings["workstream"] = str(raw["workstream"] or "").strip()[:100]
    if "assignee" in raw:
        person = org.norm_email(raw["assignee"])
        if raw["assignee"] and (not person or person not in {doc["owner"], settings.get("assignee")} | lib.known_people()):
            raise ValueError("Unknown responsible person")
        if person and person != doc["owner"] and not studio._visible(org.scope_for(person), doc):
            raise ValueError("Choose a responsible person with access to this case")
        settings["assignee"] = person
    if "start" in raw:
        settings["start"] = start_week(raw["start"])
    if "weeks" in raw:
        weeks = str(raw["weeks"] or "")
        if weeks and (not weeks.isdigit() or len(weeks) > 2 or not 1 <= int(weeks) <= lib.MAX_WEEKS):
            raise ValueError("Duration must be between 1 and 52 weeks")
        settings["weeks"] = int(weeks) if weeks else None
    doc["roadmap_settings"] = settings


def _priority(solution):
    impact, effort = solution["impact"], solution["effort"]
    return (impact - effort, impact, -effort)


def fork_id(origin):
    raw = json.dumps(origin, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return "uc_" + hashlib.sha256(raw).hexdigest()[:12]


def option_keys(doc):
    from api import studio
    return {fork_id({"case": doc["id"], "solution": sol["id"], "title": sol["title"]})
            for opp in studio.clean_opportunities(doc.get("opportunities")) for sol in opp["solutions"]}


def set_option_start(doc, change):
    from api import studio
    if not isinstance(change, dict) or "start" not in change:
        raise ValueError("Invalid option schedule")
    key = change.get("id")
    if not isinstance(key, str) or key not in option_keys(doc) or studio._path(key).exists():
        raise ValueError("The matrix option changed. Reload the roadmap.")
    starts = doc.setdefault("option_starts", {})
    start = start_week(change["start"])
    if start:
        starts[key] = start
    else:
        starts.pop(key, None)


def projection(view, *, level="auto", target="", matrix=False):
    data = org.load()
    rows = items_for(view, matrix=matrix, structure=data)
    groups = audiences(view, data)
    people = {view.email: view.email}
    for row in rows:
        if view.scope == org.SCOPE_ALL or row["team"] in view.lead_teams or row["department"] in view.departments:
            people[row["assignee"]] = row["assignee"]
        # Partners can browse the team cases already shared with them.
        if getattr(view, "is_partner", False) and row["team"]:
            groups["team"][row["team"]] = row["team_name"]
    levels = {"person": people, **{kind: choices for kind, choices in groups.items() if choices}}
    if view.scope == org.SCOPE_ALL:
        levels["org"] = {}
    if level == "auto":
        level = "org" if "org" in levels else "person"
    if level not in levels or (target and target not in levels[level]):
        raise PermissionError("This roadmap view is unavailable")
    if level != "org":
        own = {"person": {view.email}, "team": view.member_teams | view.lead_teams,
               "department": view.departments | {k.partition("/")[0] for k in view.member_teams | view.lead_teams}}
        choices = levels[level]
        target = target or min(choices, key=lambda key: (key not in own[level], choices[key].casefold(), key))
        field = "assignee" if level == "person" else level
        rows = [row for row in rows if row[field] == target]
    return {"items": rows, "levels": levels, "level": level, "target": target, "me": view.email}


def items_for(view, *, matrix=False, structure=None):
    from api import studio, studio_library as lib
    data = structure if structure is not None else org.load()
    groups = audiences(view, data)
    depts = org.departments(data)
    linked = {i["use_case"]: i for i in lib.backlog_items() if i.get("use_case") and lib._visible_item(view, i)}
    rows = []
    alternatives = {}
    for doc in studio.visible_documents(view, groups):
        uc = doc["id"]
        # Honour schedules set before the case roadmap existed.
        settings = {**{k: v for k, v in linked.get(uc, {}).items() if k in ("assignee", "start", "weeks")},
                    **(doc.get("roadmap_settings") or {})}
        opportunities = studio.clean_opportunities(doc.get("opportunities"))
        chosen_opp, chosen = studio.selection(dict(doc, opportunities=opportunities))
        pairs = [(opp, sol) for opp in opportunities for sol in opp["solutions"]]
        opp, sol = (chosen_opp, chosen) if chosen else max(pairs, key=lambda pair: _priority(pair[1]), default=({}, {}))
        goals = doc.get("goals") or []
        goal = next((g for g in goals if g.get("name") == opp.get("goal")), goals[0] if goals else {})
        phase = doc.get("phase") or "discover"
        built = any(b.get("status") == "ok" for b in doc.get("build_log") or [])
        team = doc.get("team") or (org.team_of(doc["owner"], data) if not doc.get("department") else "")
        dept = doc.get("department") or (data.get("teams") or {}).get(team, {}).get("department") or team.partition("/")[0]
        current_plan = bool(chosen) and doc.get("plan_solution", sol.get("id")) == sol.get("id")
        plan = (doc.get("automation_plan") or {}) if current_plan else {}
        row = dict(settings, id=uc, revision=doc.get("updated_at"), has_plan=current_plan and bool((doc.get("playbook") or {}).get("components")), title=doc.get("title") or "", owner=doc["owner"], assignee=settings.get("assignee") or doc["owner"],
                   team=team, team_name=(data.get("teams") or {}).get(team, {}).get("name") or team,
                   department=dept, department_name=depts.get(dept, {}).get("name") or dept, workstream=settings.get("workstream") or "",
                   scan_scope=doc.get("scan_scope") or ("team" if doc.get("team") else "individual"),
                   solution=sol.get("title") or "", solution_id=sol.get("id") or "", chosen=bool(chosen),
                   impact=sol.get("impact"), effort=sol.get("effort"), pain=opp.get("title") or "", how=sol.get("how") or "",
                   experiment=sol.get("test") or "", outcome=plan.get("outcome") or goal.get("name") or opp.get("goal") or "",
                   kpi=goal.get("kpi") or "", target=goal.get("target") or "", criteria=plan.get("pilot_criteria") or [],
                   uc_phase=phase, status="built" if built else "design" if phase != "discover" else "chosen" if chosen else "idea",
                   editable=studio._editable(view, doc, groups), plan=None)
        rows.append(row)
        if matrix:
            for candidate_opp, candidate in pairs:
                if candidate["id"] == sol.get("id"):
                    continue
                candidate_goal = next((g for g in goals if g.get("name") == candidate_opp.get("goal")), {})
                origin = {"case": uc, "solution": candidate["id"], "title": candidate["title"]}
                key = fork_id(origin)
                alternatives[key] = dict(row, id=key, source_case=uc, source_title=doc.get("title") or "",
                    alternative=True, title=candidate["title"], solution=candidate["title"], solution_id=candidate["id"],
                    chosen=False, has_plan=False, impact=candidate["impact"], effort=candidate["effort"],
                    outcome=candidate_goal.get("name") or candidate_opp.get("goal") or "",
                    kpi=candidate_goal.get("kpi", ""), target=candidate_goal.get("target", ""),
                    pain=candidate_opp.get("title", ""), how=candidate["how"], experiment=candidate["test"],
                    criteria=[], status="idea", uc_phase="discover", start=(doc.get("option_starts") or {}).get(key, ""), weeks=None)
    if matrix:
        existing = {row["id"] for row in rows}
        rows.extend(row for key, row in alternatives.items() if key not in existing)
    rows.sort(key=lambda r: (-(r["impact"] - r["effort"]), -r["impact"], r["id"]) if r["impact"] is not None else (10, 0, r["id"]))
    scheduled = [r for r in rows if r["impact"] is not None or r.get("start")]
    plans = lib.plan([dict(r, rank=i) for i, r in enumerate(scheduled)])
    for row in rows:
        row["plan"] = plans.get(row["id"])
    return rows


def interview_context(doc):
    kind = doc.get("scan_scope") or ("team" if doc.get("team") else "individual")
    if kind == "department":
        return f"Afdelingsquickscan ({doc.get('department')}). Vraag naar processen over teams heen, overdrachten, eigenaarschap en het resultaat voor de afdeling.\n"
    if kind == "team":
        return f"Teamquickscan ({doc.get('team')}). Onderzoek een gedeelde werkwijze, de rollen en het resultaat voor het team.\n"
    return "Individuele quickscan. Vraag naar het eigen werk, knelpunten en het gewenste resultaat voor de deelnemer.\n"
