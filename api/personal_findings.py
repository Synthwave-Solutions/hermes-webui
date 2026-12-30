"""Personal results for Studio, projected from delivered messages in job chats."""
from heapq import nlargest
from itertools import chain
from pathlib import Path

from api import cron_bots, cron_notifications, cron_webui_delivery as delivery
from api.config import load_settings
from api.finding_status import finding_id, handled
from api.helpers import _redact_text, bad, j
from api.models import get_session, get_session_for_scan, is_safe_session_id
from api.ownership import request_owner_email
from api.project_collaboration import session_access_checker

HOME_LIMIT = 12
ORG_PER_KIND = 5
HISTORY_LIMIT = 20
_QUOTE_MARK = "<!-- hermes-selected-context -->\n"


def _quoted_reports(text):
    """Openings of the updates a reply quotes (static/messages.js writes the marker)."""
    for block in text.replace("\r\n", "\n").split(_QUOTE_MARK)[1:]:
        lines = []
        for line in block.split("\n"):
            if not line.startswith(">"):
                break
            lines.append(line[1:])
        yield _opening("\n".join(lines))


def _opening(text):
    return " ".join(text.split())[:300]


def _results(session, link, popup=None, *, org_fields=None):
    notifications = popup is not None
    seen = set()
    # A reply belongs to the update it quotes, otherwise to the last one before it.
    # The turn that is still running lives outside the saved messages.
    quotes, replied = set(), False

    def note_reply(text):
        nonlocal replied
        if isinstance(text, list):
            text = "\n".join(str(part.get("text") or "") for part in text if isinstance(part, dict))
        if not isinstance(text, str) or not text.strip():
            return
        found = set(_quoted_reports(text))
        quotes.update(found)
        replied = replied or not found

    note_reply(getattr(session, "pending_user_message", None))
    for message in reversed(session.messages):
        if not isinstance(message, dict):
            continue
        if message.get("role") == "user" and message.get("_source") != "bot_delegation":
            note_reply(message.get("content"))
        if message.get("role") != "assistant":
            continue
        run = message.get("cron_delivery")
        if not isinstance(run, dict) or run.get("job_id") != link["job_id"] or (not notifications and run.get("status") != "ok"):
            continue
        if run.get("profile") and cron_bots.normalize_profile(run["profile"]) != link["profile"]:
            continue
        if notifications and not run.get("profile") and cron_bots.normalize_profile(session.profile) != link["profile"]:
            continue
        at = delivery.parse_run_at(run.get("run_at"))
        if not at or at in seen:
            continue
        # The delivery bridge also posts failure/empty-result notices into this
        # chat. Only the successful result envelope contains a personal report.
        text = message.get("content")
        if not isinstance(text, str):
            continue
        header, separator, body = text.replace("\r\n", "\n").partition("\n\n")
        if not separator or not header.startswith(delivery.RESULT_HEADING):
            if not notifications:
                continue
            body = text
        if notifications:
            success = cron_notifications._run_succeeded(run) and not run.get("delivery_failed")
            # Historical external-delivery errors carry the script's failure
            # envelope but only the execution status in their metadata.
            if not header.startswith(delivery.RESULT_HEADING) and "is uitgevoerd, maar het versturen naar " in header:
                success = False
            if not popup[success]:
                continue
        body = delivery.scout_report_body(body)
        if not body or delivery._is_silent_response(body):
            continue
        if (not notifications or success) and body.startswith("# Cron Job:") and delivery.output_is_silent(body):
            continue
        seen.add(at)
        row = {"session_id": session.session_id, "profile": link["profile"],
               "run_at": run["run_at"], "at": at.timestamp(), "body": body,
               "id": finding_id(link["profile"], link["job_id"], at.timestamp()),
               "chatted": replied or _opening(body) in quotes}
        replied = False
        if notifications:
            row["kind"] = link.get("kind") or "task"
        if org_fields is not None:
            row.update(org_fields, profile=cron_bots.normalize_profile(session.profile),
                       job_name=str(run.get("job_name") or org_fields["job_name"]),
                       status="ok" if not notifications or success else "error")
        yield row


def eligible_scout_chat(session, key, sid, email, project_access):
    if session is None or session.session_id != sid or str(session.owner_email or "").strip().lower() != email or session.archived:
        return None
    link = cron_bots.normalize_job_link(session.cron_job)
    if not link or link.get("kind") != "scout" or link["profile"] != cron_bots.normalize_profile(session.profile):
        return None
    if cron_bots._chat_key(link["job_id"], link["profile"]) != key or project_access(session) is False:
        return None
    return link


def owned_scout_chats(email, allowed_profile):
    """Registry candidates; eligible_scout_chat still decides on the session itself."""
    for key, entry in cron_bots._load_chats(strict=True)["chats"].items():
        if not isinstance(entry, dict) or str(entry.get("owner_email") or "").strip().lower() != email:
            continue
        sid = entry.get("session_id")
        profile, separator, _ = key.partition("/")
        if separator and is_safe_session_id(sid) and allowed_profile(profile):
            yield key, sid, profile


def profile_gate(handler):
    from api.routes import _chat_profile_target_allowed, _is_isolated_profile_mode, _session_visible_to_active_profile

    allowed = {}
    isolated = _is_isolated_profile_mode()

    def allowed_profile(profile):
        if profile not in allowed:
            allowed[profile] = ((not isolated or _session_visible_to_active_profile(profile, handler))
                                and _chat_profile_target_allowed(handler, profile))
        return allowed[profile]
    return allowed_profile


def _personal_results(email, allowed_profile, *, org=False):
    scout_jobs = {}
    homes = dict(cron_bots.store_homes()) if org else {}
    project_access = session_access_checker(email)

    for key, sid, profile in owned_scout_chats(email, allowed_profile):
        try:
            metadata = get_session(sid, metadata_only=True)
        except KeyError:
            continue
        if eligible_scout_chat(metadata, key, sid, email, project_access):
            try:
                session = get_session_for_scan(sid)
            except KeyError:
                continue
            link = eligible_scout_chat(session, key, sid, email, project_access)
            if not link:
                continue
            fields = None
            if org:
                if profile not in scout_jobs:
                    jobs = cron_bots.read_store_jobs(homes[profile]) if profile in homes else []
                    scout_jobs[profile] = {job.get("id"):job for job in jobs}
                job = scout_jobs[profile].get(link["job_id"]) or {}
                if job and cron_bots.job_person_email(job) != email:
                    job = {}
                bot = cron_bots.job_bot(job, profile)
                if not allowed_profile(bot):
                    continue
                fields = {"responsible":bot, "store":profile, "job_id":link["job_id"],
                          "job_name":str(job.get("name") or ""), "kind":"scout"}
            yield from _results(session, link, org_fields=fields)


def _task_notice(job, home, fields, popup, ledger):
    # A completion can notify in-app even when output delivery went elsewhere.
    # Expose only classified reasons here. Full output uses the normal task route.
    at = delivery.parse_run_at(job.get("last_run_at"))
    if not at or not is_safe_session_id(job["id"]) or not job.get("last_status"):
        return None
    state, _ = delivery.delivery_state_for_job(job, ledger)
    success = cron_notifications._run_succeeded({"status":job["last_status"]})
    delivery_failed = success and state == "failed"
    if state in {"silent", "pending", "skipped"} or not popup[success and not delivery_failed]:
        return None
    if success and not delivery_failed and cron_notifications._latest_run_output_is_silent(
        job, output_dir=Path(home) / "cron" / "output"
    ):
        return None
    row = {**fields, "session_id":"", "profile":fields["store"], "body":"",
            "kind":"scout" if job.get("managed_by") == "scout" else "task",
            "id":finding_id(fields["store"], job["id"], at.timestamp()),
            "run_at":job["last_run_at"], "at":at.timestamp(), "delivery_failed":delivery_failed,
            "status":"ok" if success and not delivery_failed else "error"}
    _add_run_details(row, job, home, popup)
    return row


def _add_run_details(row, job, home, popup):
    output_dir = Path(home) / "cron" / "output"
    row.update(cron_notifications.notice_context(job, success=row["status"] == "ok", output_dir=output_dir))
    if row["status"] == "error":
        row["failure"] = cron_notifications.failure_info(
            job, output_dir=output_dir, delivery_failed=cron_notifications._run_succeeded({"status": job.get("last_status")})
        )
        if not popup[True]:
            row["failure"]["only_failures"] = True


def _notification_results(email, allowed_profile, *, org=False, can_read_job=None):
    registry = cron_bots._load_chats(strict=True)["chats"]
    project_access = session_access_checker(email)

    ledger = delivery.load_ledger() if org else None

    def readable(session, sid, profile, job_id, dedicated):
        if (session is None or session.session_id != sid or session.archived
                or str(session.owner_email or "").strip().lower() != email
                or not allowed_profile(session.profile or "default")
                or not cron_bots.session_serves_bot(session, profile) or project_access(session) is False):
            return False
        if dedicated:
            link = cron_bots.normalize_job_link(session.cron_job)
            return link and link["job_id"] == job_id and link["profile"] == profile
        return True

    for profile, home in cron_bots.store_homes():
        profile = cron_bots.normalize_profile(profile)
        for job in cron_bots.read_store_jobs(home):
            job_id = job.get("id")
            if not job_id or cron_bots.job_person_email(job) != email or not allowed_profile(profile):
                continue
            responsible = cron_bots.job_bot(job, profile) if org else None
            if org and not allowed_profile(responsible):
                continue
            entry = registry.get(cron_bots._chat_key(job_id, profile))
            if not isinstance(entry, dict):
                entry = {}
            dedicated = entry.get("session_id") if str(entry.get("owner_email") or "").lower() == email else None
            candidates = dict.fromkeys(sid for sid in (delivery._webui_origin_session_id(job), dedicated)
                                       if isinstance(sid, str) and is_safe_session_id(sid))
            if not candidates and not org:
                continue
            popup = {ok: cron_notifications.in_app_flags_for(job, success=ok, silent=False,
                                                              viewer=email)["toast"] for ok in (True, False)}
            if not any(popup.values()):
                continue
            fields = ({"responsible":responsible, "store":profile, "job_id":job_id,
                       "job_name":str(job.get("name") or "")} if org else None)
            need_notice = org and bool(job.get("last_run_at"))
            for sid in candidates:
                try:
                    metadata = get_session(sid, metadata_only=True)
                    if not readable(metadata, sid, profile, job_id, sid == dedicated):
                        need_notice = False
                        continue
                    session = get_session_for_scan(sid)
                except KeyError:
                    continue
                if readable(session, sid, profile, job_id, sid == dedicated):
                    scout = job.get("managed_by") == "scout" or (sid == dedicated and session.cron_job.get("kind") == "scout")
                    link = {"job_id":job_id, "profile":profile, "kind":"scout" if scout else "task"}
                    for row in _results(session, link, popup, org_fields=fields):
                        if row["run_at"] == job.get("last_run_at"):
                            need_notice = False
                            if org and can_read_job and can_read_job(profile, job):
                                _add_run_details(row, job, home, popup)
                        yield row
                    # A persisted but filtered (e.g. silent) update is still
                    # accounted for. Do not reintroduce it as a status card.
                    if need_notice and any(
                        isinstance(m, dict) and m.get("role") == "assistant"
                        and isinstance(run := m.get("cron_delivery"), dict)
                        and run.get("job_id") == job_id and run.get("run_at") == job.get("last_run_at")
                        and cron_bots.normalize_profile(run.get("profile") or session.profile) == profile
                        for m in reversed(session.messages)
                    ):
                        need_notice = False
                else:
                    need_notice = False
            if need_notice and can_read_job and can_read_job(profile, job):
                notice = _task_notice(job, home, fields, popup, ledger)
                if notice:
                    yield notice


def _org_recent(source):
    # One busy monitor must not displace another bot's latest report. Keep at
    # most five distinct runs per kind per bot, even if a job has two chat links.
    groups = {}
    for row in source:
        group = groups.setdefault((row["responsible"], row["kind"]), {})
        key = (row["at"], row["store"], row["job_id"])
        if key in group or (len(group) == ORG_PER_KIND and key < min(group)):
            continue
        group[key] = row
        if len(group) > ORG_PER_KIND:
            del group[min(group)]
    return sorted((row for group in groups.values() for row in group.values()),
                  key=lambda r: (r["at"], r["session_id"]), reverse=True)


def _latest_scouts(source):
    """Keep the newest authorised result per distinct Scout, including quieter jobs."""
    latest = {}
    for row in source:
        key = (row["store"], row["job_id"])
        if key not in latest or row["at"] > latest[key]["at"]:
            latest[key] = row
    return sorted(latest.values(), key=lambda row: (row["at"], row["session_id"]), reverse=True)


def handle(handler, *, watch=False, org=False, scouts=False, before=None, history=False, bot=None):
    email = str(request_owner_email(handler) or "").strip().lower()
    payload = {"findings": [], **({"scout_findings": []} if org else {})}
    if not email:
        return j(handler, payload, extra_headers={"Cache-Control": "private, no-store"})
    cursor = None
    if before is not None:
        run_at, _, sid = before.partition("|")
        stamp = delivery.parse_run_at(run_at)
        if not stamp or not is_safe_session_id(sid):
            return bad(handler, "Invalid findings cursor", 400)
        cursor = (stamp.timestamp(), sid)
    next_before = None
    allowed_profile = profile_gate(handler)

    try:
        done = handled(email)

        def still_open(rows):
            return (row for row in rows if row["id"] not in done)

        # Pick the newest runs first, then drop handled ones. Ticking off an
        # update must never bring an older one back to the front.
        if scouts:
            rows = list(still_open(_latest_scouts(_personal_results(email, allowed_profile, org=True))))
        elif org:
            from api.cron_scope import caller_sees_cron_profile
            from api.governance.enforce import _request_identity, identity_has_permission

            can_read_tasks = identity_has_permission(_request_identity(handler), "cron:read")

            def can_read_job(profile, job):
                return can_read_tasks and caller_sees_cron_profile(handler, profile, job["id"], job=job)

            rows = list(still_open(_org_recent(_notification_results(email, allowed_profile, org=True, can_read_job=can_read_job))))
            payload["scout_findings"] = list(still_open(_org_recent(_personal_results(email, allowed_profile, org=True))))
        elif watch:
            rows = nlargest(30, still_open(_notification_results(email, allowed_profile)),
                            key=lambda row: (row["at"], row["session_id"]))
        elif history:
            # Everything, handled or not. Bots to choose from do not depend on the page.
            def order(row):
                return row["at"], row["session_id"]

            source = list(_personal_results(email, allowed_profile, org=True))
            payload["bots"] = sorted({row["responsible"] for row in source})
            rows = nlargest(HISTORY_LIMIT + 1, (r for r in source if (not bot or r["responsible"] == bot)
                                                and (not cursor or order(r) < cursor)), key=order)
            if len(rows) > HISTORY_LIMIT:
                rows.pop()
                next_before = f"{rows[-1]['run_at']}|{rows[-1]['session_id']}"
            for row in rows:
                row["handled"] = row["id"] in done
        else:
            # The cursor only narrows the owner's current authorised results.
            # Tie-break on chat ID so simultaneous deliveries survive page boundaries.
            def order(row):
                return row["at"], row["session_id"]

            source = still_open(_personal_results(email, allowed_profile))
            rows = nlargest(HOME_LIMIT + 1, (r for r in source if not cursor or order(r) < cursor), key=order)
            if len(rows) > HOME_LIMIT:
                rows.pop()
                next_before = f"{rows[-1]['run_at']}|{rows[-1]['session_id']}"
        redact = bool(load_settings().get("api_redact_enabled", True))
        labels = {}
        bots = payload.pop("bots", None)
        payload["findings"] = rows
        for row in chain.from_iterable(payload.values()):
            profile = row.get("responsible", row["profile"])
            if org or scouts or history:
                row["job_name"] = _redact_text(row["job_name"], _enabled=redact)
            if profile not in labels:
                labels[profile] = _redact_text(cron_bots.bot_label(profile), _enabled=redact)
            row["bot"] = labels[profile]
            row["body"] = delivery._truncate_body(_redact_text(row["body"], _enabled=redact))
        if bots is not None:
            payload["bots"] = [{"id": name, "label": labels.get(name) or _redact_text(cron_bots.bot_label(name), _enabled=redact)}
                               for name in bots]
        if next_before:
            payload["next_before"] = next_before
        return j(handler, payload, extra_headers={"Cache-Control": "private, no-store"})
    except (OSError, ValueError):
        return bad(handler, "Personal findings could not be loaded", 503)
