"""Create synthetic delivered bot updates only inside the isolated browser fixture."""
import json
import os
import sys
from pathlib import Path

from isolation import install_guard


def main():
    qa = Path(os.environ["QA_ISOLATION_STATE"]).resolve()
    assert qa == Path(os.environ["QA_STATE"]).resolve() and qa.name == "e2e-state"
    install_guard(qa)
    os.environ.update(HERMES_HOME=str(qa / "home"), HERMES_BASE_HOME=str(qa / "home"),
                      HERMES_WEBUI_STATE_DIR=str(qa / "state"),
                      HERMES_WEBUI_DEFAULT_WORKSPACE=str(qa / "workspace"))
    from api.cron_bots import ensure_job_chat
    from api.cron_webui_delivery import build_update_text, deliver_update_to_session

    if sys.argv[1:] == ["--org-task"]:
        job = {"id":"qa-org-task", "name":"Supplier check", "assigned_bot":"qa-research",
               "owner_email":"admin@example.test", "enabled":False, "last_status":"ok",
               "last_run_at":"2026-11-13T08:00:00Z"}
        store = qa / "home" / "cron" / "jobs.json"
        store.parent.mkdir(parents=True, exist_ok=True)
        data = json.loads(store.read_text()) if store.exists() else {"jobs":[]}
        jobs = data if isinstance(data, list) else data["jobs"]
        external = {**job, "id":"qa-org-external", "name":"Daily bulletin", "assigned_bot":"default",
                    "deliver":"email", "schedule":{"kind":"cron", "expr":"0 8 * * *"}, "prompt":"Check the bulletin"}
        jobs[:] = [item for item in jobs if item.get("id") not in {job["id"], external["id"]}] + [job, external]
        store.write_text(json.dumps(data))
        sid, _ = ensure_job_chat(job, "default", job["owner_email"])
        output = '# Cron Job: Supplier check\n\n**Job ID:** qa-org-task\n**Run Time:** now\n**Mode:** no_agent (script)\n\n---\n\n'
        summary = ("Two suppliers have confirmed stock.\n\n"
                   "- Purchasing can reserve 20 units by Friday at the quoted price.\n"
                   "- A draft reservation is ready for review.\n\n"
                   "### Concept\nPlease hold 20 units at the quoted price until Friday.")
        output += json.dumps({"summary":summary, "records":2}, separators=(",", ":"))
        text = build_update_text(job, body=output, run_ok=True, run_error=None)
        ok, error = deliver_update_to_session(sid, text, job, profile="default")
        assert ok, error
        return

    if len(sys.argv) == 2:
        viewer = sys.argv[1]
        assert viewer in {"qafindmember", "qafindadmin", "qaengineer", "qaoperator"}
        job = {"id": f"qa-home-{viewer}", "managed_by": "scout", "name": "Daily brief",
               "last_run_at": "2026-11-12T08:00:00Z"}
        sid, _ = ensure_job_chat(job, "default", viewer + "@example.test")
        result = build_update_text(job, body="A new supplier comparison for " + viewer + ".",
                                   run_ok=True, run_error=None)
        ok, error = deliver_update_to_session(sid, result, job, profile="default")
        assert ok, error
        return

    for user, profile, days in [("admin", "qa-research", [1, 3]), ("admin", "default", [2, 4]),
                                ("alice", "default", [5])]:
        job = {"id": f"qa-findings-{profile}-{user}", "managed_by": "scout", "name": "Research update"}
        sid, _ = ensure_job_chat(job, profile, f"{user}@example.test")
        for day in days:
            subjects = ["A new supplier published a price list.", "Two deadlines moved to next week.",
                        "Three customer interviews are ready to review.", "The revised proposal is ready for review.",
                        "Private report for Alice."]
            body = subjects[day - 1] + "\n\n" + "The original report includes a dated comparison."
            job["last_run_at"] = f"2026-11-{day:02}T08:00:00+00:00"
            result = build_update_text(job, body=body, run_ok=True, run_error=None)
            ok, error = deliver_update_to_session(sid, result, job, profile=profile)
            assert ok, error


if __name__ == "__main__":
    main()
