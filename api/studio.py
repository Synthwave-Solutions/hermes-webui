"""Use Case Studio: discover, design, playbook, build (8 Nov 2026).

The thinking of SynthDrive's QuickScan and Deep Dive, as a SynthPulse
screen: a person describes their work, the model proposes goals, pain points
and opportunities (impact and effort), the person picks one and describes
the process as it is, the model proposes the process as it should be with a
building block per step, and that becomes a Playbook of components (skills,
scheduled tasks with their value, human steps, connections).

Building happens in the browser through the existing routes, under the
person's own rights and governance (``/api/skills/save``,
``/api/crons/create`` paused and with its value and team, ``/api/kanban/
tasks``). This module stores use cases and runs the three model steps.

Storage: ``STATE_DIR/studio/<id>.json``, one document per use case with its
owner. A person sees their own use cases; organisation admins see all,
department admins those of teams in their departments.

Partners (``org_structure`` ``partner_role``): the consultant and developer
that the supplier assigned to this installation see and work on every use
case that has a team, and on their own; qa only reads. A use case can name
its ``consultant``, who must be a current partner.
"""
from __future__ import annotations

import json
import logging
import os
import re
import secrets
import threading
import time
from pathlib import Path
from urllib.parse import parse_qs

from api import org_structure, studio_portfolio
from api import studio_routing as routing
from api.helpers import j

logger = logging.getLogger(__name__)

_LOCK = threading.RLock()
_ID_RE = re.compile(r"^uc_[a-f0-9]{12}$")
PHASES = ("discover", "design", "playbook", "build", "measure")
BLOCKS = tuple(routing.LABELS)
COMPONENT_TYPES = BLOCKS
MAX_TEXT = 6000


def _dir() -> Path:
    from api.config import STATE_DIR

    path = Path(STATE_DIR) / "studio"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _path(uc_id: str) -> Path:
    if not _ID_RE.match(str(uc_id or "")):
        raise KeyError("Use case not found")
    return _dir() / f"{uc_id}.json"


def _load(uc_id: str) -> dict:
    try:
        return json.loads(_path(uc_id).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise KeyError("Use case not found") from None


def _changed() -> None:
    """Tell the central summary that Studio changed (debounced there; never raises)."""
    try:
        from api import studio_report

        studio_report.note_change()
    except Exception:
        logger.debug("studio report not notified", exc_info=True)


def _save(doc: dict) -> dict:
    doc["updated_at"] = time.time()
    path = _path(doc["id"])
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)
    _changed()
    return doc


def _visible(view: org_structure.ViewScope, doc: dict, groups=None) -> bool:
    if studio_portfolio.participant(view, doc, groups):
        return True
    if view.scope == org_structure.SCOPE_ALL or doc.get("owner") == view.email:
        return True
    team = doc.get("team") or ""
    if bool(team) and view.is_partner:
        return True
    return bool(team) and view.scope == org_structure.SCOPE_DEPARTMENTS and view.edits_team(team)


def _deletable(view, doc) -> bool:
    return doc.get("owner") == view.email or view.scope == org_structure.SCOPE_ALL


def _editable(view, doc, groups=None) -> bool:
    if studio_portfolio.participant(view, doc, groups):
        return True
    if _deletable(view, doc):
        return True
    # A consultant or developer works on every use case that belongs to a team.
    return bool(doc.get("team")) and view.partner_edits


def visible_documents(view, groups=None):
    groups = groups or studio_portfolio.audiences(view)
    for path in sorted(_dir().glob("uc_*.json")):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if _visible(view, doc, groups):
            yield doc


def list_for(view) -> list[dict]:
    rows = []
    for doc in visible_documents(view):
        rows.append({k: doc.get(k) for k in ("id", "title", "owner", "team", "department", "scan_scope", "phase", "updated_at", "created_at", "voice_session",
                                                 "consultant")}
                        | {"components": len(((doc.get("playbook") or {}).get("components") or [])),
                           "built": sum(1 for b in doc.get("build_log") or [] if b.get("status") == "ok")})
    return sorted(rows, key=lambda r: -(r.get("updated_at") or 0))


# ── Validation of what the browser stores ────────────────────────────────────

def _txt(value, limit=400) -> str:
    return " ".join(str(value or "").split())[:limit]


def _int(value, lo=0, hi=6000) -> int:
    try:
        return max(lo, min(hi, int(round(float(value)))))
    except (TypeError, ValueError, OverflowError):
        return lo


def clean_goals(items) -> list:
    return [{"name": _txt(g.get("name"), 120), "kpi": _txt(g.get("kpi"), 160), "baseline": _txt(g.get("baseline"), 100),
             "target": _txt(g.get("target"), 100), "chosen": bool(g.get("chosen", True))}
            for g in (items or [])[:5] if isinstance(g, dict) and _txt(g.get("name"))]


def _plan_text(value, limit=1200):
    """Preserve multi-step explanations and mark unusually long input explicitly."""
    full = _txt(value, limit + 1)
    if len(full) <= limit:
        return full
    return (full[:limit-1].rsplit(" ", 1)[0] or full[:limit-1]) + "…"


def _clean_solution(s, opp_id, j, legacy=None) -> dict:
    s = s if isinstance(s, dict) else {}
    legacy = legacy or {}
    block = s.get("building_block") if s.get("building_block") in BLOCKS else (
        legacy.get("building_block") if legacy.get("building_block") in BLOCKS else "task")
    return {"id": _txt(s.get("id"), 24) or f"{opp_id}s{j + 1}",
            "title": _txt(s.get("title") or legacy.get("title"), 140),
            "building_block": block,
            "execution": routing.clean(s.get("execution"), _plan_text),
            "impact": _int(s.get("impact", legacy.get("impact", 3)), 1, 5),
            "effort": _int(s.get("effort", legacy.get("effort", 3)), 1, 5),
            "how": _plan_text(s.get("how") or legacy.get("why")), "test": _plan_text(s.get("test"))}


def clean_opportunities(items) -> list:
    """Opportunities (problem space) with solutions underneath (solution
    space). An old opportunity without solutions becomes one solution."""
    out = []
    for i, o in enumerate((items or [])[:12]):
        if not isinstance(o, dict) or not _txt(o.get("title")):
            continue
        opp_id = _txt(o.get("id"), 20) or f"o{i + 1}"
        raw = [s for s in (o.get("solutions") or []) if isinstance(s, dict) and _txt(s.get("title"))][:4]
        solutions = [_clean_solution(s, opp_id, j) for j, s in enumerate(raw)] or [_clean_solution({}, opp_id, 0, o)]
        seen = set()
        for position, s in enumerate(solutions):
            if s["id"] in seen or not s["id"].startswith(opp_id):
                s["id"] = f"{opp_id}s{position + 1}"
            seen.add(s["id"])
        out.append({"id": opp_id, "title": _txt(o.get("title"), 140), "goal": _txt(o.get("goal"), 120),
                    "evidence": _txt(o.get("evidence"), 240), "pain": _txt(o.get("pain") or o.get("title"), 200), "cause": _txt(o.get("cause"), 200),
                    "solutions": solutions})
    return out


def selection(doc) -> tuple[dict | None, dict | None]:
    """(opportunity, solution) for ``doc.selected``: a solution id, or an
    opportunity id (its first solution)."""
    sel = str(doc.get("selected") or "")
    for o in doc.get("opportunities") or []:
        for s in o.get("solutions") or []:
            if s.get("id") == sel:
                return o, s
        if o.get("id") == sel:
            return o, (o.get("solutions") or [None])[0]
    return None, None


DATA_LEVELS = ("public", "internal", "confidential", "personal")
PER_WEEK = {"day": 5, "week": 1, "month": 12 / 52}


def _brief_lines(items, limit=3):
    if not isinstance(items, list):
        return []
    return [line for item in items if isinstance(item, str) and (line := _txt(item, 240))][:limit]


def _workshop_rows(items, columns, required):
    if not isinstance(items, list):
        return []
    return [{k: _txt(item.get(k), 240) for k in columns}
            for item in items[:6] if isinstance(item, dict) and _txt(item.get(required))]


def _automation_plan(raw):
    raw = raw if isinstance(raw, dict) else {}
    return {"outcome": _txt(raw.get("outcome"), 240),
            "stages": _workshop_rows(raw.get("stages"), ("name", "action", "owner", "ready_when"), "action"),
            "dependencies": _brief_lines(raw.get("dependencies"), 5),
            "pilot_criteria": _brief_lines(raw.get("pilot_criteria"), 5)}


def _step_minutes(value):
    if isinstance(value, bool):
        return None
    try:
        minutes = float(value)
        if not 0 <= minutes < float("inf"):
            return None
        return _int(minutes)
    except (ValueError, TypeError, OverflowError):
        return None


def clean_process(raw) -> dict:
    raw = raw if isinstance(raw, dict) else {}

    def steps(items, to_be=False):
        out = []
        for s in (items or [])[:20]:
            if not isinstance(s, dict) or not _txt(s.get("step")):
                continue
            row = {"step": _txt(s.get("step"), 160), "actor": _txt(s.get("actor"), 40) or "mens",
                   "minutes": _step_minutes(s.get("minutes"))}
            if to_be:
                row["building_block"] = s.get("building_block") if s.get("building_block") in BLOCKS else "human"
                row["note"] = _txt(s.get("note"), 240)
                row["reuse"] = []  # Session-specific suggestions never become shared source data.
                row["replaces"] = sorted({_int(n, 1, 20) for n in (s.get("replaces") or [])[:10]
                                          if str(n).strip().lstrip("-").isdigit() and int(n) > 0})
            else:
                tools = s.get("tools") if isinstance(s.get("tools"), list) else []
                row["tools"] = [t for t in (_txt(t, 40) for t in tools[:5]) if t]
                row["pain"] = _txt(s.get("pain"), 200)
                row["decision"] = bool(s.get("decision"))
            out.append(row)
        return out

    metrics = [{"name": _txt(m.get("name"), 80), "baseline": _txt(m.get("baseline"), 100), "target": _txt(m.get("target"), 100)}
               for m in (raw.get("metrics") or [])[:3] if isinstance(m, dict) and _txt(m.get("name"))]
    freq = raw.get("frequency") if isinstance(raw.get("frequency"), dict) else {}
    frequency = {"count": _int(freq.get("count"), 0, 10000),
                 "per": freq.get("per") if freq.get("per") in PER_WEEK else "week"}
    data = raw.get("data_sensitivity") if raw.get("data_sensitivity") in DATA_LEVELS else ""
    as_is, to_be = steps(raw.get("as_is")), steps(raw.get("to_be"), True)
    return {"as_is": as_is, "to_be": to_be, "metrics": metrics, "frequency": frequency,
            "data_sensitivity": data, "data_note": _txt(raw.get("data_note"), 240) if data else "",
            "questions": _brief_lines(raw.get("questions")),
            "exceptions": _workshop_rows(raw.get("exceptions"), ("when", "action", "owner"), "when"),
            "baseline": baseline(as_is, to_be, frequency),
            "description": str(raw.get("description") or "")[:MAX_TEXT]}


def baseline(as_is, to_be, frequency) -> dict:
    """Minutes per run before and after, and hours per week when the frequency is known."""
    def total(steps):
        return sum(s["minutes"] for s in steps) if steps and all(s.get("minutes") is not None for s in steps) else None
    before, after = total(as_is), total(to_be)
    runs = (frequency.get("count") or 0) * PER_WEEK.get(frequency.get("per") or "week", 1)
    out = {"minutes_before": before, "minutes_after": after, "runs_per_week": round(runs, 2)}
    if runs and before is not None:
        out["hours_week_before"] = round(before * runs / 60, 1)
    if runs and after is not None:
        out["hours_week_after"] = round(after * runs / 60, 1)
    return out


_SLUG = re.compile(r"[^a-z0-9]+")


def clean_components(items) -> list:
    out = []
    seen = set()
    for c in (items or [])[:12]:
        if not isinstance(c, dict) or c.get("type") not in COMPONENT_TYPES:
            continue
        key = _SLUG.sub("-", str(c.get("key") or c.get("name") or "").lower()).strip("-")[:48] or f"c{len(out) + 1}"
        if key in seen:
            key = f"{key}-{len(out) + 1}"
        seen.add(key)
        row = {"key": key, "type": c["type"], "name": _txt(c.get("name"), 100), "include": c.get("include", True) is not False,
               "reuse": ""}
        if c["type"] in routing.ADVISORY:
            row.update(why=_txt(c.get("why"), 300), provider=_txt(c.get("provider"), 100))
        elif c["type"] == "task":
            per = c.get("per") if c.get("per") in ("run", "day", "week") else "run"
            row.update({"schedule": _txt(c.get("schedule"), 60) if "schedule" in c else "0 8 * * 1",
                        "prompt": str(c.get("prompt") or "")[:4000], "bot": _txt(c.get("bot"), 64).lower(),
                        "before_minutes": _int(c.get("before_minutes"), 0, 6000),
                        "review_minutes": _int(c.get("review_minutes"), 0, 6000), "per": per})
        elif c["type"] == "bot":
            row.update({"description": _txt(c.get("description"), 300),
                        "instructions": str(c.get("instructions") or "")[:4000]})
        elif c["type"] == "skill":
            row.update({"description": _txt(c.get("description"), 300), "content": str(c.get("content") or "")[:12000]})
        elif c["type"] == "human":
            row.update({"who": _txt(c.get("who"), 120), "what": _txt(c.get("what"), 300)})
        elif c["type"] == "connection":
            row.update({"provider": _txt(c.get("provider"), 60), "why": _txt(c.get("why"), 200)})
        out.append(row)
    return out


_JOB_ID = re.compile(r"[a-f0-9]{12}")


def _built_task(row: dict) -> dict:
    """The scheduled task a build step made; a name alone breaks when the task is renamed."""
    job_id = str(row.get("job_id") or "")
    return {"job_id": job_id, "store": _txt(row.get("store"), 64)} if _JOB_ID.fullmatch(job_id) else {}


def update(view, body: dict, *, expected_revision=None, matrix_origin=None) -> dict:
    uc_id = str(body.get("id") or "")
    with _LOCK:
        if not uc_id:
            case_id = studio_portfolio.fork_id(matrix_origin) if matrix_origin else "uc_" + secrets.token_hex(6)
            doc = {"id": case_id, "owner": view.email, "created_at": time.time(),
                   "title": "", "team": "", "phase": "discover", "notes": [], "goals": [], "opportunities": [],
                   "selected": "", "ui_view": "tree", "process": {}, "playbook": {"version": 0, "components": []}, "build_log": []}
            if matrix_origin:
                doc["matrix_origin"] = matrix_origin
        else:
            doc = _load(uc_id)
            if not _editable(view, doc):
                raise PermissionError("Only the owner can change this use case")
            revision = expected_revision if expected_revision is not None else body.get("revision")
            if revision is not None and doc.get("updated_at") != revision:
                raise ValueError("This use case changed during generation. Review the latest canvas and retry.")
        if "selected" in body or "opportunities" in body:
            _, previous = selection(doc)
            if previous:
                for marker, artifact in (("process_solution", doc.get("process")), ("plan_solution", (doc.get("playbook") or {}).get("components"))):
                    if artifact:
                        doc.setdefault(marker, previous["id"])
        if "scan_scope" in body:
            studio_portfolio.set_scope(view, doc, body)
        elif "team" in body and doc.get("scan_scope") and body["team"] != doc.get("team"):
            raise ValueError("Change the quickscan audience to move this case")
        if "roadmap_settings" in body:
            studio_portfolio.set_settings(doc, body["roadmap_settings"])
        if "option_schedule" in body:
            if not uc_id or body.get("revision") is None:
                raise ValueError("A current case revision is required")
            studio_portfolio.set_option_start(doc, body["option_schedule"])
        if "questions" in body:
            doc["questions"] = _brief_lines(body["questions"])
        if "automation_plan" in body:
            doc["automation_plan"] = _automation_plan(body["automation_plan"])
        if "title" in body:
            doc["title"] = _txt(body.get("title"), 120)
        if "team" in body and "scan_scope" not in body:
            team = str(body.get("team") or "")
            if team and team not in org_structure.team_keys():
                raise ValueError("Unknown team")
            doc["team"] = team
        if "phase" in body and body.get("phase") in PHASES:
            doc["phase"] = body["phase"]
        if "consultant" in body:   # empty = nobody named
            who = org_structure.norm_email(body.get("consultant"))
            if body.get("consultant") and not who:
                raise ValueError("The consultant must be an e-mail address")
            if who and who != doc.get("consultant") and org_structure.partner_for(who) is None:
                raise ValueError("The consultant must be a partner assigned to this installation")
            doc["consultant"] = who
        if "notes" in body:
            doc["notes"] = [{"role": n.get("role") if n.get("role") in ("user", "agent") else "user",
                             "text": str(n.get("text") or "")[:MAX_TEXT], "at": n.get("at") or time.time()}
                            for n in (body.get("notes") or [])[-40:] if isinstance(n, dict)]
        if "goals" in body:
            doc["goals"] = clean_goals(body.get("goals"))
        if "opportunities" in body:
            doc["opportunities"] = clean_opportunities(body.get("opportunities"))
            if doc.get("option_starts"):
                keys = studio_portfolio.option_keys(doc)
                doc["option_starts"] = {k: v for k, v in doc["option_starts"].items() if k in keys}
        if "voice_session" in body:
            if view.email != doc["owner"]:
                raise PermissionError("Only the owner can link an interview")
            sid = str(body.get("voice_session") or "")
            if sid and not re.fullmatch(r"[A-Za-z0-9_-]{4,64}", sid):
                raise ValueError("Invalid session")
            doc["voice_session"] = sid
        if "ui_view" in body and body.get("ui_view") in ("matrix", "tree"):
            doc["ui_view"] = body["ui_view"]
        if "selected" in body:
            doc["selected"] = _txt(body.get("selected"), 24)
            if doc["selected"] and selection(doc) == (None, None):
                raise ValueError("Unknown opportunity or solution")
        if "process" in body or "components" in body:
            _, selected_solution = selection(doc)
            if selected_solution:
                if "process" in body:
                    doc["process_solution"] = selected_solution["id"]
                if "components" in body:
                    doc["plan_solution"] = selected_solution["id"]
        if "process" in body:
            doc["process"] = clean_process(body.get("process"))
        if "components" in body:
            pb = doc.get("playbook") or {"version": 0}
            doc["playbook"] = {"version": int(pb.get("version") or 0) + 1, "components": clean_components(body.get("components")),
                               "saved_at": time.time(), "saved_by": view.email}
        if "build_log" in body:
            doc["build_log"] = [{"key": _txt(b.get("key"), 48), "type": _txt(b.get("type"), 20),
                                 "status": b.get("status") if b.get("status") in ("ok", "failed", "skipped") else "failed",
                                 "ref": _txt(b.get("ref"), 200), "error": _txt(b.get("error"), 300), "at": b.get("at") or time.time(),
                                 **_built_task(b)}
                                for b in (body.get("build_log") or [])[:40] if isinstance(b, dict)]
        return _save(doc)


def fork_matrix(view, body):
    """Create the independent case for this alternative once. Keep the source intact."""
    with _LOCK:
        source = _load(str(body.get("from_matrix") or ""))
        if not _visible(view, source) or not _editable(view, source):
            raise PermissionError("This case cannot be prepared")
        pair = next(((o, s) for o in clean_opportunities(source.get("opportunities")) for s in o["solutions"]
                     if s["id"] == body.get("solution_id")), None)
        if not pair:
            raise ValueError("This solution is no longer in the matrix")
        opp, sol = pair
        origin = {"case": source["id"], "solution": sol["id"], "title": sol["title"]}
        target = studio_portfolio.fork_id(origin)
        if _path(target).exists():
            child = _load(target)
            if child.get("matrix_origin") != origin or not _editable(view, child):
                raise PermissionError("The independent case is unavailable")
            return child
        if body.get("revision") != source.get("updated_at"):
            raise ValueError("The source changed. Open the current matrix.")
        payload = {"title": sol["title"], "team": source.get("team", ""),
                   "opportunities": [dict(opp, solutions=[sol])], "selected": sol["id"],
                   "goals": [g for g in source.get("goals") or [] if g.get("name") == opp.get("goal")] or (source.get("goals") or [])[:1],
                   "notes": [n for n in source.get("notes") or [] if n.get("role") == "user"],
                   "roadmap_settings": {"workstream": (source.get("roadmap_settings") or {}).get("workstream", "")}}
        if start := (source.get("option_starts") or {}).get(target):
            payload["roadmap_settings"]["start"] = start
        if source.get("scan_scope"):
            payload.update(scan_scope=source["scan_scope"], department=source.get("department", ""))
        return update(view, payload, matrix_origin=origin)


# ── Model steps ──────────────────────────────────────────────────────────────

DISCOVER = """Je bent de AI-consultant van SynthPulse en maakt een opportunity solution tree (QuickScan).
Iemand vertelt over zijn werk. Krijg je context over de organisatie, sluit dan aan op hun doelen, systemen en
beleid (noem systemen die ze al gebruiken) zonder er iets bij te verzinnen. Bouw drie lagen, strikt gescheiden:

1. GEWENST DOEL (1 tot 3): de uitkomst die het team wil bereiken, in hun eigen taal. Meetbaar: een KPI met
   nulmeting en doelwaarde. Gebruik alleen getallen die de persoon noemt; anders "nulmeting nog bepalen"
   of "doelwaarde nog bepalen". De naam van het doel geeft de richting ("offertes sneller de deur uit"),
   zonder een getal of termijn die de persoon niet zelf noemde. Nulmeting en doelwaarde zijn kort: een getal
   met eenheid ("3 dagen", "15 per week"), geen zin.
   Een doel is nooit een oplossing ("minder openstaande facturen", niet "een bot die aanmaant").
2. KANSEN (alleen onderbouwde kansen, maximaal 5): behoeften, knelpunten of wensen die het doel in de weg staan, geformuleerd vanuit de
   medewerker of klant ("ik verlies elke maandag twee uur aan nabellen"). Nog GEEN oplossing. Elke kans hoort
   bij precies één doel (veld goal = naam van dat doel) en heeft een korte oorzaak. Zet in evidence een korte letterlijke passage uit het interview die het knelpunt onderbouwt, of een lege tekst.
Vraag naar een recent concreet voorbeeld, de betrokkene, frequentie, uitzonderingen en het gevolg voor de klant.
Werk met de beschikbare notities, post-its of transcripties als brongegevens. Leid geen rechten af uit een systeemnaam.
3. OPLOSSINGEN (1 tot 3 voorstellen per kans): concreet wat de Super Agent, een bot of een geplande taak doet.
   - building_block: task (geplande taak), skill (werkwijze), bot (vaste AI-collega), connection (koppeling),
     human, custom, scout, swarm, cli, mcp, screen of tool.
   - impact 1-5: bijdrage aan de KPI van het doel. effort 1-5: bouwen plus verandering voor het team.
   - how: in een zin hoe het werkt. test: het kleinste experiment om het te bewijzen (bijv. "een week lang
     concepten laten maken en vergelijken").
Verzin geen feiten. Ontbreekt informatie die de keuze verandert, zet dan 1 tot 3 korte vragen in "questions".
Antwoord in het Nederlands, alleen JSON:
{"title": "korte titel", "goals": [{"name": "...", "kpi": "...", "baseline": "...", "target": "..."}],
 "opportunities": [{"id": "o1", "goal": "<name van het doel>", "title": "...", "cause": "...", "evidence": "...",
   "solutions": [{"id": "o1s1", "title": "...", "building_block": "task", "impact": 4, "effort": 2,
                  "how": "...", "test": "..."}]}],
 "questions": ["..."]}"""

DESIGN = """Je bent de AI-consultant van SynthPulse en doet de Deep Dive op een gekozen oplossing.
Je krijgt het doel, de kans, de gekozen oplossing en wat de persoon vertelt over het huidige proces.

1. NULMETING: hoe vaak loopt dit proces (frequency: count plus per day/week/month). Gebruik alleen wat de persoon
   noemt; weet je het niet, zet count op 0 en stel er een vraag over.
2. ZOALS HET NU GAAT (as_is, 3 tot 10 stappen, in volgorde): per stap step (werkwoord vooraan), actor (mens of
   systeem), minutes per keer (alleen een genoemde duur, anders null), tools (systemen of bestanden die erbij gebruikt
   worden, zoals Excel, Outlook, Exact), pain (het knelpunt in die stap, leeg als er geen is) en decision (true als
   er in die stap een menselijke beslissing valt).
3. ZOALS HET WORDT (to_be): per stap step, actor (agent, mens of systeem), building_block (task, skill, bot,
   human, connection, custom, scout, swarm, mcp, cli, screen, tool), minutes (genoemd handwerk per keer inclusief controle, anders null), replaces (nummers van de
   as_is-stappen die deze stap vervangt) en een korte note. Beslissingen blijven bij de mens: een stap met
   decision in as_is komt terug als stap voor een mens (human). De agent maakt concepten en verstuurt nooit zelf.
4. DATA: data_sensitivity is public, internal, confidential of personal (persoonsgegevens) met data_note (waarom,
   een zin). Bij personal: noem in de note welke gegevens het zijn.
5. METRICS (1 tot 3): sluit aan op de KPI van het doel; baseline en target kort, een getal met eenheid
   ("50 min", "3 dagen") of "nog bepalen", geen zin. Een target alleen als de persoon het noemde of als het
   volgt uit de minuten van to_be; anders "nog bepalen".
6. EXCEPTIONS: bij welke afwijking stopt de automatisering, wie beslist en welke herstelactie volgt? Verzin geen rollen.
7. QUESTIONS (0 tot 3): wat je nog moet weten om het ontwerp te kunnen bouwen.

Nederlands, eenvoudige woorden. Alleen JSON:
{"frequency": {"count": 15, "per": "week"},
 "as_is": [{"step": "...", "actor": "mens", "minutes": 20, "tools": ["Word"], "pain": "...", "decision": false}],
 "to_be": [{"step": "...", "actor": "agent", "building_block": "task", "minutes": 5, "replaces": [1, 2], "note": "..."}],
 "exceptions": [{"when": "...", "action": "...", "owner": "..."}],
 "data_sensitivity": "internal", "data_note": "...",
 "metrics": [{"name": "...", "baseline": "...", "target": "..."}], "questions": ["..."]}"""

PLAYBOOK = """Maak van het nieuwe proces een uitvoerbaar Playbook voor SynthPulse. Geef elke component een
type (bot, task, skill, human, connection, scout, swarm, mcp, cli, screen, tool of custom) en een korte name, plus de velden hieronder:
- bot: alleen als het team een vaste AI-collega voor dit werk nodig heeft. Velden: name (bijv. "Debiteuren Bot"),
  description, instructions (de rol in de jij-vorm, wat hij wel en niet doet, verstuurt nooit zelf iets).
  Een task die door deze bot gedaan wordt, krijgt bot: <de name van de bot>.
- task: een geplande taak. Velden: name, schedule (cron, Europe/Amsterdam, binnen kantoortijden),
  prompt (zelfstandige opdracht voor de agent, Nederlands, verstuurt NOOIT iets naar anderen maar maakt concepten
  en levert in dit gesprek af), before_minutes en review_minutes (handwerk eerst en controle nu), per (run/day/week).
- skill: een werkwijze als Markdown. Velden: name (kort), description, content (SKILL-tekst met stappen).
- human: een stap die bij een mens blijft. Velden: name, who, what.
- connection: een benodigde koppeling. Velden: name, provider, why.
Gebruik de nulmeting voor before_minutes en review_minutes. Bij persoonsgegevens of vertrouwelijke data: de prompt
en de instructies zeggen dat de gegevens binnen SynthPulse blijven en alleen in concepten voor een mens staan.
Geef ook een Synthwave Automation Plan voor deze use case. Begin bij de gewenste uitkomst. Orden de voorgestelde
stappen van fundament (data, rechten en afhankelijkheden) via een begrensde pilot tot overdracht en borging.
Vermeld per stap de concrete actie, de verantwoordelijke rol als bekend en wanneer de stap klaar is.
Geef de pilot 1 tot 3 controleerbare acceptatiecriteria. Neem de uitzonderingsroute en de menselijke beslissing mee.
Houd de planning indicatief. Onbevestigde toegang, uren, budgetten, datums of besparingen zijn geen feiten.
Zet dit in het JSON-object naast components als "automation_plan": {"outcome": "...", "stages": [{"name": "...",
"action": "...", "owner": "...", "ready_when": "..."}], "dependencies": ["..."], "pilot_criteria": ["..."]}.
Geef drie korte fasen en alleen de benodigde componenten (maximaal 7). Houd iedere instructie of skill onder 120 woorden. Antwoord uitsluitend met het JSON-object met automation_plan en components."""


DISCOVER += routing.GUIDE + routing.PLAN
DESIGN += routing.GUIDE + """
Maak voor ieder gekozen hulpmiddel een eigen to_be-stap met de juiste building_block.
Benoem in note de aanleiding, invoer, gekozen bewerking, uitvoer en reden. Geef de mens een aparte controlestap.
"""
PLAYBOOK += routing.GUIDE + """
Scout, swarm, mcp, cli, screen, tool en custom zijn voorstellen voor de operator. Gebruik voor elk zijn eigen
type in kleine letters plus name, provider en why (bewerking, benodigde rechten, bewijs en terugval).
Geen taak aanmaken om een ander type te simuleren. Leg in dependencies vast wie elk middel activeert.
Neem het concrete plan per pijnpunt over en scherp het aan op basis van de deepdive en de uitzonderingsroutes.
"""


def _ask_json(system: str, user: str) -> dict:
    """One structured model call through OmniRoute; raises RuntimeError."""
    import urllib.request

    from api.value_tracking import _omniroute_key

    url = os.environ.get("OMNIROUTE_URL", "http://127.0.0.1:20128/v1/chat/completions")
    model = os.environ.get("SP_STUDIO_MODEL", "synthwave-auto")
    body = json.dumps({"model": model, "temperature": 0.2, "max_tokens": 7200 if system == DISCOVER else 4800, "stream": False,
                       "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}).encode()
    headers = {"Content-Type": "application/json"}
    key = _omniroute_key()
    if key:
        headers["Authorization"] = f"Bearer {key}"
    last = "no answer"
    for _ in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=headers), timeout=180) as resp:
                raw = resp.read().decode()
            text = ""
            raw = raw.strip()
            if raw.startswith("{"):
                text = json.loads(raw)["choices"][0]["message"]["content"] or ""
            else:
                for line in raw.splitlines():
                    if line.startswith("data:") and line[5:].strip() not in ("", "[DONE]"):
                        for choice in json.loads(line[5:].strip()).get("choices") or []:
                            text += (choice.get("delta") or {}).get("content") or ""
            start = text.find("{")
            if start >= 0:
                obj, _end = json.JSONDecoder().raw_decode(text[start:])
                if isinstance(obj, dict):
                    return obj
            last = "answer was not JSON"
        except Exception as exc:  # noqa: BLE001
            last = str(exc)[:200]
    raise RuntimeError("The model did not answer usefully (" + last + "). Your input is kept; try again.")


_WORD = re.compile(r"[a-zà-ÿ0-9]{4,}")


_FILLER = {"agent", "maak", "maakt", "maken", "voor", "naar", "door", "wordt", "worden", "elke", "alle", "deze",
           "super", "skill", "taak", "with", "from", "that", "this", "synthwave", "synthpulse", "hermes"}


def _stems(text: str) -> set:
    """Lower-case words of four letters or more, with a plain Dutch or English plural cut off."""
    out = set()
    for w in _WORD.findall(str(text or "").lower()):
        if w in _FILLER:
            continue
        for suffix in ("en", "s"):
            if len(w) > 5 and w.endswith(suffix):
                w = w[: -len(suffix)]
                break
        out.add(w)
    return out


def _reuse_score(words: set, name: str) -> float:
    """How well an existing name fits: two shared words, or most of a short name.

    One shared word in a long name ("klant huisstijl document" for a quote
    about house style) is a coincidence, not something to reuse.
    """
    own = _stems(name)
    shared = len(words & own)
    if not shared:
        return 0
    coverage = shared / len(own)
    if shared >= 2 or coverage >= 0.5:
        return shared + coverage
    return 0


def _reuse_candidates(text, candidates):
    """Only rank names from the current reader's already scoped catalog."""
    words = _stems(text)
    scores = []
    for item in candidates:
        name = item["name"]
        score = (routing.mcp_score(item["id"], text) if item["type"] == "mcp" else routing.match_score(words, name, text))
        if score:
            scores.append((-score, routing.LABELS[item["type"]] + ": " + _txt(name, 100)))
    return [label for _, label in sorted(set(scores))[:3]]


def run_step(view, body: dict) -> dict:
    doc = _load(str(body.get("id") or ""))
    if not _editable(view, doc):
        raise PermissionError("Only the owner can change this use case")
    if body.get("revision") is not None and body["revision"] != doc.get("updated_at"):
        raise ValueError("This use case changed. Review the current design and retry.")
    step = body.get("step")
    text = str(body.get("input") or "").strip()[:MAX_TEXT]
    team_name = ""
    if doc.get("team"):
        team_name = ((org_structure.load().get("teams") or {}).get(doc["team"]) or {}).get("name") or doc["team"]
    notes = list(doc.get("notes") or [])
    if text:
        notes.append({"role": "user", "text": text, "at": time.time()})
    history = "\n".join(f"- {n['text']}" for n in notes if n.get("role") == "user")[-MAX_TEXT:]
    from api import studio_library
    org = studio_library.context_text()
    org_block = f"Over de organisatie (gebruik dit als context, verzin er niets bij):\n{org}\n\n" if org else ""
    scope = doc.get("scan_scope") or ("team" if doc.get("team") else "individual")
    org_block += studio_portfolio.interview_context(doc)
    from api import studio_dossier
    org_block += studio_dossier.context(view, doc)
    person = studio_library.person_context_text(doc.get("owner") or view.email) if scope == "individual" else ""
    if person:
        org_block += f"Over de persoon die dit vertelt:\n{person}\n\n"
    previous_questions = (doc.get("process") or {}).get("questions") if step == "design" else doc.get("questions")
    if previous_questions:
        org_block += "Open vragen uit de vorige ronde (geen bronfeiten): " + json.dumps(previous_questions, ensure_ascii=False) + "\n"
    from api import studio_design
    catalog = studio_design.accessible_catalog(view)
    sensitivity = (doc.get("process") or {}).get("data_sensitivity")
    org_block += routing.prompt_context(catalog, sensitivity)
    if step == "discover":
        answer = _ask_json(DISCOVER, f"{org_block}Team: {team_name or 'onbekend'}\nWat de persoon vertelt:\n{history}")
        opps = clean_opportunities(answer.get("opportunities"))
        for opp in opps:
            if opp["evidence"] not in history:
                opp["evidence"] = ""
        n_sol = sum(len(o["solutions"]) for o in opps)
        questions = _brief_lines(answer.get("questions"))
        text = f"{len(opps)} kansen met {n_sol} oplossingen. Kies een oplossing in de matrix of de boom."
        if questions:
            text += "\nOm het scherper te maken:\n" + "\n".join("• " + q for q in questions)
        update(view, {"id": doc["id"], "goals": answer.get("goals"), "opportunities": opps, "phase": "discover", "questions": questions, "selected": "",
                      "title": doc.get("title") or answer.get("title") or "",
                      "notes": notes + [{"role": "agent", "text": text, "at": time.time()}]}, expected_revision=doc.get("updated_at"))
    elif step == "design":
        opp, sol = selection(doc)
        if not opp or not sol:
            raise ValueError("Choose a solution first")
        goal = next((g for g in doc.get("goals") or [] if g.get("name") == opp.get("goal")), {})
        answer = _ask_json(DESIGN, f"{org_block}Doel: {goal.get('name') or opp.get('goal') or '-'} (KPI: {goal.get('kpi') or '-'})\n"
                                   f"Kans: {opp['title']} (oorzaak: {opp.get('cause') or '-'})\n"
                                   f"Uitvoeringsvoorstel: {json.dumps(sol.get('execution') or {}, ensure_ascii=False)}\n"
                                   f"Gekozen oplossing: {sol['title']} [{sol['building_block']}]. Hoe: {sol.get('how') or '-'}\n"
                                   f"Eerder verteld (ook gebruiken voor de nulmeting):\n{history or '-'}\n"
                                   f"Huidig proces volgens de persoon:\n{text or history}")
        for s in answer.get("to_be") or []:
            if isinstance(s, dict):
                s.pop("reuse", None)
        answer["description"] = text
        process = clean_process(answer)
        b = process["baseline"]
        msg = "Proces zoals het nu gaat en zoals het wordt staan klaar."
        if b.get("hours_week_before") is not None:
            nl = lambda v: f"{v:g}".replace(".", ",")
            msg += f" Nu {nl(b['hours_week_before'])} uur per week."
            if b.get("hours_week_after") is not None:
                msg += f" Voorgesteld proces: {nl(b['hours_week_after'])} uur per week."
        if process["questions"]:
            msg += "\nNog nodig voor het bouwen:\n" + "\n".join("• " + q for q in process["questions"])
        else:
            msg += " Pas aan en ga door naar het bouwplan."
        update(view, {"id": doc["id"], "process": process, "phase": "design", "notes": notes + [
            {"role": "agent", "text": msg, "at": time.time()}]}, expected_revision=doc.get("updated_at"))
    elif step == "playbook":
        process = doc.get("process") or {}
        opp, sol = selection(doc)
        opp, sol = opp or {}, sol or {}
        to_be = "\n".join(f"- [{s.get('building_block')}] {s.get('step')} ({s.get('actor')}) {s.get('note') or ''}"
                          for s in process.get("to_be") or [])
        b = process.get("baseline") or {}
        freq = process.get("frequency") or {}
        data = process.get("data_sensitivity") or "onbekend"
        answer = _ask_json(PLAYBOOK, f"{org_block}Kans: {opp.get('title')}\nOplossing: {sol.get('title')} (test: {sol.get('test') or '-'})\n"
                                     f"Uitvoeringsvoorstel: {json.dumps(sol.get('execution') or {}, ensure_ascii=False)}\n"
                                     f"Team: {team_name or 'onbekend'}\nNieuw proces:\n{to_be}\n"
                                     f"Nulmeting: {b['minutes_before'] if b.get('minutes_before') is not None else '?'} minuten handwerk per keer, straks "
                                     f"{b['minutes_after'] if b.get('minutes_after') is not None else '?'}; {freq.get('count') or '?'} keer per {freq.get('per') or 'week'}\n"
                                     f"Gevoeligheid van de data: {data} ({process.get('data_note') or '-'})\n"
                                     f"Uitzonderingen en meetpunten: {json.dumps([process.get('exceptions'), process.get('metrics')], ensure_ascii=False)}\n"
                                     f"Doelen en eerder vertelde context: {json.dumps(doc.get('goals') or [], ensure_ascii=False)}\n{history}\n"
                                     f"Extra wensen: {text or 'geen'}")
        components = answer.get("components") or []
        for c in components:
            if isinstance(c, dict):
                c.pop("reuse", None)
                if c.get("type") == "task" and not _txt(c.get("schedule")):
                    c.update(include=False, schedule="")
        update(view, {"id": doc["id"], "components": components, "automation_plan": answer.get("automation_plan"), "phase": "playbook", "notes": notes + [
            {"role": "agent", "text": f"Bouwplan met {len(components)} onderdelen. Controleer en kies Droogrun.", "at": time.time()}]}, expected_revision=doc.get("updated_at"))
    else:
        raise ValueError("Unknown step")
    result = _load(doc["id"])
    if step in ("design", "playbook"):
        level = (result.get("process") or {}).get("data_sensitivity")
        def candidates(kind):
            return [r for r in catalog if r["type"] == kind and studio_design._eligible(r, level)]
        if step == "design":
            for row in result["process"]["to_be"]:
                if row["building_block"] != "human":
                    row["reuse"] = _reuse_candidates(row["step"] + " " + sol["title"], candidates(row["building_block"]))
        else:
            for c in result["playbook"]["components"]:
                c["reuse"] = (_reuse_candidates(c["name"], candidates(c["type"])) or [""])[0]
    return result


# ── HTTP ─────────────────────────────────────────────────────────────────────

def handle_get(handler, parsed) -> bool:
    path = parsed.path
    if path in ("/api/studio/backlog", "/api/studio/playbooks", "/api/studio/delivery-projects", "/api/studio/playbook", "/api/studio/media",
                "/api/studio/prompts", "/api/studio/profile"):
        from api import studio_library
        return studio_library.handle_get(handler, parsed)
    if path == "/api/studio/summary":
        from api import studio_report
        return studio_report.handle_get(handler, parsed)
    if path in ("/api/studio/roadmap", "/api/studio/roadmap/options"):
        from api import studio_roadmap
        return studio_roadmap.handle_get(handler, parsed)
    if path == "/api/studio/hours":
        from api import studio_hours
        return studio_hours.handle_get(handler, parsed)
    if path not in ("/api/studio/usecases", "/api/studio/usecase"):
        return False
    view = org_structure.request_scope(handler)
    if not view.email:
        j(handler, {"error": "Sign in first"}, status=401)
        return True
    try:
        if path == "/api/studio/usecases":
            query = parse_qs(parsed.query or "")
            if query.get("view") == ["roadmap"]:
                matrix = query.get("matrix") == ["all"]
                if "level" in query:
                    try:
                        result = studio_portfolio.projection(view, level=query["level"][0],
                                                             target=query.get("target", [""])[0], matrix=matrix)
                    except PermissionError as exc:
                        j(handler, {"error": str(exc)}, status=403)
                        return True
                else:
                    result = {"items": studio_portfolio.items_for(view, matrix=matrix)}
                j(handler, result)
                return True
            j(handler, {"usecases": list_for(view), "audiences": studio_portfolio.audiences(view), "viewer": view.to_dict(),
                        "partners": [{k: p[k] for k in ("email", "name", "role", "org")}
                                     for p in org_structure.current_partners()],
                        "teams": [{"key": k, "name": (t or {}).get("name") or k}
                                  for k, t in sorted((org_structure.load().get("teams") or {}).items())]})
            return True
        doc = _load((parse_qs(parsed.query or "").get("id") or [""])[0])
        if not _visible(view, doc):
            raise KeyError("Use case not found") from None
        j(handler, dict(doc, editable=_editable(view, doc), deletable=_deletable(view, doc)))
    except KeyError as e:
        j(handler, {"error": str(e).strip("'")}, status=404)
    return True


def handle_post(handler, parsed, body) -> bool:
    path = parsed.path
    if path in ("/api/studio/backlog", "/api/studio/backlog/order", "/api/studio/autopilot", "/api/studio/playbook",
                "/api/studio/process", "/api/studio/playbook/delete", "/api/studio/playbook/draft", "/api/studio/playbook/run", "/api/studio/playbook/estimate", "/api/studio/media",
                "/api/studio/prompts", "/api/studio/profile"):
        from api import studio_library
        return studio_library.handle_post(handler, parsed, body)
    if path == "/api/studio/roadmap":
        from api import studio_roadmap
        return studio_roadmap.handle_post(handler, parsed, body)
    if path not in ("/api/studio/usecase", "/api/studio/step", "/api/studio/delete"):
        return False
    view = org_structure.request_scope(handler)
    body = body if isinstance(body, dict) else {}
    if not view.email:
        j(handler, {"error": "Sign in first"}, status=401)
        return True
    try:
        if view.partner_read_only:
            raise PermissionError("This account can only read in Studio")
        if path == "/api/studio/usecase":
            doc = fork_matrix(view, body) if "from_matrix" in body else update(view, body)
            j(handler, dict(doc, editable=True, deletable=_deletable(view, doc)))
        elif path == "/api/studio/step":
            doc = run_step(view, body)
            j(handler, dict(doc, editable=True, deletable=_deletable(view, doc)))
        else:
            doc = _load(str(body.get("id") or ""))
            if not _deletable(view, doc):
                raise PermissionError("Only the owner can delete this use case")
            _path(doc["id"]).unlink()
            _changed()
            j(handler, {"ok": True})
    except PermissionError as e:
        j(handler, {"error": str(e)}, status=403)
    except KeyError as e:
        j(handler, {"error": str(e).strip("'")}, status=404)
    except ValueError as e:
        j(handler, {"error": str(e)}, status=400)
    except RuntimeError as e:
        j(handler, {"error": str(e)}, status=502)
    except Exception:
        logger.exception("POST %s failed", path)
        j(handler, {"error": "internal_error"}, status=500)
    return True


def for_voice_session(email: str, session_id: str) -> dict | None:
    """The caller's own use case whose live conversation is ``session_id``."""
    if not email or not session_id:
        return None
    for path in _dir().glob("uc_*.json"):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if doc.get("voice_session") == session_id and doc.get("owner") == email:
            return doc
    return None
