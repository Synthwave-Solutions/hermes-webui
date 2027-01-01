"""Owner-only, uncached view of current learned material across authorized scopes."""

import importlib.util
import time
from collections import Counter
from types import SimpleNamespace


def read(viewer, identity, q="", source="", offset=0, limit=30):
    from api import (
        semantic_adapter,
        personal_context,
        company_memory,
        group_chat,
        models,
    )
    from api import org_structure, bot_metadata, memory_banks

    index = semantic_adapter.module()
    if not index or personal_context.actor_email(identity) != viewer.email:
        raise PermissionError()
    local = index.__name__ == "api.device_memory"
    if (index.ROOT / "disabled").exists() or (
        not local and not (index.ROOT / "enabled").is_file()
    ):
        raise PermissionError()
    from api.profiles import _resolve_base_hermes_home

    base = _resolve_base_hermes_home() if local else index.ROOT.parent
    actor = index.digest(viewer.email)
    with index.db() as db:
        lessons = db.execute(
            """SELECT l.bank,l.body,l.ts,l.source LIKE 'auto:%',
                coalesce(sum(v.success),0),count(v.id)-coalesce(sum(v.success),0)
                FROM lessons l LEFT JOIN votes v ON v.id=l.id AND v.ts>=?
                WHERE l.status='approved' GROUP BY l.id ORDER BY l.ts DESC""",
            (int(time.time()) - 30 * 86400,),
        ).fetchall()
        live = (
            set()
            if local
            else set(
                map(
                    tuple,
                    db.execute("SELECT bank,doc FROM mappings WHERE state='live'"),
                )
            )
        )
        watched = (
            []
            if local
            else db.execute(
                "SELECT scope FROM watches WHERE actor=?", (actor,)
            ).fetchall()
        )
    rows = []

    def add(kind, label, body, ts=0, **extra):
        if not index.allowed(body):
            return
        if q and q.casefold() not in (body + " " + label).casefold():
            return
        rows.append(dict(kind=kind, label=label, text=body, ts=int(ts), **extra))

    def indexed(kind, label, bank, items, dates=None):
        for key, text in items.items():
            if (bank, index.document(key, text)) in live:
                add(kind, label, text, (dates or {}).get(key, 0))

    labels = {index.bank("user", viewer.email): ("user", "")}
    wanted = {x[0] for x in lessons}
    if wanted - set(labels):
        structure = org_structure.load()
        for profile in [
            "default",
            *[
                p.name
                for p in (base / "profiles").glob("*")
                if p.is_dir() and not p.is_symlink()
            ],
        ]:
            key = index.bank("bot", profile)
            if key not in wanted and not any(
                b.startswith(("sw-team-", "sw-department-")) for b in wanted
            ):
                continue
            if not group_chat.bot_allowed(identity, profile):
                continue
            labels[key] = ("bot", profile)
            serves = bot_metadata.read_profile(profile).get("bot", {}).get("serves", [])
            for b in index.shared_scopes(viewer.email, profile, structure, serves):
                kind = b.split("-")[1]
                for k, v in structure[kind + "s"].items():
                    if b == index.bank(kind, k):
                        labels[b] = (kind, v["name"])
        project_key = index.project_key if local else index.api.project_key
        for p in models.load_projects(_migrate=False):
            if p.get("deleted") or not p.get("project_id"):
                continue
            key = index.bank("project", project_key(p))
            if key not in wanted:
                continue
            shared = bool(p.get("collaboration"))
            session = SimpleNamespace(
                session_id="",
                owner_email=viewer.email,
                project_id=p["project_id"],
                project_shared=shared,
                participants=(),
            )
            for bot in (
                (p.get("bot_participants") or [])
                if shared
                else [p.get("profile") or "default"]
            ):
                grant = index.project_bank(identity, session, bot)
                if grant and grant[0] == key:
                    labels[key] = ("project", p.get("name", ""))
                    break
    for b, text, ts, auto, positive, negative in lessons:
        if b in labels:
            add(
                *labels[b],
                text,
                ts,
                automatic=bool(auto),
                positive=positive,
                negative=negative,
            )
    unavailable = []
    if local:
        from scripts.scout import scout_ledger
        from api import bot_scout
        import json

        directory = personal_context.home(identity) / "mnemosyne"
        for path in directory.glob("bot-*--private.db"):
            if not memory_banks.valid_key(path.stem):
                continue
            profile = memory_banks.describe(path.stem)["bot"]
            if not group_chat.bot_allowed(identity, profile):
                continue
            try:
                for text in index.personal(personal_context._safe(path)).values():
                    add("personal", profile, text)
            except Exception:
                unavailable.append("personal")
        if company_memory.path().is_file():
            try:
                for text in index.company(company_memory.path()).values():
                    add("org", "", text)
            except Exception:
                unavailable.append("org")
        for home in [base, *(base / "profiles").glob("*")]:
            profile = "default" if home == base else home.name
            jobs = home / "cron/jobs.json"
            if not jobs.is_file() or not group_chat.bot_allowed(identity, profile):
                continue
            try:
                data = json.loads(personal_context._safe(jobs).read_text())
                jobs = bot_scout.scout_jobs(
                    data if isinstance(data, list) else data["jobs"]
                )
                own = [j for j in jobs if scout_ledger.authorized_job(j, viewer.email)]
                if len(own) != 1:
                    continue
                path = personal_context._safe(
                    scout_ledger.person_ledger_path(home, viewer.email)
                )
                for _, _, status, title, ts in scout_ledger.memory_rows(path):
                    add("scout", profile, title + " · " + status, ts)
            except Exception:
                unavailable.append("scout")
    else:

        def collect(kind, fn):
            try:
                fn()
            except Exception:
                unavailable.append(kind)

        def account():
            import yaml

            cfg = yaml.safe_load(
                (index.ROOT.parent / "mnemo-hub/config.yaml").read_text()
            )
            person = cfg.get("people", {}).get(viewer.email)
            if not person:
                return
            owner = person["bank"]
            if sum(v.get("bank") == owner for v in cfg["people"].values()) != 1:
                return
            indexed("account", "", index.bank("hub", owner), index.hubfacts(owner))

        def personal():
            for (scope,) in watched:
                if (
                    not memory_banks.valid_key(scope)
                    or not scope.endswith("--private")
                    or scope.startswith("project-")
                ):
                    continue
                profile = scope.split("--")[0].removeprefix("bot-")
                if not group_chat.bot_allowed(identity, profile):
                    continue
                path = personal_context._safe(
                    personal_context.home(identity) / "mnemosyne" / (scope + ".db")
                )
                if path.is_file():
                    indexed(
                        "personal",
                        profile,
                        index.scope_id(actor, scope),
                        index.personal(path),
                    )

        def scouts():
            spec = importlib.util.spec_from_file_location(
                "scoped_registry", index.ROOT / "scout_registry.py"
            )
            registry = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(registry)
            for bank, entry in registry.active().items():
                if entry["email"] != viewer.email or not group_chat.bot_allowed(
                    identity, entry["profile"]
                ):
                    continue
                history = registry.history(entry)
                indexed(
                    "scout",
                    entry["profile"],
                    bank,
                    registry.docs(history),
                    {k: r[3] for k, r in history.items()},
                )

        collect("account", account)
        collect("personal", personal)
        collect("scout", scouts)
        if company_memory.path().is_file():
            collect(
                "org",
                lambda: indexed(
                    "org",
                    "",
                    index.bank("org", "hq"),
                    index.company(company_memory.path()),
                ),
            )
    counts = Counter(r["kind"] for r in rows)
    selected = sorted(
        (r for r in rows if not source or r["kind"] == source),
        key=lambda r: (-r["ts"], r["kind"], r["label"], r["text"]),
    )
    return dict(
        items=selected[offset : offset + limit],
        counts=counts,
        total=len(selected),
        checked=int(time.time()),
        partial=unavailable,
        local=local,
    )
