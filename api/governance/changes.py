"""Private governance desk. The chat parser has no write or confirmation operation."""

from __future__ import annotations

import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import closing
from copy import deepcopy

from . import loader
from .action_rules import decision, local_tool, parse_rules
from .models import GovernanceSubject, _norm_email
from .resolver import resolve_effective_access

TTL = 600


class Refused(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def _db():
    folder = loader.resolve_policy_path().parent / ".governance-changes"
    folder.mkdir(mode=0o700, exist_ok=True)
    path = folder / "changes.sqlite3"
    conn = sqlite3.connect(path, timeout=5, isolation_level=None)
    os.chmod(path, 0o600)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS changes (
        id TEXT PRIMARY KEY, actor TEXT, target TEXT, channel TEXT, created INTEGER,
        base TEXT, before_json TEXT, after_json TEXT, state TEXT, revision TEXT,
        reviewer TEXT, dual INTEGER)""")
    return conn


def _access(policy, email):
    return resolve_effective_access(policy, GovernanceSubject(email=email))


def _entry(raw, target):
    keys = [k for k in raw["users"] if _norm_email(k) == target]
    if len(keys) != 1:
        raise Refused(422, "Kies één bekende gebruiker.")
    return keys[0]


def _snapshot(access):
    values = access.grants.to_mapping()
    values["deny"] = access.deny.to_mapping()
    values["rules"] = list(access.action_rules)
    return values


def _diff(old, new, prefix=""):
    result = []
    for k in sorted(set(old) | set(new)):
        left, right = old.get(k), new.get(k)
        label = prefix + k
        if left == right:
            continue
        if isinstance(left, dict) or isinstance(right, dict):
            result.extend(_diff(left or {}, right or {}, label + "."))
        else:
            result.append({"field": label, "before": left, "after": right})
    return result


def _prepare_entry(before, data, access):
    kind, value = data.get("kind"), data.get("value")
    after = deepcopy(before)
    dual = False
    if kind == "mode" and value in ("whitelist", "role_blacklist"):
        after["access_mode"] = value
        dual = value == "role_blacklist" and access.access_mode != "blacklist"
        if access.access_level == "admin":
            raise Refused(403, "Beheeraccounts vereisen afzonderlijk beheer.")
    elif kind == "approval" and value in ("automatic", "manual"):
        prompt = data.get("prompt", "")
        if not isinstance(prompt, str) or (value == "automatic" and not prompt.strip()):
            raise Refused(422, "Beschrijf eerst de regels voor toegangsaanvragen.")
        after["approval"] = {"mode": value, "prompt": prompt.strip()}
        previous = before.get("approval", {}).get("allowed_skills", [])
        after["approval"]["allowed_skills"] = data.get("skills", previous)
        dual = value == "automatic"
    elif kind == "rule" and value in ("inherit", "ask", "deny", "grant"):
        server, tool = data.get("server"), data.get("tool")
        rule = {
            "server": server,
            "tool": tool,
            "effect": "deny" if value == "inherit" else value,
        }
        if value == "grant":
            if access.access_mode != "whitelist":
                raise Refused(
                    422,
                    "Een extra toekenning vereist Whitelist. Controleer eerst bestaande toegang.",
                )
            if data.get("project") or data.get("bot"):
                rule.update(project=data.get("project"), bot=data.get("bot"))
                _validate_scope(rule, access.subject.email)
            until = data.get("until")
            if until is not None:
                if type(until) is not int or until <= time.time():
                    raise Refused(422, "Kies een eindtijd in de toekomst.")
                rule["until"] = until
        parse_rules([rule])
        existing = [
            r for r in access.action_rules if (r["server"], r["tool"]) == (server, tool)
        ]
        rules = [r for r in access.action_rules if r not in existing]
        if value != "inherit":
            rules.append(rule)
        if rules:
            after["action_rules"] = rules
        else:
            after.pop("action_rules", None)
        dual = bool(
            existing and existing[0]["effect"] in ("deny", "ask") and value != "deny"
        )
        if value == "grant":
            dual = dual or "until" not in rule
            if decision(access, server, tool)[0] == "allow" and not existing:
                raise Refused(
                    422,
                    "Deze actie is al toegestaan. Een eindtijd beperkt bestaand recht niet.",
                )
    else:
        raise Refused(422, "Kies een ondersteunde beleidswijziging.")
    return after, dual


def _chat(data):
    message = data.get("message", "")
    if not isinstance(message, str) or len(message) > 500:
        raise Refused(422, "Kies een korte opdracht.")
    msg = message.strip()
    if not msg.lower().startswith(
        ("automatisch met regels ", "beoordeel automatisch met regels ")
    ):
        msg = msg.rstrip(".?").strip()
    msg = re.sub(r"^(?:kun je |wil je |graag )", "", msg, flags=re.I)
    msg = re.sub(
        r"^(?:mag deze gebruiker|kan deze gebruiker|is toegang toegestaan voor) ",
        "controleer ",
        msg,
        flags=re.I,
    )
    msg = re.sub(
        r"^geef (?:deze gebruiker )?(?:toegang tot |toestemming voor )",
        "geef ",
        msg,
        flags=re.I,
    )
    if not msg.lower().startswith(("automatisch", "beoordeel automatisch")):
        msg = re.sub(r" (?:voor )?deze gebruiker$", "", msg, flags=re.I)
    msg = re.sub(
        r"^trek (?:de )?toegang tot ([\w.-]+/[\w.-]+) in$",
        r"blokkeer \1",
        msg,
        flags=re.I,
    )
    msg = re.sub(
        r"^verwijder (?:de )?(?:persoonlijke )?regel voor ([\w.-]+/[\w.-]+)$",
        r"herstel overerving voor \1",
        msg,
        flags=re.I,
    )
    if msg.lower() == "wat mag":
        return {"op": "inspect"}
    if re.fullmatch(
        r"(?:wat mag|toon (?:de )?rechten|overzicht|wie mag)(?: deze gebruiker)?",
        msg,
        re.I,
    ):
        return {"op": "inspect"}
    if re.fullmatch(
        r"(?:zet |gebruik )?(?:de )?(?:modus (?:op )?)?(whitelist|blacklist binnen rol)",
        msg,
        re.I,
    ):
        return {
            "kind": "mode",
            "value": "whitelist"
            if msg.lower().endswith("whitelist")
            else "role_blacklist",
        }
    if re.fullmatch(r"(?:zet )?(?:aanvragen )?(?:op )?handmatig", msg, re.I):
        return {"kind": "approval", "value": "manual"}
    match = re.fullmatch(
        r"(?:beoordeel )?automatisch met regels (.+)", msg, re.I | re.S
    )
    if match:
        return {"kind": "approval", "value": "automatic", "prompt": match[1]}
    match = re.fullmatch(
        r"(blokkeer|vraag akkoord voor|herstel overerving voor|geef|controleer) ([\w.-]+)/([\w.-]+)(?: voor (\d{1,3}) uur)?",
        msg,
        re.I,
    )
    if not match:
        raise Refused(
            422, "Opdracht niet eenduidig. Kies een voorbeeld of gebruik het formulier."
        )
    verb, server, tool, hours = match.groups()
    verb = verb.lower()
    if hours and verb != "geef":
        raise Refused(422, "Alleen een toekenning kan tijdelijk zijn.")
    result = {
        "kind": "rule",
        "server": server,
        "tool": tool,
        "value": {
            "blokkeer": "deny",
            "vraag akkoord voor": "ask",
            "herstel overerving voor": "inherit",
            "geef": "grant",
            "controleer": "check",
        }[verb],
    }
    if hours:
        result["until"] = int(time.time()) + int(hours) * 3600
    return result


def _summary(row):
    return {
        k: row[k]
        for k in (
            "id",
            "target",
            "actor",
            "channel",
            "state",
            "created",
            "reviewer",
            "dual",
            "revision",
        )
    }


def _preview(policy, target, before, after):
    raw = deepcopy(policy.raw)
    raw["users"][_entry(raw, target)] = after
    old = _access(policy, target)
    new = _access(loader.parse_governance_policy(raw), target)
    return {
        "changes": _diff(before, after),
        "effective": _diff(_snapshot(old), _snapshot(new)),
        "sources": list(new.grant_sources),
        "mode": new.access_mode or "legacy",
    }


def _projects(target):
    from api.models import load_projects

    result = {}
    for p in load_projects(_migrate=False):
        if not p.get("collaboration") or p.get("deleted"):
            continue
        if target != p.get("owner_email") and target not in p.get("members", []):
            continue
        result[p["project_id"]] = {
            "name": p["name"],
            "bots": p.get("bot_participants", []),
        }
    return result


def _validate_scope(rule, target):
    if rule.get("bot") not in _projects(target).get(rule.get("project"), {}).get(
        "bots", []
    ):
        raise Refused(409, "Kies een gedeeld project met een toegestane projectbot.")
    return True


def _inspect(policy, target):
    access = _access(policy, target)
    tools = {}
    for grants in [access.grants, access.role_ceiling, access.deny]:
        if grants:
            for server, values in grants.mcp_tools.items():
                if server != "*":
                    tools.setdefault(server, set()).update(
                        local_tool(server, name) for name in values - {"*"}
                    )
    for rule in access.action_rules:
        tools.setdefault(rule["server"], set()).add(rule["tool"])
    return {
        "mode": access.access_mode or "legacy",
        "level": access.access_level or "legacy",
        "approval": access.approval_mode,
        "prompt": access.approval_prompt,
        "skills": policy.raw["users"][_entry(policy.raw, target)]
        .get("approval", {})
        .get("allowed_skills"),
        "sources": list(access.grant_sources),
        "rules": list(access.action_rules),
        "projects": _projects(target),
        "tools": {s: sorted(names) for s, names in tools.items()},
        "permissions": sorted(access.permissions),
        "roles": sorted(access.roles),
        "groups": sorted(access.groups),
        "profiles": sorted(access.profiles),
    }


def run(policy, subject, data, match):
    actor = subject.normalized_email
    if not actor or not resolve_effective_access(policy, subject).has_permission(
        "governance:write"
    ):
        raise Refused(403, "Beheerrecht ontbreekt.")
    revision = loader.policy_etag(policy.raw)
    now = int(time.time())
    op = data.get("op")
    with closing(_db()) as db:
        db.execute("DELETE FROM changes WHERE created < ?", (now - 180 * 86400,))
        db.execute(
            "UPDATE changes SET state='expired' WHERE created<=? AND state IN ('draft','waiting')",
            (now - TTL,),
        )
        if op == "list":
            history = db.execute(
                "SELECT * FROM changes WHERE state NOT IN ('expired','cancelled') "
                "ORDER BY rowid DESC LIMIT 60"
            )
            return {
                "etag": revision,
                "mode": policy.mode,
                "actor": actor,
                "users": sorted(set(policy.users) - set(policy.bootstrap_admins)),
                "history": [
                    _summary(r)
                    for r in history
                    if r["actor"] == actor or r["state"] != "draft"
                ],
            }
        if match != revision:
            raise Refused(
                412, "Beleid gewijzigd. Vernieuw en controleer het verschil opnieuw."
            )
        if op in ("detail", "confirm", "undo", "cancel", "retry"):
            key = data.get("id")
            row = db.execute("SELECT * FROM changes WHERE id=?", (str(key),)).fetchone()
            if not row:
                raise Refused(404, "Voorstel onbekend.")
            target = row["target"]
            if row["actor"] != actor and row["state"] not in (
                "waiting",
                "synced",
                "failed",
                "stored",
                "syncing",
            ):
                raise Refused(403, "Dit voorstel hoort bij een andere beheerder.")
        else:
            target = _norm_email(str(data.get("target") or ""))
        if target not in policy.users or target in policy.bootstrap_admins:
            raise Refused(403, "Kies een beheerde gebruiker buiten het herstelaccount.")
        current = policy.raw["users"][_entry(policy.raw, target)]
        access = _access(policy, target)
        channel = "ui"
        if op == "chat":
            request = _chat(data)
            if request.get("value") in ("grant", "check"):
                request.update(project=data.get("project"), bot=data.get("bot"))
            data = request
            channel = "chat"
            op = data.get("op", "prepare")
        if op in ("check", "prepare") and "tool" in data:
            data = dict(data, tool=local_tool(data.get("server"), data["tool"]))
        if op == "inspect":
            return _inspect(policy, target)
        if op in ("prepare", "check") and (
            op == "check" or data.get("value") == "check"
        ):
            server, tool = data.get("server"), data.get("tool")
            parse_rules([{"server": server, "tool": tool, "effect": "deny"}])
            outcome, reason = decision(
                access,
                server,
                tool,
                project_check=lambda pid, bot: (
                    data.get("project") == pid
                    and data.get("bot") == bot
                    and _validate_scope(data, target)
                ),
            )
            return {
                "outcome": outcome,
                "reason": reason,
                "server": server,
                "tool": tool,
            }
        if actor == target or (
            access.has_permission("governance:write")
            and actor not in policy.bootstrap_admins
        ):
            raise Refused(
                403,
                "Eigen rechten of die van andere beheerders kunnen hier niet worden aangepast.",
            )
        if policy.mode != "enforce":
            raise Refused(
                409, "Beleidswijzigingen via dit scherm vereisen actieve handhaving."
            )
        if op == "retry":
            if row["revision"] != revision or row["state"] not in (
                "failed",
                "stored",
                "syncing",
            ):
                raise Refused(
                    409, "Alleen de huidige versie kan opnieuw worden gesynchroniseerd."
                )
            return {"sync": target, "id": key, "etag": revision}
        if op == "undo":
            before, after = (
                json.loads(row["after_json"]),
                json.loads(row["before_json"]),
            )
            if (
                row["state"] not in ("synced", "failed", "stored", "syncing")
                or current != before
            ):
                raise Refused(
                    409,
                    "De gebruiker is inmiddels gewijzigd. Herstel kan niet automatisch.",
                )
            dual = True
            channel = "undo"
        elif op == "prepare":
            before = deepcopy(current)
            after, dual = _prepare_entry(before, data, access)
        elif op in ("detail", "confirm", "cancel"):
            if row["state"] == "expired":
                raise Refused(410, "Voorstel verlopen. Maak een nieuw voorstel.")
            if row["state"] not in ("draft", "waiting") or row["base"] != revision:
                raise Refused(
                    409, "Voorstel verwerkt of verouderd. Bereken het verschil opnieuw."
                )
            if op == "cancel":
                db.execute("UPDATE changes SET state='cancelled' WHERE id=?", (key,))
                return {"cancelled": True}
            before, after = (
                json.loads(row["before_json"]),
                json.loads(row["after_json"]),
            )
            if op == "detail":
                return {**_summary(row), **_preview(policy, target, before, after)}
            if set(data) != {"op", "id"}:
                raise Refused(422, "Bevestig uitsluitend het opgeslagen voorstel.")
            if row["state"] == "waiting":
                if actor == row["actor"] or not _access(
                    policy, row["actor"]
                ).has_permission("governance:write"):
                    raise Refused(
                        403,
                        "Een andere bevoegde beheerder moet dit voorstel beoordelen.",
                    )
            elif row["dual"]:
                db.execute("UPDATE changes SET state='waiting' WHERE id=?", (key,))
                return {"waiting": True, "id": key}
            if before != current:
                raise Refused(412, "De gebruiker is inmiddels gewijzigd.")
            raw = deepcopy(policy.raw)
            raw["users"][_entry(raw, target)] = after
            for rule in after.get("action_rules", []):
                if rule not in before.get("action_rules", []):
                    if rule.get("until", now + 1) <= now:
                        raise Refused(410, "De voorgestelde eindtijd is verstreken.")
                    if rule.get("project"):
                        _validate_scope(rule, target)
            new_revision = loader.policy_etag(raw)
            db.execute(
                "UPDATE changes SET state='applying',revision=?,reviewer=? WHERE id=?",
                (new_revision, actor, key),
            )
            try:
                loader.save_governance_policy(raw)
                if loader.policy_etag(loader.get_policy().raw) != new_revision:
                    raise RuntimeError("policy readback failed")
            except Exception:
                db.execute("UPDATE changes SET state='uncertain' WHERE id=?", (key,))
                raise
            db.execute("UPDATE changes SET state='stored' WHERE id=?", (key,))
            return {
                "sync": target,
                "id": key,
                "etag": new_revision,
                "channel": row["channel"],
                "author": row["actor"],
            }
        else:
            raise Refused(422, "Onbekende handeling.")
        if before == after:
            raise Refused(422, "Deze instelling is al actief.")
        preview = _preview(policy, target, before, after)
        if data.get("value") == "grant":
            fresh = deepcopy(policy.raw)
            fresh["users"][_entry(fresh, target)] = after
            changed = _access(loader.parse_governance_policy(fresh), target)
            if (
                decision(
                    changed,
                    data["server"],
                    data["tool"],
                    project_check=lambda pid, bot: _validate_scope(data, target),
                )[0]
                != "allow"
            ):
                raise Refused(
                    422, "Toekenning past niet binnen de rol of wordt geblokkeerd."
                )
        key = secrets.token_urlsafe(24)
        db.execute(
            "INSERT INTO changes VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                key,
                actor,
                target,
                channel,
                now,
                revision,
                json.dumps(before),
                json.dumps(after),
                "draft",
                "",
                "",
                int(dual),
            ),
        )
        return {
            **preview,
            "id": key,
            "target": target,
            "actor": actor,
            "state": "draft",
            "dual": dual,
            "created": now,
        }


def set_sync(key, state):
    with closing(_db()) as db:
        db.execute("UPDATE changes SET state=? WHERE id=?", (state, key))


def start_sync(key, target, revision):
    from . import profile_sync
    import threading

    if (
        os.environ.get("HERMES_WEBUI_DISABLE_PROFILE_SYNC")
        or not profile_sync.SYNC_SCRIPT.exists()
    ):
        return "stored"

    def run_sync():
        status = "failed"
        try:
            if loader.policy_etag(loader.get_policy().raw) == revision:
                cmd = [
                    profile_sync._python(),
                    str(profile_sync.SYNC_SCRIPT),
                    "--policy-read-only",
                    "--apply",
                    "--user",
                    target,
                ]
                done = profile_sync._spawn(cmd, "confirmed_change", target)
                if done and loader.policy_etag(loader.get_policy().raw) == revision:
                    status = "synced"
        finally:
            set_sync(key, status)

    set_sync(key, "syncing")
    threading.Thread(target=run_sync, daemon=True, name="gov-change-sync").start()
    return "syncing"
