"""Scheduled tasks in Studio: which task belongs to which playbook or use case.

A link is kept on the Studio side (``STATE_DIR/studio/tasks/links.json``) and
never on the task: linking does not change what runs. The task id is the key;
it survives a move to another bot, so the stored bot store is only a hint.
Older playbooks name their tasks in ``links.tasks`` (an id or the exact task
name); those count as links too.

What a person sees follows the Tasks screen (api/cron_scope.py) plus their own
tasks. Someone who sees a playbook but not its task gets a count, no name.

This module reads the job files without the scheduler and never writes them.
A link, a dismissal, a repair chat or a use case exists only because a person
clicked for it.
"""
from __future__ import annotations

import logging
import sqlite3
import threading
import time
from collections import defaultdict
from functools import cached_property
from urllib.parse import parse_qs

from api import cron_bots, cron_scope, management, org_structure, studio, studio_library, studio_portfolio, studio_store, value_tracking
from api.helpers import _redact_text, j

logger = logging.getLogger(__name__)

NOT_FOUND = {"playbook": "Playbook not found", "usecase": "Use case not found"}
FAILED = ("error", "blocked_config")
MAX_ERROR = 160
MAX_ATTENTION = 20
MAX_OPTIONS = 200
MAX_DAYS = 365
# One at a time: a double click must not make two use cases or two chats.
_CREATE_LOCK = threading.Lock()


# ── Tasks ────────────────────────────────────────────────────────────────────

def _store_jobs() -> tuple[list[dict], list[dict]]:
    """``(shown, hidden)``: the jobs of all bots, and those of hidden bots apart.

    A hidden bot (profile.yaml ``visible: false``) is left out unless it is the
    active one, as in the Tasks screen.
    """
    from api import cron_notifications

    open_homes = {cron_bots._home_key(home) for _name, home in cron_notifications._cron_store_homes()}
    shown, hidden = [], []
    for store, home in cron_bots.store_homes():
        rows = shown if cron_bots._home_key(home) in open_homes else hidden
        rows.extend(dict(job, owner_profile=store) for job in cron_bots.read_store_jobs(home) if job.get("id"))
    return shown, hidden


def _seen_by(handler, identity, rows: list[dict]) -> list[dict]:
    _active, seen = cron_scope.scope_cron_rows_for_caller(handler, [], rows)
    seen = {id(row) for row in seen}
    return [row for row in rows if id(row) in seen or cron_scope.identity_owns_cron_job(identity, row)]


def visible_jobs(handler) -> list[dict]:
    """The stored jobs this person may see, each with ``owner_profile`` (its store).

    These rows hold prompts and errors: use ``task_row`` for anything that
    leaves the server.
    """
    from api.governance.enforce import _request_identity

    return _seen_by(handler, _request_identity(handler), _store_jobs()[0])


def may_act(handler, job: dict) -> bool:
    """Whether this person may change the task: its owner or a cron admin."""
    from api.governance.enforce import _request_identity
    from api.routes import _cron_admin_allowed

    return _cron_admin_allowed(handler) or cron_scope.identity_owns_cron_job(_request_identity(handler), job)


def _streak(job: dict) -> int:
    try:
        return max(0, int(job.get("failure_streak") or 0))
    except (TypeError, ValueError):
        return 0


def _is_on(job: dict) -> bool:
    return job.get("enabled") is not False and job.get("state") not in ("paused", "completed")


def task_state(job: dict) -> str:
    status = job.get("last_status")
    if not _is_on(job):
        if job.get("state") != "completed":
            return "paused" if status or job.get("last_run_at") else "ready"
        # A one-time task that failed is not "done".
        return "error" if status in FAILED else "delivery" if status == "delivery_failed" else "done"
    if status in FAILED:
        return "failing" if _streak(job) >= management.FAILING_STREAK else "error"
    if status == "delivery_failed":
        return "delivery"
    if job.get("state") == "error":
        return "unknown"  # the scheduler cannot work out a next run
    if status in ("ok", "delivery_queued"):
        return "ok"
    return "unknown" if status or job.get("last_run_at") else "new"


def _error_line(job: dict, state: str) -> str:
    text = str(job.get("last_delivery_error" if state == "delivery" else "last_error") or "")
    line = next((line.strip() for line in text.splitlines() if line.strip()), "")
    # Redact first: a cut-off secret is no longer recognised.
    return _redact_text(line, _enabled=True)[:MAX_ERROR]


def _value(job: dict) -> dict:
    raw = job.get("value")
    if isinstance(raw, dict):
        # Checking the team would read the organisation file again for every task.
        raw = {key: item for key, item in raw.items() if key != "team"}
    value = value_tracking.job_value({"value": raw}) or {}
    known = "before_minutes" in value
    return {"label": management._value_label(value), "per": value.get("per", "run"),
            "minutes": max(0, value["before_minutes"] - value["review_minutes"]) if known else None}


def task_row(job: dict, mine: bool, labels: dict | None = None) -> dict:
    """What Studio shows of a job. ``labels`` keeps bot titles within one request."""
    bot = cron_bots.job_bot(job)
    labels = {} if labels is None else labels
    if bot not in labels:
        labels[bot] = cron_bots.bot_label(bot)
    state = task_state(job)
    return {"id": str(job["id"]), "store": cron_bots.normalize_profile(job.get("owner_profile")),
            "name": str(job.get("name") or job["id"]), "bot": bot, "bot_label": labels[bot],
            "state": state, "enabled": _is_on(job), "schedule": cron_bots._schedule_text(job),
            "next_run_at": job.get("next_run_at") if _is_on(job) else None, "last_run_at": job.get("last_run_at"),
            "streak": _streak(job), "mine": mine, "error": _error_line(job, state) if mine else "",
            "value": _value(job)}


# ── Links ────────────────────────────────────────────────────────────────────

def _links_path():
    return studio_store.folder("tasks") / "links.json"


def _read_links() -> dict:
    data = studio_store.read(_links_path(), {})
    return {kind: [row for row in data.get(kind) or [] if isinstance(row, dict)] for kind in ("links", "rejected")}


def _change_links(apply) -> None:
    """Change the stored links; rows of deleted playbooks and use cases go at the same time."""
    folder = studio._dir()

    def run(data):
        # Looked up while the file is locked: another request may have just made and linked one.
        alive = {("playbook", path.stem) for path in folder.glob("playbooks/pb_*.json")}
        alive |= {("usecase", path.stem) for path in folder.glob("uc_*.json")}
        for kind in ("links", "rejected"):
            data[kind] = [row for row in data.get(kind) or [] if (row.get("kind"), row.get("target")) in alive]
        apply(data)

    studio_store.change(_links_path(), {"links": [], "rejected": []}, run)


def _is_pair(row: dict, ref: str, target: dict) -> bool:
    return (row.get("job_id"), row.get("kind"), row.get("target")) == (ref, target["kind"], target["id"])


def _targets(view) -> dict:
    """``{(kind, id): target}``: every playbook and use case this person may see.

    ``refs`` are the tasks named in the playbook itself, ``use_case`` the use
    case it was made from; neither leaves the server.
    """
    out = {}
    for book in studio_library.playbooks_for(view):
        refs = [str(ref) for ref in book["links"].get("tasks") or [] if str(ref).strip()]
        out["playbook", book["id"]] = {
            "kind": "playbook", "id": book["id"], "title": book.get("title") or "",
            "can_link": studio_library._pb_editable(view, book), "refs": refs, "use_case": book.get("use_case") or "", "book": book}
    groups = studio_portfolio.audiences(view)
    for doc in studio.visible_documents(view, groups):
        out["usecase", doc["id"]] = {
            "kind": "usecase", "id": doc["id"], "title": doc.get("title") or "",
            "can_link": studio._editable(view, doc, groups), "refs": [], "use_case": ""}
    return out


def _public(target: dict) -> dict:
    return {key: target[key] for key in ("kind", "id", "title", "can_link")}


def _key(text) -> str:
    return " ".join(str(text or "").split()).casefold()


def _resolve(targets: dict, stored: list[dict], jobs: list[dict]) -> dict:
    """``{target key: {"jobs": {job_id: {"by", "refs"}}, "missing": [ref]}}``.

    ``by`` is who made the stored link (None without one), ``refs`` the texts
    in the playbook that point at the job. ``missing`` are references to jobs
    that no longer exist. Names count only when they are exactly equal.
    """
    ids = {str(job["id"]) for job in jobs}
    names = defaultdict(list)
    for job in jobs:
        names[_key(job.get("name"))].append(str(job["id"]))
    out = {key: {"jobs": {}, "missing": []} for key in targets}
    for key, target in targets.items():
        for ref in target["refs"]:
            found = [ref] if ref in ids else names.get(_key(ref), [])
            for job_id in found:
                out[key]["jobs"].setdefault(job_id, {"by": None, "refs": []})["refs"].append(ref)
            if not found and ref not in out[key]["missing"]:
                out[key]["missing"].append(ref)
    for row in stored:
        link, job_id = out.get((row.get("kind"), row.get("target"))), str(row.get("job_id") or "")
        if link is None or not job_id:
            continue
        if job_id in ids:
            link["jobs"].setdefault(job_id, {"by": None, "refs": []})["by"] = str(row.get("by") or "")
        elif job_id not in link["missing"]:
            link["missing"].append(job_id)
    return out


def linked_job_ids(view, jobs: list[dict]) -> set[str]:
    """The ids in ``jobs`` that belong to a playbook or use case this person sees."""
    links = _resolve(_targets(view), _read_links()["links"], jobs)
    return {job_id for link in links.values() for job_id in link["jobs"]}


# ── The person behind a request ──────────────────────────────────────────────

class _Caller:
    """The signed-in person and what they may see. Each file is read once."""

    def __init__(self, handler):
        from api.governance.enforce import _request_identity

        self.handler = handler
        self.view = org_structure.request_scope(handler)
        self.identity = _request_identity(handler)
        self.labels: dict = {}

    def allowed(self, permission: str) -> bool:
        from api.governance.enforce import identity_has_permission

        return identity_has_permission(self.identity, permission)

    @cached_property
    def _stores(self):
        return _store_jobs()

    @cached_property
    def jobs(self) -> list[dict]:
        return _seen_by(self.handler, self.identity, self._stores[0])

    @cached_property
    def by_id(self) -> dict:
        return {str(job["id"]): job for job in reversed(self.jobs)}

    @cached_property
    def admin(self) -> bool:
        from api.routes import _cron_admin_allowed

        return _cron_admin_allowed(self.handler)

    @cached_property
    def targets(self) -> dict:
        return _targets(self.view)

    @cached_property
    def stored(self) -> dict:
        return _read_links()

    @cached_property
    def links(self) -> dict:
        return _resolve(self.targets, self.stored["links"], [*self._stores[0], *self._stores[1]])

    @cached_property
    def targets_of(self) -> dict:
        """``{job_id: [target]}``, playbooks first, then by title."""
        out = defaultdict(list)
        for key in sorted(self.targets, key=lambda k: (k[0], _key(self.targets[k]["title"]))):
            for job_id in self.links[key]["jobs"]:
                out[job_id].append(_public(self.targets[key]))
        return out

    def mine(self, job: dict) -> bool:
        return self.admin or cron_scope.identity_owns_cron_job(self.identity, job)

    def owns(self, job: dict) -> bool:
        """The person this task works for; a cron admin may act on it but is not that person."""
        return cron_bots.job_person_email(job) == self.view.email or cron_scope.identity_owns_cron_job(self.identity, job)

    def repair_refused(self, job: dict) -> str:
        """Why this person cannot repair the task in its chat; empty when they can."""
        from api.routes import _chat_profile_target_allowed

        # A task has one chat, of the person it works for. An admin who opened one
        # for someone else's task would take that person's chat away from the task.
        if not (self.owns(job) or (self.admin and not cron_bots.job_person_email(job))):
            return "Only the owner of this task can repair it in a chat"
        store = cron_bots.normalize_profile(job["owner_profile"])
        if not _chat_profile_target_allowed(self.handler, store):
            return f"You cannot use the bot {cron_bots.bot_label(store)}, so you cannot open a chat about this task"
        return ""

    def task(self, job: dict) -> dict:
        return task_row(job, self.mine(job), self.labels)

    def job(self, body: dict) -> dict:
        job_id, store = str(body.get("job_id") or ""), cron_bots.normalize_profile(body.get("store"))
        found = [job for job in self.jobs if str(job["id"]) == job_id]
        if not found:
            raise KeyError("Task not found")
        return next((job for job in found if job["owner_profile"] == store), found[0])

    def target(self, kind, target_id) -> dict:
        if kind not in NOT_FOUND:
            raise ValueError("Choose a playbook or a use case")
        found = self.targets.get((kind, str(target_id or "")))
        if found is None:
            raise KeyError(NOT_FOUND[kind])
        return found

    def may_unlink(self, target: dict, link: dict, job: dict | None) -> bool:
        """An editor of the target always may. The owner of the task and whoever made
        the link may too, unless the playbook itself names the task."""
        if target["can_link"]:
            return True
        return not link["refs"] and (link["by"] == self.view.email or (job is not None and self.mine(job)))


def _by_name(jobs) -> list[dict]:
    return sorted(jobs, key=lambda job: _key(job.get("name")))


# ── Views ────────────────────────────────────────────────────────────────────

def _period(qs: dict) -> tuple[int, float, float]:
    try:
        days = max(1, min(MAX_DAYS, int(qs.get("days") or 28)))
    except ValueError:
        days = 28
    end = time.time()
    return days, end - days * 86400, end


def _index(who: _Caller, qs: dict) -> dict:
    from api.profiles import get_active_profile_name

    targets, linked = {}, {}
    for key, link in who.links.items():
        target = who.targets[key]
        seen = [job_id for job_id in link["jobs"] if job_id in who.by_id]
        hidden = len(link["jobs"]) - len(seen)
        missing = link["missing"] if target["can_link"] else []
        if seen or hidden or missing:
            targets[":".join(key)] = dict(_public(target), jobs=seen, hidden=hidden, missing=missing)
            linked.update((job_id, who.by_id[job_id]) for job_id in seen)
    return {"tasks": {job_id: who.task(job) for job_id, job in linked.items()}, "targets": targets,
            "active_store": cron_bots.normalize_profile(get_active_profile_name()), "can_create": who.allowed("cron:write")}


def _jobs(who: _Caller, qs: dict) -> dict:
    may_change = who.allowed("cron:write")
    return {"tasks": [dict(who.task(job), linked=who.targets_of.get(str(job["id"]), []),
                           can_repair=may_change and not who.repair_refused(job)) for job in _by_name(who.jobs)]}


def _returns(jobs: list[dict], start: float, end: float) -> dict:
    management._collect_safely()        # a run that just finished counts within minutes
    return value_tracking.saved_for_jobs(jobs, start, end)


def _target(who: _Caller, qs: dict) -> dict:
    target = who.target(qs.get("kind"), qs.get("id"))
    link = who.links[target["kind"], target["id"]]
    ids = dict.fromkeys(link["jobs"])
    if target["kind"] == "usecase":
        for key, book in who.targets.items():
            if book["use_case"] == target["id"]:
                ids.update(dict.fromkeys(who.links[key]["jobs"]))
    jobs = _by_name(who.by_id[job_id] for job_id in ids if job_id in who.by_id)
    days, start, end = _period(qs)
    returns = _returns(jobs, start, end)
    tasks = []
    for job in jobs:
        job_id = str(job["id"])
        own_link = link["jobs"].get(job_id)
        tasks.append(dict(who.task(job), removable=own_link is not None and who.may_unlink(target, own_link, job),
                          **{"return": returns[job_id]}))
    return {"target": _public(target), "tasks": tasks, "hidden": len(ids) - len(jobs),
            "missing": link["missing"] if target["can_link"] else [],
            "total": value_tracking.total_saved(returns.values()), "days": days, "since": start}


def _overview(who: _Caller, qs: dict) -> dict:
    linked = [job for job_id, job in who.by_id.items() if job_id in who.targets_of]
    days, start, end = _period(qs)
    return {"counts": {"linked": len(linked), "unlinked": len(who.by_id) - len(linked),
                       "failing": sum(task_state(job) == "failing" for job in who.by_id.values())},
            "total": value_tracking.total_saved(_returns(linked, start, end).values()), "days": days}


def _match_input(who: _Caller) -> tuple:
    """What the matcher may compare: ``(email, jobs, playbooks, linked, excluded pairs)``.

    A person links what they may edit or act on. For a task of someone else
    that leaves the playbooks they can edit; the other pairs are excluded.
    """
    books = [target for target in who.targets.values() if target["kind"] == "playbook"]
    closed = [book["id"] for book in books if not book["can_link"]]
    excluded = {(row.get("job_id"), row.get("target")) for row in who.stored["rejected"] if row.get("kind") == "playbook"}
    jobs = []
    for job_id, job in who.by_id.items():
        if not _is_on(job) or job_id in who.targets_of or job.get("managed_by") == "scout" or job.get("scout_person"):
            continue
        if not who.mine(job):
            excluded.update((job_id, book_id) for book_id in closed)
        jobs.append(job)
    linked = {job_id for job_id in who.by_id if job_id in who.targets_of}
    return who.view.email, jobs, [book["book"] for book in books], linked, excluded


def _suggestions(who: _Caller, qs: dict) -> dict:
    from api import studio_suggest

    given = _match_input(who)
    offered = {str(job["id"]) for job in given[1]}
    found = studio_suggest.suggestions(*given)
    items = []
    for item in found["items"]:
        # The answer can come from a stored round: look again at what holds now.
        matches = [{"kind": "playbook", "id": match["id"], "title": who.targets["playbook", match["id"]]["title"],
                    "why": match["why"], "same_bot": match["same_bot"], "by": match["by"]}
                   for match in item["matches"]
                   if ("playbook", match["id"]) in who.targets and (item["job_id"], match["id"]) not in given[4]]
        if matches and item["job_id"] in offered:
            items.append({"job": who.task(who.by_id[item["job_id"]]), "matches": matches[:3]})
    return {"items": items, "ai": found["ai"]}


def _failed_at(job: dict) -> float:
    last = job.get("last_failure")
    return value_tracking._ts((last.get("at") if isinstance(last, dict) else None) or job.get("last_run_at")) or 0


def _runs_done(job: dict) -> int | None:
    repeat = job.get("repeat")
    done = repeat.get("completed") if isinstance(repeat, dict) else None
    return done if isinstance(done, int) else None


def _same_series(job: dict, mark: dict) -> bool:
    """Whether the task can still be in the failing series that was dismissed.

    A shorter streak, or more runs than the streak grew by, means it worked in
    between. The other way round proves nothing: an automatic retry and a
    refused run make the streak longer without counting as a run.
    """
    grown, runs = _streak(job) - mark["streak"], _runs_done(job)
    return grown >= 0 and (runs is None or mark.get("runs") is None or runs - mark["runs"] <= grown)


def _worked_since(marks: dict) -> set[str]:
    """The ids in ``marks`` ``{job_id: mark}`` with a good run after they were dismissed."""
    if not marks:
        return set()
    try:
        conn = value_tracking._connect()
        try:
            rows = conn.execute("SELECT job_id, MAX(finished_at) AS at FROM runs WHERE status='ok' AND finished_at > ? "
                                f"AND job_id IN ({','.join('?' * len(marks))}) GROUP BY job_id",
                                (min(mark["at"] for mark in marks.values()), *marks)).fetchall()
        finally:
            conn.close()
    except sqlite3.Error:       # without the ledger the other failing tasks still show
        logger.exception("failing tasks: the ledger could not be read")
        return set()
    return {row["job_id"] for row in rows if row["at"] > marks[row["job_id"]]["at"]}


def _use_case_of(who: _Caller, job: dict) -> str:
    return next((target["id"] for target in who.targets_of.get(str(job["id"]), []) if target["kind"] == "usecase"), "")


def _dismissed_path(who: _Caller):
    return studio_store.folder("tasks", "dismissed") / f"{studio_store.person_key(who.view.email)}.json"


def _attention(who: _Caller, qs: dict) -> dict:
    from api import cron_notifications

    dismissed = studio_store.read(_dismissed_path(who), {})
    failing = {job_id: job for job_id, job in who.by_id.items()
               if task_state(job) == "failing" and who.owns(job)
               and cron_notifications.viewer_notify_level(who.view.email, job_id) not in ("quiet", "off")}
    away = {job_id: dismissed[job_id] for job_id, job in failing.items() if job_id in dismissed and _same_series(job, dismissed[job_id])}
    back = _worked_since(away)
    jobs = sorted((job for job_id, job in failing.items() if job_id not in away or job_id in back), key=_failed_at, reverse=True)
    may_change = who.allowed("cron:write")
    return {"items": [{"job": who.task(job), "links": who.targets_of.get(str(job["id"]), []), "usecase": _use_case_of(who, job),
                       "can_repair": may_change and not who.repair_refused(job)}
                      for job in jobs[:MAX_ATTENTION]], "total": len(jobs), "can_act": may_change}


def _running_work(who: _Caller) -> list[str]:
    """What this person's switched-on tasks do: their names and the playbooks they belong to."""
    own = {job_id: job for job_id, job in who.by_id.items() if _is_on(job) and who.owns(job)}
    return [str(job.get("name") or "") for job in own.values()] + [
        who.targets[key]["title"] for key, link in who.links.items() if key[0] == "playbook" and own.keys() & link["jobs"].keys()]


def _proposals(who: _Caller, qs: dict) -> dict:
    from api import studio_proposals

    # Everything one can do with a proposal is a change, and reading them can start a search.
    if not who.allowed("cron:write"):
        raise PermissionError("You cannot change scheduled tasks")
    return studio_proposals.proposals(who.view, who.handler, _lang(qs), _running_work(who))


def _target_options(who: _Caller, qs: dict) -> dict:
    wanted = _key(qs.get("q"))
    found = sorted((target for target in who.targets.values() if wanted in _key(target["title"])),
                   key=lambda target: _key(target["title"]))
    return {"targets": [_public(target) for target in found[:MAX_OPTIONS]]}


# ── Changes ──────────────────────────────────────────────────────────────────

def _pair(who: _Caller, body: dict) -> tuple[dict, dict]:
    """The task and target of a link, when this person may connect them."""
    job, target = who.job(body), who.target(body.get("kind"), body.get("id"))
    if not target["can_link"] and not who.mine(job):
        raise PermissionError("Only the owner of this task or an editor of the playbook or use case can do this")
    return job, target


def _row(who: _Caller, job: dict, target: dict) -> dict:
    return {"job_id": str(job["id"]), "kind": target["kind"], "target": target["id"], "by": who.view.email, "at": time.time()}


def _save_link(who: _Caller, job: dict, target: dict) -> None:
    row = dict(_row(who, job, target), store=job["owner_profile"])

    def apply(data):
        data["rejected"] = [r for r in data["rejected"] if not _is_pair(r, row["job_id"], target)]
        known = next((r for r in data["links"] if _is_pair(r, row["job_id"], target)), None)
        if known:
            known["store"] = row["store"]
        else:
            data["links"].append(row)

    _change_links(apply)


def _link(who: _Caller, body: dict) -> dict:
    job, target = _pair(who, body)
    _save_link(who, job, target)
    return {"ok": True, "target": _public(target), "task": who.task(job)}


def _unlink(who: _Caller, body: dict) -> dict:
    target = who.target(body.get("kind"), body.get("id"))
    ref = str(body.get("ref") or "")
    job = who.by_id.get(ref) if ref else who.job(body)
    ref = ref or str(job["id"])
    linked = who.links[target["kind"], target["id"]]["jobs"]
    link = linked.get(ref)
    if link is None:   # the task is gone, or there is no link (any more)
        link = {"by": next((str(r.get("by") or "") for r in who.stored["links"] if _is_pair(r, ref, target)), None),
                "refs": [ref] if ref in target["refs"] else []}
    if not who.may_unlink(target, link, job):
        raise PermissionError("Only an editor of this playbook can remove this task" if link["refs"]
                              else "Only an editor, the owner of the task or the person who linked it can remove this link")
    if link["refs"]:
        # Two tasks can have the name the playbook uses. The other one stays linked, by its id.
        # A name that led to no task on the page goes away as it is, also when a task got that name since.
        others = [job_id for job_id, other in linked.items() if job_id != ref and set(other["refs"]) & set(link["refs"])] if ref in linked else []
        studio_library.drop_task_refs(who.view, target["id"], link["refs"], others)
    if link["by"] is not None:
        _change_links(lambda data: data.update(links=[r for r in data["links"] if not _is_pair(r, ref, target)]))
    return {"ok": True}


def _reject(who: _Caller, body: dict) -> dict:
    job, target = _pair(who, body)
    row = _row(who, job, target)

    def apply(data):
        if not any(_is_pair(r, row["job_id"], target) for r in data["rejected"]):
            data["rejected"].append(row)

    _change_links(apply)
    return {"ok": True}


def _restore_match(who: _Caller, body: dict) -> dict:
    job, target = _pair(who, body)
    _change_links(lambda data: data.update(rejected=[r for r in data["rejected"] if not _is_pair(r, str(job["id"]), target)]))
    return {"ok": True}


def _suggest(who: _Caller, body: dict) -> dict:
    from api import studio_suggest

    return {"ok": True, "ai": studio_suggest.start_ai(*_match_input(who))}


def _dismiss(who: _Caller, body: dict) -> dict:
    job = who.job(body)
    mark = {"streak": _streak(job), "runs": _runs_done(job), "at": time.time()}
    studio_store.change(_dismissed_path(who), {}, lambda data: data.update({str(job["id"]): mark}))
    return {"ok": True}


def _restore(who: _Caller, body: dict) -> dict:
    job_id = str(who.job(body)["id"])
    studio_store.change(_dismissed_path(who), {}, lambda data: data.pop(job_id, None))
    return {"ok": True}


REPAIR_TEXT = {
    "nl": ('De taak "{name}" mislukt steeds{times}. Zoek uit waarom dat gebeurt en leg het uit in gewone woorden. '
           "Stel daarna de kleinste oplossing voor. Verander nog niets: wacht tot ik het ermee eens ben."),
    "en": ('The task "{name}" keeps failing{times}. Find out why and explain it in plain words. '
           "Then suggest the smallest fix. Do not change anything yet: wait until I agree."),
}
TIMES = {"nl": " ({n} keer achter elkaar)", "en": " ({n} times in a row)"}
WORKOUT_TEXT = {
    "nl": {"pain": "De taak mislukt steeds{times}", "goal": "De taak loopt weer zonder fouten",
           "solution": "Zoek de oorzaak en maak de taak betrouwbaar"},
    "en": {"pain": "The task keeps failing{times}", "goal": "The task runs without errors again",
           "solution": "Find the cause and make the task reliable"},
}


def _lang(body: dict) -> str:
    return "en" if str(body.get("lang") or "").lower().startswith("en") else "nl"


def _times(job: dict, lang: str) -> str:
    return TIMES[lang].format(n=_streak(job)) if _streak(job) > 1 else ""


def _repair(who: _Caller, body: dict) -> dict:
    job, lang = who.job(body), _lang(body)
    if refused := who.repair_refused(job):
        raise PermissionError(refused)
    store = cron_bots.normalize_profile(job["owner_profile"])
    with _CREATE_LOCK:
        session_id, _created = cron_bots.ensure_job_chat(job, store, who.view.email)
    if not session_id:
        raise RuntimeError("The chat of this task could not be opened")
    text = REPAIR_TEXT[lang].format(name=job.get("name") or job["id"], times=_times(job, lang))
    return {"session_id": session_id, "profile": store, "text": text}


def _workout(who: _Caller, body: dict) -> dict:
    job, lang = who.job(body), _lang(body)
    if not who.mine(job):
        raise PermissionError("Only the owner of this task can work it out in Studio")
    with _CREATE_LOCK:
        # The first look at links and use cases happens here, so a second click
        # that had to wait finds the use case of the first one.
        use_case = _use_case_of(who, job)
        if not use_case:
            text = {key: line.format(times=_times(job, lang)) for key, line in WORKOUT_TEXT[lang].items()}
            # Without a team: the title is the name of the task, and a team shows the
            # use case to people who may not see that task.
            doc = studio.update(who.view, {
                "title": str(job.get("name") or job["id"]), "phase": "design", "selected": "o1",
                "opportunities": [{"id": "o1", "title": text["pain"], "pain": text["pain"], "goal": text["goal"],
                                   "solutions": [{"title": text["solution"], "building_block": "task"}]}],
                "goals": [{"name": text["goal"], "kpi": ""}]})
            use_case = doc["id"]
            _save_link(who, job, {"kind": "usecase", "id": use_case})
    return {"usecase": use_case}


def _propose(who: _Caller, body: dict) -> dict:
    from api import studio_proposals

    return studio_proposals.refresh(who.view, who.handler, _lang(body))


def _keep(who: _Caller, body: dict) -> dict:
    from api import studio_proposals

    return studio_proposals.keep(who.view, who.handler, body, _running_work(who))


def _drop(who: _Caller, body: dict) -> dict:
    from api import studio_proposals

    return studio_proposals.drop(who.view, body)


def _undrop(who: _Caller, body: dict) -> dict:
    from api import studio_proposals

    return studio_proposals.undrop(who.view, body)


# ── HTTP ─────────────────────────────────────────────────────────────────────

VIEWS = {"index": _index, "jobs": _jobs, "target": _target, "overview": _overview, "suggestions": _suggestions,
         "attention": _attention, "proposals": _proposals, "target_options": _target_options}
OPS = {"link": _link, "unlink": _unlink, "reject": _reject, "restore_match": _restore_match, "suggest": _suggest,
       "dismiss": _dismiss, "restore": _restore, "repair": _repair, "workout": _workout,
       "propose": _propose, "keep": _keep, "drop": _drop, "undrop": _undrop}


def _answer(handler, permission: str, act, given: dict) -> bool:
    who = _Caller(handler)
    if not who.view.email:
        j(handler, {"error": "Sign in first"}, status=401)
        return True
    if not who.allowed(permission):
        j(handler, {"error": "You cannot use scheduled tasks"}, status=403)
        return True
    try:
        if act is None:
            raise ValueError("Unknown request")
        j(handler, act(who, given))
    except PermissionError as e:
        j(handler, {"error": str(e)}, status=403)
    except KeyError as e:
        j(handler, {"error": str(e).strip("'")}, status=404)
    except ValueError as e:
        j(handler, {"error": str(e)}, status=400)
    except RuntimeError as e:
        j(handler, {"error": str(e)}, status=502)
    except Exception:
        logger.exception("studio tasks request failed")
        j(handler, {"error": "internal_error"}, status=500)
    return True


def handle_get(handler, parsed) -> bool:
    qs = {key: values[0] for key, values in parse_qs(parsed.query or "").items()}
    return _answer(handler, "cron:read", VIEWS.get(qs.get("view", "index")), qs)


def handle_post(handler, parsed, body) -> bool:
    body = body if isinstance(body, dict) else {}
    return _answer(handler, "cron:write", OPS.get(str(body.get("op") or "")), body)
