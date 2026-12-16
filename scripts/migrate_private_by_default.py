#!/usr/bin/env python3
"""Migrate an install to "private by default, share on purpose".

Dry run by default: prints (or writes with --report) what would change and
touches nothing. --apply performs the changes; every file it rewrites is
copied to <file>.bak-private-default first.

Skills (every <home>/skills and <home>/profiles/*/skills):
  * skill with .access.json                -> unchanged
  * legacy registry row (skill_ownership)  -> .access.json (pending: private,
                                              approved: org, content visible)
  * bundled skill (.bundled_manifest)      -> unchanged, stays global
  * anything else                          -> proposed org + use_only, owner
                                              --admin (it was global before, so
                                              nobody loses a skill they use).
  A --decisions JSON file overrides per skill:
    {"<profile>:<category/name>": {"owner": "a@x", "visibility": "private",
                                   "content": "visible"}}
  The report flags skills that look personal so the operator can decide.

Saved prompts:
  * old per-profile <home>[/profiles/*]/webui/saved_prompts.json rows have no
    owner. The owner is recovered from the chat where the exact text was sent
    as a user message; otherwise the prompt becomes private to --admin.
    Never published. Rows move into STATE_DIR/saved_prompts.json.
  * studio library prompts (STATE_DIR/studio/prompts.json) with scope org
    whose owner is not an admin move back to that owner's private prompts.

Scheduled tasks (cron/jobs.json in the root and every profile):
  * a job without owner_email gets the owner of the WebUI chat it was created
    from (origin.chat_id), when known. Jobs that stay without an owner are
    listed: they keep the profile visibility rule.

Usage:
  migrate_private_by_default.py --home ~/.hermes --admin admin@example.com [--state DIR]
      [--decisions decisions.json] [--report report.md] [--apply]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
import uuid
from pathlib import Path

ACCESS_FILE = ".access.json"
PERSONAL_HINTS = ("family", "familie", "private", "prive", "persoonlijk", "personal", "home", "thuis")


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write_json(path: Path, data, apply: bool, backups: list) -> None:
    if not apply:
        return
    if path.exists():
        bak = path.with_name(path.name + ".bak-private-default")
        if not bak.exists():
            shutil.copy2(path, bak)
            backups.append(str(bak))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".migrate.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _homes(home: Path) -> list:
    out = [("default", home)]
    profiles = home / "profiles"
    if profiles.is_dir():
        out += [(p.name, p) for p in sorted(profiles.iterdir()) if p.is_dir()]
    return out


def _bundled(skills_root: Path) -> set:
    try:
        text = (skills_root / ".bundled_manifest").read_text(encoding="utf-8")
    except OSError:
        return set()
    return {line.split(":", 1)[0].strip() for line in text.splitlines() if line.strip()}


def _skill_key(skill_dir: Path, root: Path) -> str:
    parts = skill_dir.relative_to(root).parts
    return f"{parts[0]}/{parts[-1]}" if len(parts) >= 2 else parts[-1]


def _looks_personal(key: str, skill_md: Path) -> bool:
    low = key.lower()
    if any(h in low.split("/")[0] or h in low for h in PERSONAL_HINTS):
        return True
    try:
        head = skill_md.read_text(encoding="utf-8")[:200]
    except OSError:
        return False
    return not head.lstrip().startswith("---")  # no frontmatter: raw request text


def migrate_skills(home: Path, state: Path, admin: str, decisions: dict, apply: bool, backups: list) -> list:
    registry = _read_json(state / "skill_ownership.json", {})
    rows = []
    for profile, phome in _homes(home):
        root = phome / "skills"
        if not root.is_dir():
            continue
        bundled = _bundled(root)
        for skill_md in sorted(root.rglob("SKILL.md")):
            skill_dir = skill_md.parent
            if any(part.startswith(".") for part in skill_dir.relative_to(root).parts):
                continue
            key = _skill_key(skill_dir, root)
            current = _read_json(skill_dir / ACCESS_FILE, None)
            row = {"profile": profile, "key": key, "owner": None, "current": "", "proposed": "",
                   "content": "", "note": ""}
            decision = decisions.get(f"{profile}:{key}") or decisions.get(key)
            if current is not None and not decision:
                row.update(owner=current.get("owner_email"), current=current.get("visibility"),
                           proposed=current.get("visibility"), content=current.get("content"), note="already migrated")
                rows.append(row)
                continue
            legacy = registry.get(key) if isinstance(registry, dict) else None
            if decision:
                entry = {"owner_email": str(decision.get("owner") or admin).lower(),
                         "visibility": decision.get("visibility") or "private",
                         "content": decision.get("content") or "visible"}
                row["note"] = "decision file"
                row["current"] = ((current or {}).get("visibility") or (legacy or {}).get("status")
                                  or "global (no owner)")
            elif isinstance(legacy, dict):
                approved = legacy.get("status") == "approved"
                entry = {"owner_email": str(legacy.get("owner_email") or admin).lower(),
                         "visibility": "org" if approved else "private", "content": "visible"}
                row["current"] = "org (approved)" if approved else "owner only (pending)"
                row["note"] = "from legacy registry"
            elif skill_dir.name in bundled:
                row.update(current="global", proposed="global", content="visible", note="bundled, unchanged")
                rows.append(row)
                continue
            else:
                entry = {"owner_email": admin, "visibility": "org", "content": "use_only"}
                row["current"] = "global (no owner)"
                row["note"] = "CHECK: looks personal" if _looks_personal(key, skill_md) else "was global"
            now = time.time()
            entry.update(version=1, created_at=now, updated_at=now, share_requested_at=None,
                         decided_by=admin if entry["visibility"] == "org" else None,
                         decided_at=now if entry["visibility"] == "org" else None)
            row.update(owner=entry["owner_email"], proposed=entry["visibility"], content=entry["content"])
            rows.append(row)
            if apply:
                tmp = skill_dir / (ACCESS_FILE + ".tmp")
                try:
                    tmp.write_text(json.dumps(entry, ensure_ascii=False, indent=2), encoding="utf-8")
                    tmp.replace(skill_dir / ACCESS_FILE)
                except PermissionError:
                    # Locked (read-only) skill dir: leave it as it was (global, no owner) and report it.
                    row.update(owner=None, proposed=row["current"], content="",
                               note="SKIPPED: read-only skill dir, unchanged")
    if apply and isinstance(registry, dict) and registry:
        _write_json(state / "skill_ownership.json", {}, apply, backups)
    return rows


def _session_owners_by_text(state: Path) -> dict:
    """{user message text: {owner emails}} from WebUI session files."""
    found: dict = {}
    sessions = state / "sessions"
    if not sessions.is_dir():
        return found
    for f in sessions.glob("*.json"):
        if f.name.startswith("_"):
            continue
        data = _read_json(f, None)
        if not isinstance(data, dict):
            continue
        owner = str(data.get("owner_email") or "").strip().lower()
        if not owner:
            continue
        for msg in data.get("messages") or []:
            if isinstance(msg, dict) and msg.get("role") == "user" and isinstance(msg.get("content"), str):
                found.setdefault(msg["content"].strip(), set()).add(owner)
    return found


def migrate_prompts(home: Path, state: Path, admin: str, admins: set, apply: bool, backups: list) -> list:
    store_path = state / "saved_prompts.json"
    store = _read_json(store_path, {"prompts": []})
    rows_out = list(store.get("prompts") or []) if isinstance(store, dict) else []
    by_text = _session_owners_by_text(state)
    report = []
    changed_files = []
    for profile, phome in _homes(home):
        legacy_path = phome / "webui" / "saved_prompts.json"
        legacy = _read_json(legacy_path, None)
        if not isinstance(legacy, list) or not legacy:
            continue
        for row in legacy:
            if not isinstance(row, dict) or not row.get("text"):
                continue
            owners = by_text.get(str(row["text"]).strip(), set())
            owner = next(iter(owners)) if len(owners) == 1 else admin
            how = "owner from chat" if len(owners) == 1 else ("several owners, admin decides" if owners else "owner unknown, admin decides")
            now = time.time()
            rows_out.append({"id": str(row.get("id") or uuid.uuid4().hex[:12]), "label": row.get("label") or row["text"][:60],
                             "text": row["text"], "owner_email": owner, "visibility": "private",
                             "created_at": row.get("created_at") or now, "updated_at": now,
                             "share_requested_at": None, "decided_by": None, "decided_at": None, "kind": "prompt"})
            report.append({"source": f"{profile} saved prompts", "id": row.get("id"), "owner": owner,
                           "proposed": "private", "note": how})
        changed_files.append(legacy_path)
    lib_path = state / "studio" / "prompts.json"
    lib = _read_json(lib_path, None)
    if isinstance(lib, dict) and isinstance(lib.get("prompts"), list):
        keep = []
        for row in lib["prompts"]:
            owner = str((row or {}).get("owner") or "").strip().lower()
            if isinstance(row, dict) and row.get("scope") == "org" and owner and owner not in admins:
                now = time.time()
                rows_out.append({"id": "lib-" + str(row.get("id")), "label": row.get("label") or "",
                                 "text": row.get("text") or "", "owner_email": owner, "visibility": "private",
                                 "created_at": row.get("created_at") or now, "updated_at": now,
                                 "share_requested_at": None, "decided_by": None, "decided_at": None, "kind": "prompt"})
                report.append({"source": "studio library (org)", "id": row.get("id"), "owner": owner,
                               "proposed": "private", "note": "published by a non-admin, back to private"})
            else:
                keep.append(row)
        if len(keep) != len(lib["prompts"]):
            _write_json(lib_path, dict(lib, prompts=keep), apply, backups)
    if report:
        _write_json(store_path, {"prompts": rows_out}, apply, backups)
        for path in changed_files:
            _write_json(path, [], apply, backups)
    return report


def migrate_tasks(home: Path, state: Path, apply: bool, backups: list) -> list:
    report = []
    for profile, phome in _homes(home):
        jobs_path = phome / "cron" / "jobs.json"
        data = _read_json(jobs_path, None)
        if data is None:
            continue
        jobs = data.get("jobs", data) if isinstance(data, dict) else data
        rows = list(jobs.values()) if isinstance(jobs, dict) else list(jobs or [])
        changed = False
        for job in rows:
            if not isinstance(job, dict) or str(job.get("owner_email") or "").strip():
                continue
            origin = job.get("origin") if isinstance(job.get("origin"), dict) else {}
            owner = str(origin.get("user_id") or "").strip().lower()
            if not owner and origin.get("chat_id"):
                session = _read_json(state / "sessions" / f"{origin['chat_id']}.json", {})
                owner = str((session or {}).get("owner_email") or "").strip().lower()
            if owner:
                job["owner_email"] = owner
                changed = True
                report.append({"profile": profile, "id": job.get("id"), "name": job.get("name"), "owner": owner,
                               "note": "owner set from creating chat"})
            else:
                report.append({"profile": profile, "id": job.get("id"), "name": job.get("name"), "owner": None,
                               "note": "no owner found: stays on the profile visibility rule"})
        if changed:
            _write_json(jobs_path, data, apply, backups)
    return report


def render(skills, prompts, tasks, apply: bool) -> str:
    lines = [f"# Private by default migration ({'APPLIED' if apply else 'DRY RUN'})", ""]
    lines += ["## Skills", "", "| profile | skill | owner | now | proposed | content | note |", "|---|---|---|---|---|---|---|"]
    lines += [f"| {r['profile']} | {r['key']} | {r['owner'] or ''} | {r['current']} | {r['proposed']} | {r['content']} | {r['note']} |"
              for r in skills]
    lines += ["", "## Saved prompts", "", "| source | id | owner | proposed | note |", "|---|---|---|---|---|"]
    lines += [f"| {r['source']} | {r['id']} | {r['owner']} | {r['proposed']} | {r['note']} |" for r in prompts]
    lines += ["", "## Scheduled tasks", "", "| profile | id | name | owner | note |", "|---|---|---|---|---|"]
    lines += [f"| {r['profile']} | {r['id']} | {r['name'] or ''} | {r['owner'] or ''} | {r['note']} |" for r in tasks]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--home", required=True, type=Path, help="HERMES_HOME of the install")
    ap.add_argument("--state", type=Path, help="WebUI STATE_DIR (default <home>/webui)")
    ap.add_argument("--admin", required=True, help="admin email that owns ownerless items")
    ap.add_argument("--admins", default="", help="comma separated admin emails (default: --admin)")
    ap.add_argument("--decisions", type=Path, help="JSON file with per-skill decisions")
    ap.add_argument("--report", type=Path, help="write the markdown report here")
    ap.add_argument("--apply", action="store_true", help="perform the changes (default: dry run)")
    args = ap.parse_args(argv)
    home = args.home.expanduser()
    state = (args.state or home / "webui").expanduser()
    admin = args.admin.strip().lower()
    admins = {a.strip().lower() for a in (args.admins or admin).split(",") if a.strip()} | {admin}
    decisions = _read_json(args.decisions, {}) if args.decisions else {}
    backups: list = []
    skills = migrate_skills(home, state, admin, decisions, args.apply, backups)
    prompts = migrate_prompts(home, state, admin, admins, args.apply, backups)
    tasks = migrate_tasks(home, state, args.apply, backups)
    text = render(skills, prompts, tasks, args.apply)
    if backups:
        text += "\nBackups:\n" + "\n".join(f"- {b}" for b in backups) + "\n"
    if args.report:
        args.report.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
