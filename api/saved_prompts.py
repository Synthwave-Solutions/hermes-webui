"""Owner-scoped saved prompts: private by default, shared on purpose.

Before this module, ``/api/prompts`` kept one JSON list per profile home
(``<profile>/webui/saved_prompts.json``) with no owner. Every user on a shared
profile saw, and could delete, everyone else's "personal" prompts.

Storage
-------
STATE_DIR/saved_prompts.json, ``{"prompts": [row, ...]}`` where a row is::

    {
      "id": "3f9a1c2b7d4e",
      "label": "Weekly summary",
      "text": "...",
      "owner_email": "alice@example.com",
      "visibility": "private" | "share_requested" | "org",
      "created_at": <epoch>, "updated_at": <epoch>,
      "share_requested_at": <epoch> | None,
      "decided_by": "admin@example.com" | None, "decided_at": <epoch> | None,
      "kind": "prompt" | "task_template",
      "schedule": "0 7 * * 1-5"            # task templates only
    }

A task template is how a scheduled task is shared: name, prompt and schedule,
never the running job. A colleague who uses it creates their own task, which
runs as them with their own connections.

Rules
-----
* A new prompt is ``private`` to its creator. Admins may create ``org``
  prompts directly.
* Everyone sees their own prompts plus ``org`` prompts. Admins get the same
  default list; a colleague's private prompts are only returned when an admin
  asks for that colleague explicitly (the colleague view).
* The owner edits and deletes their own private or requested prompts. Only
  admins edit or delete ``org`` prompts.
* Sharing: the owner asks to share (``share_requested``); an admin approves
  (``org``) or rejects (back to ``private``). The owner can withdraw a request
  or an approved share at any time (back to ``private``). With
  ``HERMES_WEBUI_PROMPT_SHARE_MODE=direct`` a share request is published at
  once instead of waiting for an admin.
* Legacy rows from the per-profile files carry no owner. They are never
  published by this module: ``legacy_rows`` exposes them to admins only, and
  scripts/migrate_private_by_default.py moves them in.

House style: functions raise ValueError (-> 400), KeyError (-> 404) and
PermissionError (-> 403); no HTTP code lives here.
"""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from pathlib import Path

PRIVATE = "private"
SHARE_REQUESTED = "share_requested"
ORG = "org"
VISIBILITIES = (PRIVATE, SHARE_REQUESTED, ORG)

MAX_TEXT = 8000
MAX_LABEL = 120
MAX_PER_OWNER = 200

_LOCK = threading.Lock()


def _store_file() -> Path:
    from api import config

    return Path(config.STATE_DIR) / "saved_prompts.json"


def share_mode() -> str:
    """``approval`` (default) or ``direct``."""
    value = os.environ.get("HERMES_WEBUI_PROMPT_SHARE_MODE", "approval").strip().lower()
    return "direct" if value == "direct" else "approval"


def _norm_email(email) -> str:
    return str(email or "").strip().lower()


def load() -> list:
    path = _store_file()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = data.get("prompts") if isinstance(data, dict) else data
    return [r for r in rows or [] if isinstance(r, dict) and r.get("id")]


def _save(rows: list) -> None:
    path = _store_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps({"prompts": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _public(row: dict, viewer: str, is_admin: bool) -> dict:
    owner = _norm_email(row.get("owner_email"))
    mine = bool(viewer) and owner == viewer
    out = dict(row)
    out["mine"] = mine
    out["editable"] = mine and row.get("visibility") != ORG or is_admin
    return out


def visible_to(viewer, is_admin: bool, colleague=None) -> list:
    """Rows for one viewer: own + org. ``colleague`` (admins only) adds that
    person's own prompts, for the admin colleague view."""
    viewer = _norm_email(viewer)
    colleague = _norm_email(colleague) if is_admin else ""
    out = []
    for row in load():
        owner = _norm_email(row.get("owner_email"))
        if row.get("visibility") == ORG or (viewer and owner == viewer) or (colleague and owner == colleague):
            out.append(_public(row, viewer, is_admin))
    out.sort(key=lambda r: (not r["mine"], -(r.get("updated_at") or r.get("created_at") or 0)))
    return out


def pending_shares() -> list:
    return [dict(r) for r in load() if r.get("visibility") == SHARE_REQUESTED]


def _find(rows: list, pid) -> dict:
    pid = str(pid or "").strip()
    if not pid:
        raise ValueError("id is required")
    for row in rows:
        if row.get("id") == pid:
            return row
    raise KeyError("Prompt not found")


def _may_edit(row: dict, actor: str, is_admin: bool) -> bool:
    if is_admin:
        return True
    return _norm_email(row.get("owner_email")) == actor and row.get("visibility") != ORG


def _clean_text(text) -> str:
    text = str(text or "").strip()
    if not text:
        raise ValueError("text is required")
    if len(text) > MAX_TEXT:
        raise ValueError(f"text too long (max {MAX_TEXT} chars)")
    return text


KINDS = ("prompt", "task_template")


def create(actor, text, label=None, *, visibility=PRIVATE, is_admin=False, kind="prompt", schedule=None) -> dict:
    actor = _norm_email(actor)
    if not actor:
        raise PermissionError("Sign in to save prompts")
    text = _clean_text(text)
    if visibility not in (PRIVATE, ORG):
        raise ValueError("visibility must be private or org")
    if kind not in KINDS:
        raise ValueError("unknown kind")
    schedule = str(schedule or "").strip()[:120]
    if kind == "task_template" and not schedule:
        raise ValueError("a task template needs a schedule")
    if visibility == ORG and not is_admin:
        visibility = PRIVATE  # non-admins share through the request flow
    now = time.time()
    row = {
        "id": uuid.uuid4().hex[:12],
        "label": (str(label or "").strip() or text[:60])[:MAX_LABEL],
        "text": text,
        "owner_email": actor,
        "visibility": visibility,
        "created_at": now,
        "updated_at": now,
        "share_requested_at": None,
        "decided_by": actor if visibility == ORG else None,
        "decided_at": now if visibility == ORG else None,
        "kind": kind,
    }
    if kind == "task_template":
        row["schedule"] = schedule
    with _LOCK:
        rows = load()
        if sum(1 for r in rows if _norm_email(r.get("owner_email")) == actor) >= MAX_PER_OWNER:
            raise ValueError(f"saved prompts limit reached (max {MAX_PER_OWNER})")
        rows.append(row)
        _save(rows)
    return _public(row, actor, is_admin)


def update(actor, pid, *, text=None, label=None, is_admin=False) -> dict:
    actor = _norm_email(actor)
    with _LOCK:
        rows = load()
        row = _find(rows, pid)
        if not _may_edit(row, actor, is_admin):
            raise PermissionError("Only the owner or an admin can change this prompt")
        if text is not None:
            row["text"] = _clean_text(text)
        if label is not None:
            row["label"] = (str(label).strip() or row["text"][:60])[:MAX_LABEL]
        row["updated_at"] = time.time()
        _save(rows)
    return _public(row, actor, is_admin)


def delete(actor, pid, *, is_admin=False) -> None:
    actor = _norm_email(actor)
    with _LOCK:
        rows = load()
        row = _find(rows, pid)
        if not _may_edit(row, actor, is_admin):
            raise PermissionError("Only the owner or an admin can remove this prompt")
        rows.remove(row)
        _save(rows)


def request_share(actor, pid, *, is_admin=False) -> dict:
    """Owner asks to publish. Admins and ``direct`` mode publish at once."""
    actor = _norm_email(actor)
    with _LOCK:
        rows = load()
        row = _find(rows, pid)
        if _norm_email(row.get("owner_email")) != actor:
            raise PermissionError("Only the owner can share this prompt")
        now = time.time()
        if is_admin or share_mode() == "direct":
            row.update(visibility=ORG, decided_by=actor, decided_at=now)
        elif row.get("visibility") == PRIVATE:
            row.update(visibility=SHARE_REQUESTED, share_requested_at=now)
        row["updated_at"] = now
        _save(rows)
    return _public(row, actor, is_admin)


def withdraw(actor, pid, *, is_admin=False) -> dict:
    """Owner takes a request or a published prompt back to private."""
    actor = _norm_email(actor)
    with _LOCK:
        rows = load()
        row = _find(rows, pid)
        if _norm_email(row.get("owner_email")) != actor:
            raise PermissionError("Only the owner can withdraw this prompt")
        row.update(visibility=PRIVATE, share_requested_at=None, decided_by=None, decided_at=None,
                   updated_at=time.time())
        _save(rows)
    return _public(row, actor, is_admin)


def decide(admin, pid, decision) -> dict:
    """Admin approves (``org``) or rejects (back to ``private``) a request."""
    admin = _norm_email(admin)
    if decision not in ("approve", "reject"):
        raise ValueError("decision must be approve or reject")
    with _LOCK:
        rows = load()
        row = _find(rows, pid)
        if row.get("visibility") != SHARE_REQUESTED:
            raise ValueError("This prompt has no open share request")
        now = time.time()
        row.update(visibility=ORG if decision == "approve" else PRIVATE, decided_by=admin, decided_at=now,
                   share_requested_at=None, updated_at=now)
        _save(rows)
    return dict(row)


def legacy_rows(profile_files) -> list:
    """Rows from the old per-profile files, for admins only (read-only)."""
    out = []
    for path in profile_files:
        try:
            rows = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for row in rows if isinstance(rows, list) else []:
            if isinstance(row, dict) and row.get("id"):
                out.append(dict(row, legacy=True, legacy_file=str(path), mine=False, editable=False,
                                visibility=PRIVATE, owner_email=None))
    return out
