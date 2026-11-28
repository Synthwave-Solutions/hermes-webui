"""Personal results for Studio, projected from delivered messages in job chats."""
from heapq import nlargest

from api import cron_bots, cron_notifications, cron_webui_delivery as delivery
from api.config import load_settings
from api.helpers import _redact_text, bad, j
from api.models import get_session, get_session_for_scan, is_safe_session_id
from api.ownership import request_owner_email
from api.project_collaboration import session_access_checker

HOME_LIMIT = 12


def _results(session, link, popup=None):
    watch = popup is not None
    seen = set()
    for message in reversed(session.messages):
        if not isinstance(message, dict) or message.get("role") != "assistant":
            continue
        run = message.get("cron_delivery")
        if not isinstance(run, dict) or run.get("job_id") != link["job_id"] or (not watch and run.get("status") != "ok"):
            continue
        if run.get("profile") and cron_bots.normalize_profile(run["profile"]) != link["profile"]:
            continue
        if watch and not run.get("profile") and cron_bots.normalize_profile(session.profile) != link["profile"]:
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
            if not watch:
                continue
            body = text
        if watch:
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
        if watch and success and body.startswith("# Cron Job:") and delivery.output_is_silent(body):
            continue
        seen.add(at)
        row = {"session_id": session.session_id, "profile": link["profile"],
               "run_at": run["run_at"], "at": at.timestamp(), "body": body}
        if watch:
            row["kind"] = link.get("kind") or "task"
        yield row


def _personal_results(email, allowed_profile):
    project_access = session_access_checker(email)

    def eligible(session, key, sid):
        if session is None or session.session_id != sid or str(session.owner_email or "").strip().lower() != email or session.archived:
            return None
        link = cron_bots.normalize_job_link(session.cron_job)
        if not link or link.get("kind") != "scout" or link["profile"] != cron_bots.normalize_profile(session.profile):
            return None
        if cron_bots._chat_key(link["job_id"], link["profile"]) != key or project_access(session) is False:
            return None
        return link

    for key, entry in cron_bots._load_chats(strict=True)["chats"].items():
        if not isinstance(entry, dict) or str(entry.get("owner_email") or "").strip().lower() != email:
            continue
        sid = entry.get("session_id")
        profile, separator, _ = key.partition("/")
        if not separator or not is_safe_session_id(sid) or not allowed_profile(profile):
            continue
        try:
            metadata = get_session(sid, metadata_only=True)
        except KeyError:
            continue
        if eligible(metadata, key, sid):
            session = get_session_for_scan(sid)
            link = eligible(session, key, sid)
            if link:
                yield from _results(session, link)


def _watch_results(email, allowed_profile):
    registry = cron_bots._load_chats(strict=True)["chats"]
    project_access = session_access_checker(email)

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
            entry = registry.get(cron_bots._chat_key(job_id, profile))
            if not isinstance(entry, dict):
                entry = {}
            dedicated = entry.get("session_id") if str(entry.get("owner_email") or "").lower() == email else None
            candidates = {sid for sid in (dedicated, delivery._webui_origin_session_id(job))
                          if isinstance(sid, str) and is_safe_session_id(sid)}
            if not candidates:
                continue
            popup = {ok: cron_notifications.in_app_flags_for(job, success=ok, silent=False,
                                                              viewer=email)["toast"] for ok in (True, False)}
            if not any(popup.values()):
                continue
            for sid in candidates:
                try:
                    metadata = get_session(sid, metadata_only=True)
                    if not readable(metadata, sid, profile, job_id, sid == dedicated):
                        continue
                    session = get_session_for_scan(sid)
                except KeyError:
                    continue
                if readable(session, sid, profile, job_id, sid == dedicated):
                    link = {"job_id":job_id, "profile":profile,
                            "kind":"scout" if job.get("managed_by") == "scout" else "task"}
                    if sid == dedicated:
                        link = cron_bots.normalize_job_link(session.cron_job)
                    yield from _results(session, link, popup)


def handle(handler, *, watch=False):
    from api.routes import _chat_profile_target_allowed, _is_isolated_profile_mode, _session_visible_to_active_profile

    email = str(request_owner_email(handler) or "").strip().lower()
    if not email:
        return j(handler, {"findings": []}, extra_headers={"Cache-Control": "private, no-store"})
    allowed = {}
    isolated = _is_isolated_profile_mode()

    def allowed_profile(profile):
        if profile not in allowed:
            allowed[profile] = ((not isolated or _session_visible_to_active_profile(profile, handler))
                                and _chat_profile_target_allowed(handler, profile))
        return allowed[profile]

    try:
        rows = nlargest(30 if watch else HOME_LIMIT, (_watch_results if watch else _personal_results)(email, allowed_profile),
                        key=lambda row: (row["at"], row["session_id"]))
        redact = bool(load_settings().get("api_redact_enabled", True))
        labels = {}
        for row in rows:
            profile = row["profile"]
            if profile not in labels:
                labels[profile] = _redact_text(cron_bots.bot_label(profile), _enabled=redact)
            row["bot"] = labels[profile]
            row["body"] = delivery._truncate_body(_redact_text(row["body"], _enabled=redact))
        return j(handler, {"findings": rows}, extra_headers={"Cache-Control": "private, no-store"})
    except (OSError, ValueError):
        return bad(handler, "Personal findings could not be loaded", 503)
