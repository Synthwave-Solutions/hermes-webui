"""Ownership and sharing of user-added skills: private by default.

Every user-made skill directory carries ``.access.json`` next to SKILL.md (see
docs/skill-access-contract.md). The agent reads the same file, so a private
skill stays private in its own skill index, over every channel and for admins.

    {"version": 1, "owner_email": "alice@example.com",
     "visibility": "private" | "share_requested" | "org",
     "content": "visible" | "use_only", ...}

* A skill saved by anyone (admins too) is ``private`` to its creator.
* The owner asks to share (``share_requested``); an admin approves (``org``)
  or rejects (back to ``private``; the skill is never deleted). The owner can
  withdraw. Admins may publish their own skills at once.
* ``content == "use_only"`` lets colleagues use an org skill without reading
  its instructions. Default for org skills published by an admin.
* A skill directory WITHOUT ``.access.json`` in a local skills root is not
  global by default: bundled skills (``.bundled_manifest``) are, anything else
  is visible to admins only (``HERMES_WEBUI_UNREGISTERED_SKILLS=global``
  restores the old rule). Before, an admin's personal skill and any skill the
  agent wrote itself had no entry and were therefore visible to everyone.

The old STATE_DIR/skill_ownership.json registry is still read as a fallback
for skills that have no ``.access.json`` yet (``pending`` -> private,
``approved`` -> org); scripts/migrate_private_by_default.py converts it.

The key-based API (``category/name`` in the ACTIVE profile's skills dir) is
kept for the approvals queue and routes; ``entry_for_dir`` takes a path.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from pathlib import Path

logger = logging.getLogger(__name__)

ACCESS_FILE = ".access.json"

PRIVATE = "private"
SHARE_REQUESTED = "share_requested"
ORG = "org"
VISIBILITIES = (PRIVATE, SHARE_REQUESTED, ORG)
CONTENT_VISIBLE = "visible"
CONTENT_USE_ONLY = "use_only"

# Approval-queue vocabulary (api/approvals.py): only an open share request is
# "pending"; an org skill is "approved". A private skill is in no queue at all.
STATUS_PENDING = "pending"
STATUS_APPROVED = "approved"

_LOCK = threading.RLock()


# ── paths and keys ────────────────────────────────────────────────────────────

def _registry_file() -> Path:
    from api import config

    return Path(config.STATE_DIR) / "skill_ownership.json"


def _active_skills_dir() -> Path:
    from api import routes  # late import: routes imports this module

    return routes._active_skills_dir()


def skill_key(name, category=None) -> str:
    """``category/name`` for categorized skills, else ``name`` (directory names)."""
    name = str(name or "").strip()
    category = str(category or "").strip()
    return f"{category}/{name}" if category else name


def _dir_for_key(key) -> Path | None:
    key = str(key or "").strip()
    if not key or ".." in key.split("/") or key.startswith("/"):
        return None
    root = _active_skills_dir()
    path = root / key
    try:
        path.resolve().relative_to(root.resolve())
    except (OSError, ValueError):
        return None
    return path


def key_for_dir(skill_dir, skills_root) -> str | None:
    try:
        rel = Path(skill_dir).resolve().relative_to(Path(skills_root).resolve())
    except (OSError, ValueError):
        return None
    parts = rel.parts
    if not parts:
        return None
    return skill_key(parts[-1], parts[0] if len(parts) >= 2 else None)


# ── sidecar io ───────────────────────────────────────────────────────────────

def _norm_email(email) -> str:
    return str(email or "").strip().lower()


def _normalize(raw: dict) -> dict:
    entry = dict(raw)
    entry["owner_email"] = _norm_email(raw.get("owner_email")) or None
    visibility = str(raw.get("visibility") or "").strip().lower()
    if visibility not in VISIBILITIES:
        # legacy registry rows: pending meant owner-only, approved meant global
        visibility = ORG if str(raw.get("status") or "") == STATUS_APPROVED else PRIVATE
    entry["visibility"] = visibility
    content = str(raw.get("content") or "").strip().lower()
    entry["content"] = content if content in (CONTENT_VISIBLE, CONTENT_USE_ONLY) else CONTENT_VISIBLE
    entry["status"] = (STATUS_APPROVED if visibility == ORG
                       else STATUS_PENDING if visibility == SHARE_REQUESTED else PRIVATE)
    return entry


def read_access(skill_dir) -> dict | None:
    """The normalized ``.access.json`` of a skill directory, or None."""
    try:
        raw = json.loads((Path(skill_dir) / ACCESS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return _normalize(raw) if isinstance(raw, dict) else None


def write_access(skill_dir, entry: dict) -> dict:
    path = Path(skill_dir) / ACCESS_FILE
    data = {k: v for k, v in _normalize(entry).items() if k != "status"}
    data["version"] = 1
    data["updated_at"] = time.time()
    tmp = path.with_name(ACCESS_FILE + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return _normalize(data)


def load() -> dict:
    """The legacy registry {key: entry} (fallback only). {} on any failure."""
    try:
        data = json.loads(_registry_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items() if isinstance(v, dict)} if isinstance(data, dict) else {}


def save(registry: dict) -> None:
    path = _registry_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(registry, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def entry_for_dir(skill_dir, skills_root=None) -> dict | None:
    """Sidecar first, then the legacy registry row for the same key."""
    entry = read_access(skill_dir)
    if entry is not None:
        return entry
    key = key_for_dir(skill_dir, skills_root if skills_root is not None else _active_skills_dir())
    raw = load().get(key) if key else None
    return _normalize(raw) if isinstance(raw, dict) else None


def get(key) -> dict | None:
    path = _dir_for_key(key)
    if path is None:
        return None
    entry = read_access(path)
    if entry is not None:
        return entry
    raw = load().get(str(key))
    return _normalize(raw) if isinstance(raw, dict) else None


def owner_of(key) -> str | None:
    return (get(key) or {}).get("owner_email") or None


def _drop_legacy(key) -> None:
    registry = load()
    if str(key) in registry:
        del registry[str(key)]
        save(registry)


def _update(key, **changes) -> dict | None:
    path = _dir_for_key(key)
    if path is None or not path.is_dir():
        return None
    with _LOCK:
        entry = get(key)
        if entry is None:
            return None
        entry.update(changes)
        out = write_access(path, entry)
        _drop_legacy(key)
        return out


# ── lifecycle ────────────────────────────────────────────────────────────────

def register_skill(key, owner_email) -> dict:
    """Mark ``key`` as a private skill of ``owner_email``. Idempotent: an
    existing entry keeps its owner and visibility (a legacy registry row is
    moved into the sidecar)."""
    key = str(key or "").strip()
    owner = _norm_email(owner_email)
    if not key:
        raise ValueError("skill key required")
    if not owner:
        raise ValueError("owner_email required")
    path = _dir_for_key(key)
    with _LOCK:
        existing = get(key)
        if existing is not None:
            if path is not None and path.is_dir() and read_access(path) is None:
                existing = write_access(path, existing)
                _drop_legacy(key)
            return existing
        if path is None or not path.is_dir():
            raise ValueError("skill directory not found")
        now = time.time()
        return write_access(path, {"owner_email": owner, "visibility": PRIVATE, "content": CONTENT_VISIBLE,
                                   "created_at": now, "share_requested_at": None,
                                   "decided_by": None, "decided_at": None})


def request_share(key, actor, *, is_admin=False) -> dict:
    """Owner asks to publish. An admin publishes their own skill at once,
    with content ``use_only`` (colleagues use it, they cannot read it)."""
    entry = get(key)
    if entry is None:
        raise KeyError("Skill not found")
    if entry.get("owner_email") != _norm_email(actor):
        raise PermissionError("Only the owner can share this skill")
    now = time.time()
    if is_admin:
        return _update(key, visibility=ORG, content=CONTENT_USE_ONLY, decided_by=_norm_email(actor),
                       decided_at=now, share_requested_at=None)
    if entry["visibility"] == ORG:
        return entry
    return _update(key, visibility=SHARE_REQUESTED, share_requested_at=now)


def withdraw(key, actor) -> dict:
    entry = get(key)
    if entry is None:
        raise KeyError("Skill not found")
    if entry.get("owner_email") != _norm_email(actor):
        raise PermissionError("Only the owner can withdraw this skill")
    return _update(key, visibility=PRIVATE, share_requested_at=None, decided_by=None, decided_at=None)


def set_status(key, status, decided_by=None) -> bool:
    """Approval-queue hook: ``approved`` publishes (org), ``pending`` opens a
    share request, ``private`` withdraws. False when the skill is unknown."""
    if status not in (STATUS_PENDING, STATUS_APPROVED, PRIVATE):
        raise ValueError(f"invalid skill ownership status: {status!r}")
    now = time.time()
    if status == STATUS_APPROVED:
        changes = dict(visibility=ORG, decided_by=_norm_email(decided_by) or None, decided_at=now,
                       share_requested_at=None)
    elif status == STATUS_PENDING:
        changes = dict(visibility=SHARE_REQUESTED, share_requested_at=now)
    else:
        changes = dict(visibility=PRIVATE, decided_by=_norm_email(decided_by) or None, decided_at=now,
                       share_requested_at=None)
    return _update(key, **changes) is not None


def reject(key, decided_by=None) -> bool:
    """A rejected share request goes back to private. The skill stays."""
    return set_status(key, PRIVATE, decided_by)


def set_content(key, content) -> dict | None:
    if content not in (CONTENT_VISIBLE, CONTENT_USE_ONLY):
        raise ValueError("content must be visible or use_only")
    return _update(key, content=content)


def remove(key) -> bool:
    """Forget the ownership of ``key`` (after the skill itself was deleted)."""
    removed = False
    path = _dir_for_key(key)
    with _LOCK:
        if path is not None and (path / ACCESS_FILE).exists():
            (path / ACCESS_FILE).unlink()
            removed = True
        registry = load()
        if str(key or "") in registry:
            del registry[str(key)]
            save(registry)
            removed = True
    return removed


def list_entries() -> list:
    """(key, entry) for every owned skill in the active profile (sidecars, then
    legacy registry rows that have no sidecar yet)."""
    out = []
    root = _active_skills_dir()
    seen = set()
    if root.is_dir():
        for access in sorted(root.rglob(ACCESS_FILE)):
            key = key_for_dir(access.parent, root)
            entry = read_access(access.parent)
            if key and entry:
                seen.add(key)
                out.append((key, entry))
    for key, raw in load().items():
        if key not in seen:
            out.append((key, _normalize(raw)))
    return out


def list_pending() -> list:
    """Open share requests in the active profile, oldest first."""
    rows = []
    root = _active_skills_dir()
    seen = set()
    if root.is_dir():
        for access in root.rglob(ACCESS_FILE):
            key = key_for_dir(access.parent, root)
            entry = read_access(access.parent)
            if key and entry and entry["visibility"] == SHARE_REQUESTED:
                seen.add(key)
                rows.append({"key": key, "owner_email": entry["owner_email"],
                             "added_at": entry.get("share_requested_at") or entry.get("created_at"),
                             "status": STATUS_PENDING})
    rows.sort(key=lambda r: (r["added_at"] is None, r["added_at"] or 0, r["key"]))
    return rows


# ── visibility rules ─────────────────────────────────────────────────────────

def unregistered_policy() -> str:
    """``admin`` (default): a local skill without ``.access.json`` that is not
    bundled is visible to admins only. ``global``: the old rule."""
    value = os.environ.get("HERMES_WEBUI_UNREGISTERED_SKILLS", "admin").strip().lower()
    return "global" if value == "global" else "admin"


def bundled_names(skills_root) -> set:
    """Skill names synced from the agent's bundled set (``.bundled_manifest``,
    lines ``name`` or ``name:hash``)."""
    try:
        text = (Path(skills_root) / ".bundled_manifest").read_text(encoding="utf-8")
    except OSError:
        return set()
    return {line.split(":", 1)[0].strip() for line in text.splitlines() if line.strip()}


def may_list(entry, viewer, is_admin, *, bundled=False, colleagues=()) -> bool:
    """Whether a skill appears for ``viewer``.

    Admins see their own, org and unregistered skills; a colleague's private
    skill only for colleagues the admin switched on (``*`` = everyone).
    """
    viewer = _norm_email(viewer)
    if entry is None:
        return bundled or is_admin or unregistered_policy() == "global"
    if entry["visibility"] == ORG:
        return True
    owner = entry.get("owner_email")
    if owner and owner == viewer:
        return True
    if is_admin:
        wanted = {_norm_email(c) for c in colleagues}
        return "*" in wanted or not owner or owner in wanted
    return False


def may_read(entry, viewer, is_admin) -> bool:
    """Whether ``viewer`` may read the instructions, not just use the skill."""
    if entry is None or is_admin:
        return True
    if entry.get("owner_email") and entry["owner_email"] == _norm_email(viewer):
        return True
    return entry["content"] != CONTENT_USE_ONLY


def entry_visible_to_scope(entry, owner_scope) -> bool:
    """Compatibility wrapper for callers that only know the owner scope
    (``'all'`` for admins, else the viewer email). Callers that need the
    unregistered rule use may_list with the bundled flag."""
    if entry is None or owner_scope == "all":
        return True
    if not isinstance(entry.get("visibility"), str) or entry.get("visibility") not in VISIBILITIES:
        entry = _normalize(entry)
    return may_list(entry, owner_scope, False)
