"""Browser gate for scheduled tasks in Studio.

Boots the real server.py with isolated state: the bot of
browser_org_management.py with the tasks of a colleague, invented tasks of the
admin in the main store with a run history, three playbooks and one use case.
The model is the local fake of browser_studio.py. Drives Chromium through:

1. home: the admin's own failing tasks show, those of a colleague do not. Hide
   and undo; Repair opens the task's chat with the question waiting and sends
   nothing; Work out makes one linked use case, also after a second click;
2. "Geplande taken": the AI pass starts by itself once; a suggestion is
   refused, undone and another approved;
3. "Plan dit in" on a playbook: a paused task exists, linked and assigned to
   the bot of the playbook; a separate click switches it on;
4. unlink on the playbook and undo;
5. "Hoort bij" on the task screen: open the playbook, link and unlink;
6. backlog: ideas from three own chats and the intake; one kept for a team, one
   dropped, undone and dropped again;
7. the Measure step counts the runs that the ledger collected from the engine's
   history and output files; the estimate is confirmed;
8. English and a narrow screen.

Linking may not write to jobs.json at all, and at the end every task that
nobody changed is the same text as at the start.

    python tests/browser_studio_tasks.py
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from browser_conversation_lifecycle import _terminate_process  # noqa: E402
from browser_org_management import ADMIN, LEAD, MEMBER, PASSWORD, _iso, ok, seed, start_server  # noqa: E402
from browser_studio import FakeOmniRoute, hub  # noqa: E402

DAY = 86400
TEAM = "finance/debiteuren"
OFF = {"enabled": False, "state": "paused", "next_run_at": None}
# Services this isolated server does not have; the shell asks for them on every page.
NOT_HERE = ("/api/bot-screen", "/api/bot-screen/status", "/api/msp/overview")
BANK_ERROR = "RuntimeError: de koppeling met de bank gaf geen antwoord"

BOOKS = [
    {"title": "Aanmaningen versturen", "summary": "Elke maandag krijgen klanten met een factuur ouder dan dertig dagen een nette aanmaning.",
     "trigger": "Maandagochtend, na het verwerken van de bank", "category": "Debiteurenbeheer",
     "links": {"bots": ["finbot"], "skills": [], "tasks": []},
     "value": {"minutes_before": 60, "minutes_now": 10, "per_month": 4, "source": "manual"},
     "steps": [{"title": "Haal de lijst met openstaande facturen op", "actor": "Finance Bot", "text": "Neem alleen facturen die ouder zijn dan 30 dagen."},
               {"title": "Kijk na en verstuur", "actor": "jij", "text": "Controleer de bedragen en verstuur de mails."}]},
    {"title": "Inkoopfacturen verwerken", "summary": "Zo komen inkoopfacturen binnen, worden ze gecontroleerd en geboekt.",
     "trigger": "Elke werkdag", "category": "Crediteuren", "links": {}, "value": {},
     "steps": [{"title": "Lees de facturen in", "actor": "Super Agent", "text": ""}]},
    {"title": "Nieuwsbrief maken met klantverhalen", "summary": "Elke maand een nieuwsbrief met drie klantverhalen.",
     "trigger": "Eerste week van de maand", "category": "Marketing", "links": {}, "value": {},
     "steps": [{"title": "Verzamel klantverhalen", "actor": "Super Agent", "text": ""}]},
]


def job(job_id, name, expr="0 8 * * 1", **extra):
    now = time.time()
    return {"id": job_id, "name": name, "prompt": "Doe dit werk en meld kort wat je hebt gedaan.", "owner_email": ADMIN, "enabled": True,
            "deliver": "local", "schedule": {"kind": "cron", "expr": expr, "display": expr}, "schedule_display": expr,
            "origin": {"platform": "webui", "user_id": ADMIN}, "created_at": _iso(now - 60 * DAY), "next_run_at": _iso(now + 2 * DAY),
            "last_run_at": _iso(now - 7200), "last_status": "ok", "last_error": None, "last_delivery_error": None, "skills": [], "skill": None,
            "model": None, "provider": None, "base_url": None, "script": None, "no_agent": False, "context_from": None,
            "repeat": {"times": None, "completed": 6}, "state": "scheduled", "paused_at": None, "paused_reason": None} | extra


def seed_tasks(home: Path) -> None:
    """The admin's own tasks, and the runs of one of them as the engine leaves them behind."""
    jobs = [
        job("aaaaaaaaaa01", "Concept-aanmaningen klaarzetten",
            value={"task": "Aanmaningen", "before_minutes": 60, "review_minutes": 10, "per": "run", "source": "playbook", "confidence": "estimated"}),
        job("aaaaaaaaaa02", "Bankmutaties inlezen", "30 7 * * 1-5", last_status="error", failure_streak=4, last_error=BANK_ERROR),
        job("aaaaaaaaaa03", "Btw-overzicht klaarzetten", "0 9 1 * *", last_status="error", failure_streak=3, last_error="Timeout"),
        job("aaaaaaaaaa04", "Inkoopfacturen inlezen en klaarzetten voor boeking", "*/30 * * * *"),
        job("aaaaaaaaaa05", "Klantverhalen verzamelen voor de nieuwsbrief", "0 10 * * 3"),
        job("aaaaaaaaaa06", "Offertes opvolgen na zeven dagen", "0 9 * * 2"),
        job("aaaaaaaaaa07", "Verlofaanvragen samenvatten", last_status="error", failure_streak=1, last_error="Timeout"),
        job("aaaaaaaaaa08", "Leveranciers controleren", "0 9 1 * *", **OFF),
    ]
    cron = home / "cron"
    (cron / "output" / "aaaaaaaaaa01").mkdir(parents=True)
    (cron / "jobs.json").write_text(json.dumps({"jobs": jobs}, indent=2, ensure_ascii=False), encoding="utf-8")
    conn = sqlite3.connect(cron / "executions.db")
    conn.execute("CREATE TABLE executions (id TEXT PRIMARY KEY, job_id TEXT NOT NULL, source TEXT NOT NULL, process_id TEXT NOT NULL, "
                 "pid INTEGER NOT NULL, process_started_at INTEGER, status TEXT NOT NULL, claimed_at TEXT NOT NULL, started_at TEXT, "
                 "finished_at TEXT, error TEXT)")
    # Four times work, twice nothing to do and one failure in the last 28 days; one run is older than that.
    for ago, status, answer in [(40, "completed", "Vijf concepten klaargezet."), (23, "completed", "Vier concepten klaargezet."),
                                (16, "completed", "Zes concepten klaargezet."), (12, "completed", "[SILENT]"), (9, "completed", "Drie concepten klaargezet."),
                                (6, "failed", None), (4, "completed", "[SILENT]"), (2, "completed", "Twee concepten klaargezet.")]:
        start = time.time() - ago * DAY
        conn.execute("INSERT INTO executions VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                     (f"run{ago}", "aaaaaaaaaa01", "s", "p", 1, None, status, _iso(start), _iso(start), _iso(start + 60), None if answer else "boom"))
        if answer:
            doc = cron / "output" / "aaaaaaaaaa01" / f"run{ago}.md"
            doc.write_text(f"# Cron Job: Concept-aanmaningen klaarzetten\n\n## Prompt\n\nDoe dit werk\n\n## Response\n\n{answer}\n", encoding="utf-8")
            os.utime(doc, (start + 55, start + 55))
    conn.commit()
    conn.close()


def tasks_in(path: Path) -> dict[str, str]:
    """Every task in a job file as its own text, fields in the order of the file."""
    return {row["id"]: json.dumps(row, ensure_ascii=False) for row in json.loads(path.read_text(encoding="utf-8"))["jobs"]}


def main() -> int:
    from playwright.sync_api import sync_playwright

    state_tmp = tempfile.TemporaryDirectory(prefix="studio-tasks-gate-")
    state = Path(state_tmp.name)
    art = Path(os.environ.get("STT_ARTIFACT_DIR") or tempfile.mkdtemp(prefix="studio-tasks-artifacts-"))
    art.mkdir(parents=True, exist_ok=True)
    home = state / "hermes-home"
    home.mkdir()
    (state / "workspace").mkdir()
    seed(home)
    seed_tasks(home)
    fake = FakeOmniRoute()
    fake.start()
    policy = state / "governance.yaml"
    policy.write_text(f"version: 1\nmode: report_only\ndefault_effect: deny\nbootstrap_admins:\n- {ADMIN}\ninstallation:\n  kind: hq\n",
                      encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")}
    for key in ("API_SERVER_KEY", "HERMES_WEBUI_PASSWORD", "PYTHONPATH", "HERMES_WEBUI_GOVERNANCE_POLICY", "SP_STUDIO_PROPOSALS"):
        env.pop(key, None)
    env.update({
        "HERMES_WEBUI_HOST": "127.0.0.1", "HERMES_WEBUI_STATE_DIR": str(state / "webui-state"),
        "HERMES_HOME": str(home), "HERMES_BASE_HOME": str(home), "HERMES_CONFIG_PATH": str(home / "config.yaml"),
        "HERMES_WEBUI_SKIP_ONBOARDING": "1",
        "HERMES_WEBUI_AGENT_DIR": str(Path(os.environ.get("HERMES_WEBUI_AGENT_DIR") or Path.home() / ".hermes/hermes-agent")),
        "HERMES_WEBUI_DEFAULT_WORKSPACE": str(state / "workspace"), "HERMES_WEBUI_GOVERNANCE_POLICY": str(policy),
        "HERMES_WEBUI_PASSWORD": PASSWORD, "HERMES_WEBUI_PASSWORD_IDENTITY": ADMIN, "HERMES_WEBUI_PREWARM": "0",
        "OMNIROUTE_URL": fake.url, "OMNIROUTE_API_KEY": "fake", "SP_VALUE_LABELER": "0",
        "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost",
    })
    own_file, bot_file = home / "cron" / "jobs.json", home / "profiles" / "finbot" / "cron" / "jobs.json"
    own_before, bot_before = tasks_in(own_file), tasks_in(bot_file)
    proc = log = page = None
    console_errors, posts = [], []
    code = 1
    try:
        proc, log, base_url = start_server(env, art)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
            ctx = browser.new_context(base_url=base_url, viewport={"width": 1440, "height": 960}, locale="nl-NL")
            assert ctx.request.post("/api/auth/login", data={"password": PASSWORD}).ok

            def post(url, body):
                answer = ctx.request.post(url, data=body)
                assert answer.ok, (url, answer.status, answer.text()[:300])
                return answer.json()

            def view(name, **params):
                answer = ctx.request.get("/api/studio/tasks", params={"view": name, **params})
                assert answer.ok, (name, answer.status, answer.text()[:300])
                return answer.json()

            def linked(kind, target):
                return [task["name"] for task in view("target", kind=kind, id=target)["tasks"]]

            def usecases():
                return ctx.request.get("/api/studio/usecases").json()["usecases"]

            def backlog():
                return ctx.request.get("/api/studio/backlog").json()["items"]

            def stk(act, scope="", **data):
                """A button of the task module by what it does and what it is about."""
                attrs = "".join(f'[data-stk-{key}="{value}"]' for key, value in data.items())
                return page.locator(f'{scope} [data-stk-act="{act}"]{attrs}').first

            def shot(name):
                page.screenshot(path=str(art / f"{name}.png"))

            def guide_points_at_something(key):
                """The feature guide marks a control that is on this screen."""
                page.evaluate("() => window.loadSynthPulseFeatureGuide()")
                assert page.evaluate("""key => window.SynthPulseFeatureTargets['webui.studio.' + key].targets
                    .some(selector => [...document.querySelectorAll(selector)].some(el => el.getClientRects().length))""", key), key

            post("/api/org/structure", {"op": "department.save", "key": "finance", "name": "Finance", "hourly_rate": 60})
            post("/api/org/structure", {"op": "team.save", "department": "finance", "name": "Debiteuren", "lead": LEAD, "members": [MEMBER]})
            books = {book["title"].split()[0]: post("/api/studio/playbook", {**book, "team": "", "visibility": "org", "status": "published"})["id"]
                     for book in BOOKS}
            reminders = post("/api/studio/usecase", {"scan_scope": "individual"})["id"]
            post("/api/studio/usecase", {"id": reminders, "title": "Debiteurenopvolging", "phase": "measure"})
            # What Studio may find ideas in: three chats about the same work, and one task from the intake.
            for week in range(1, 4):
                post("/api/session/import", {"title": f"Openstaande posten week {week}", "messages": [
                    {"role": "user", "content": f"Maak de lijst met openstaande posten van week {week}", "timestamp": time.time() - week * DAY},
                    {"role": "assistant", "content": "Dit is de lijst.", "timestamp": time.time() - week * DAY + 5}]})
            post("/api/studio/profile", {"op": "me", "role": {"title": "Controller"}, "tasks": [
                {"name": "Kasboek bijwerken", "cadence": "weekly", "minutes": 30, "tools": ["Excel"], "kind": "automate"}]})

            page = ctx.new_page()
            page.on("console", lambda m: console_errors.append(f"{m.text} {m.location.get('url', '')}") if m.type == "error" else None)
            page.on("pageerror", lambda e: console_errors.append("pageerror: " + str(e)))
            page.on("request", lambda r: posts.append(r.url.split("/api/", 1)[-1]) if r.method == "POST" and "/api/" in r.url else None)
            page.goto("/", wait_until="domcontentloaded")

            # 1. failing tasks on the home page
            failing = ".sp-today-failing"
            page.wait_for_selector(f"{failing} li", timeout=30000)
            text = page.locator(failing).inner_text()
            assert page.locator(f"{failing} li").count() == 2 and "Bankmutaties inlezen" in text and "4 keer achter elkaar mislukt" in text, text
            assert "Bankmutaties boeken" not in text and "Verlofaanvragen" not in text, text  # a colleague's task; one failure is not a streak
            guide_points_at_something("attention")
            shot("01-home")
            hide = page.locator(f'{failing} [data-today-act="hide"][data-today-job="aaaaaaaaaa03"]')
            hide.click()
            page.wait_for_selector("[data-today-undo]", timeout=10000)
            assert "Btw-overzicht klaarzetten is verborgen." in page.locator(failing).inner_text() and hide.count() == 0
            page.locator("[data-today-undo]").click()
            hide.wait_for(timeout=10000)
            hide.click()
            page.wait_for_selector("[data-today-undo]", timeout=10000)
            page.reload(wait_until="domcontentloaded")
            page.wait_for_selector(f"{failing} li", timeout=30000)
            assert page.locator(f"{failing} li").count() == 1 and hide.count() == 0
            ok("home lists the person's own failing tasks; hiding one can be undone and holds after a reload")

            sent = len(posts)
            page.locator(f'{failing} [data-today-act="repair"][data-today-job="aaaaaaaaaa02"]').click()
            page.wait_for_function("() => _currentPanel === 'chat' && /Bankmutaties inlezen/.test(document.getElementById('msg')?.value || '')", timeout=30000)
            question = page.locator("#msg").input_value()
            assert "4 keer achter elkaar" in question and "Verander nog niets" in question, question
            chat = page.evaluate("() => S.session.session_id")
            shot("02-repair")
            page.wait_for_timeout(1500)
            assert not [url for url in posts[sent:] if url.startswith("chat") and url != "chat/prewarm"], posts[sent:]
            stored = ctx.request.get("/api/session", params={"session_id": chat}).json()["session"]
            assert not [m for m in stored.get("messages") or [] if m.get("role") == "user"], stored
            assert view("attention")["total"] == 1  # asking for a repair changes nothing about the task
            page.locator("#msg").fill("")
            ok("Herstellen opens the task's chat with the question in the message box; nothing is sent")

            hub(page, "home")
            for _ in range(2):  # the second click finds the use case of the first one
                page.locator(f'{failing} [data-today-act="workout"][data-today-job="aaaaaaaaaa02"]').click()
                page.wait_for_selector("#mainStudio .st-stepper", timeout=20000)
                assert page.locator("[data-st-title]").input_value() == "Bankmutaties inlezen"
                hub(page, "home")
                page.wait_for_selector(f"{failing} li", timeout=20000)
            made = [row for row in usecases() if row["title"] == "Bankmutaties inlezen"]
            assert len(made) == 1 and linked("usecase", made[0]["id"]) == ["Bankmutaties inlezen"], made
            ok("Uitwerken in Studio makes one use case, linked to the failing task")

            # 2. the section with suggestions
            untouched = own_file.read_bytes(), bot_file.read_bytes()
            hub(page, "jobs")
            page.wait_for_function("() => /AI heeft je taken bekeken/.test(document.querySelector('.stk-ai')?.innerText || '')", timeout=30000)
            page.wait_for_timeout(1000)  # a click right after the AI changed the list is ignored: it was meant for another row
            guide_points_at_something("tasks")
            assert fake.calls.count("Koppel taken aan playbooks") == 1 and page.locator('.stk-found:has-text("ekozen door AI")').count() == 1, fake.calls
            news, purchase = '.stk-found:has-text("Klantverhalen verzamelen")', '.stk-found:has-text("Inkoopfacturen inlezen")'
            assert "Zelfde woorden" in page.locator(purchase).inner_text(), page.locator(purchase).inner_text()
            assert not linked("playbook", books["Inkoopfacturen"])  # a suggestion alone links nothing
            shot("03-suggestions")
            stk("reject", news).click()
            page.wait_for_selector("li.stk-undo", timeout=10000)
            page.locator(news).wait_for(state="detached", timeout=10000)
            stk("undo", "li.stk-undo").click()
            page.locator(news).wait_for(timeout=10000)
            stk("accept", purchase).click()
            page.locator(purchase).wait_for(state="detached", timeout=10000)
            page.wait_for_selector('[data-stk-part=linked] .stk-row:has-text("Inkoopfacturen inlezen"):has(.stk-chip:has-text("Inkoopfacturen verwerken"))', timeout=10000)
            assert linked("playbook", books["Inkoopfacturen"]) == ["Inkoopfacturen inlezen en klaarzetten voor boeking"]
            assert not linked("playbook", books["Nieuwsbrief"])
            links = json.loads((state / "webui-state" / "studio" / "tasks" / "links.json").read_text(encoding="utf-8"))
            assert [(row["job_id"], row["by"]) for row in links["links"] if row["kind"] == "playbook"] == [("aaaaaaaaaa04", ADMIN)] and not links["rejected"], links
            assert linked("playbook", books["Aanmaningen"]) == [], "the AI linked a task by itself"
            assert (own_file.read_bytes(), bot_file.read_bytes()) == untouched, "a suggestion wrote in a job file"
            hub(page, "home")
            hub(page, "jobs")
            page.wait_for_selector(".stk-ai", timeout=20000)
            shot("04-linked")
            assert fake.calls.count("Koppel taken aan playbooks") == 1, "the AI pass started a second time by itself"
            ok("the AI pass starts once; a suggestion links nothing until it is approved, refusing one can be undone, and no job file is written")

            # 3. plan a playbook
            hub(page, "playbooks")
            page.locator(f'[data-pb-open="{books["Aanmaningen"]}"]').click(timeout=15000)
            plan = stk("schedule", ".pb-toolbar")
            plan.wait_for(timeout=15000)
            guide_points_at_something("schedule")
            plan.click()
            form = page.locator(".stk-dialog")
            form.locator("[name=often]").select_option("weekly", timeout=15000)
            assert form.locator("[data-stk-words]").inner_text() == "Elke maandag om 08:00", form.locator("[data-stk-words]").inner_text()
            assert form.locator("[name=bot]").input_value() == "finbot"
            prompt = form.locator("[name=prompt]").input_value()
            assert "ouder zijn dan 30 dagen" in prompt and "Doe het niet zelf" in prompt, prompt
            shot("05-plan")
            form.locator("[type=submit]").click()
            page.wait_for_selector("[data-stk-made]", timeout=30000)
            planned = [json.loads(text) for key, text in tasks_in(own_file).items() if key not in own_before]
            assert len(planned) == 1 and planned[0]["enabled"] is False and planned[0]["name"] == "Aanmaningen versturen", planned
            assert planned[0].get("assigned_bot") == "finbot" and planned[0]["value"]["before_minutes"] == 60, planned[0]
            assert linked("playbook", books["Aanmaningen"]) == ["Aanmaningen versturen"]
            assert "staat nog uit" in form.inner_text(), form.inner_text()
            shot("06-planned")
            stk("made-on", ".stk-dialog").click()
            page.wait_for_function("() => document.querySelector('.stk-dialog h2')?.textContent === 'De taak staat aan'", timeout=15000)
            assert json.loads(tasks_in(own_file)[planned[0]["id"]])["enabled"] is True
            stk("close", ".stk-dialog footer").click()
            ok("Plan dit in prepares one paused task, linked and assigned; a separate click switches it on")

            # 4. unlink and undo
            panel = "[data-stk-panel=playbook]"
            untouched = own_file.read_bytes(), bot_file.read_bytes()
            stk("unlink", panel, job=planned[0]["id"]).click()
            page.wait_for_selector(f"{panel} .stk-undo", timeout=10000)
            assert linked("playbook", books["Aanmaningen"]) == [] and page.locator(f"{panel} .stk-row").count() == 0
            stk("undo", panel).click()
            page.wait_for_selector(f"{panel} .stk-row", timeout=10000)
            assert linked("playbook", books["Aanmaningen"]) == ["Aanmaningen versturen"]
            ok("a task can be unlinked on the playbook, and that can be undone")

            # 5. "Hoort bij" on the task screen
            stk("open", panel, job=planned[0]["id"]).click()
            row = page.locator("#mainTasks [data-stk-jobrow]")
            row.wait_for(timeout=20000)
            assert "Hoort bij" in row.inner_text() and "Aanmaningen versturen" in row.inner_text(), row.inner_text()
            row.scroll_into_view_if_needed()
            shot("07-task-screen")
            stk("target", "#mainTasks [data-stk-jobrow]").click()
            page.wait_for_function("() => _currentPanel === 'studio' && document.querySelector('.pbx-hero h2')?.textContent === 'Aanmaningen versturen'", timeout=20000)
            hub(page, "jobs")
            page.locator("[data-stk-rest] summary").click(timeout=20000)
            page.locator("[data-stk-find-rest]").fill("offertes")
            stk("open", "[data-stk-rest]", job="aaaaaaaaaa06").click()
            page.wait_for_function("() => /Nog geen playbook/.test(document.querySelector('#mainTasks [data-stk-jobrow]')?.innerText || '')", timeout=20000)
            stk("pick-target", "#mainTasks [data-stk-jobrow]").click()
            page.locator("[data-stk-find]").fill("nieuwsbrief")
            page.locator(f'.stk-option[data-stk-value="playbook:{books["Nieuwsbrief"]}"]').click(timeout=15000)
            page.wait_for_function("() => /Nieuwsbrief maken/.test(document.querySelector('#mainTasks [data-stk-jobrow]')?.innerText || '')", timeout=15000)
            assert linked("playbook", books["Nieuwsbrief"]) == ["Offertes opvolgen na zeven dagen"]
            stk("unlink", "#mainTasks [data-stk-jobrow]").click()
            page.wait_for_function("() => /Nog geen playbook/.test(document.querySelector('#mainTasks [data-stk-jobrow]')?.innerText || '')", timeout=15000)
            assert linked("playbook", books["Nieuwsbrief"]) == []
            assert (own_file.read_bytes(), bot_file.read_bytes()) == untouched, "linking wrote in a job file"
            ok("the task screen shows Hoort bij, opens the playbook, and links and unlinks without touching the task")

            # 6. ideas for the backlog
            hub(page, "backlog")
            idea, intake = '.stp-row:has-text("Openstaande posten elke maandag klaarzetten")', '.stp-row:has-text("Kasboek bijwerken")'
            page.locator("[data-stp-show]").click(timeout=30000)  # what the search finds waits behind this line
            page.wait_for_selector(idea, timeout=30000)
            assert "Uit 3 van je gesprekken" in page.locator(idea).inner_text() and "Uit je eigen werk" in page.locator(intake).inner_text()
            guide_points_at_something("proposals")
            assert backlog() == []  # nobody else sees an idea before it is kept
            page.locator("[data-stp-team]").select_option(TEAM)
            assert "Iedereen in Debiteuren" in page.locator(".stp-audience").inner_text()
            shot("08-proposals")
            page.locator(f"{idea} [data-stp-keep]").click()
            page.wait_for_selector('.bl-item:has-text("Openstaande posten elke maandag klaarzetten")', timeout=15000)
            assert [(row["title"], row["team"]) for row in backlog()] == [("Openstaande posten elke maandag klaarzetten", TEAM)], backlog()
            assert page.locator(idea).count() == 0
            page.locator(f"{intake} [data-stp-drop]").click()
            page.locator("[data-stp-undo]").click(timeout=10000)
            page.locator(f"{intake} [data-stp-drop]").click(timeout=10000)
            page.wait_for_selector("[data-stp-undo]", timeout=10000)
            page.reload(wait_until="domcontentloaded")
            hub(page, "backlog")
            page.wait_for_selector(".bl-item", timeout=20000)
            assert view("proposals")["items"] == [] and page.locator(".stp-row").count() == 0 and len(backlog()) == 1
            assert fake.calls.count("Haal verbeterideeen uit terugkerend werk") == 1, fake.calls
            ok("ideas from own chats and the intake: one kept for a team, one dropped, undone and dropped for good")

            # 7. the real return in the Measure step
            assert ctx.request.get("/api/management/overview?period=28").ok  # collects the runs of the engine into the ledger
            ledger = sqlite3.connect(f"file:{state / 'webui-state' / 'value' / 'value.db'}?mode=ro", uri=True)
            counted = dict(ledger.execute("SELECT COALESCE(outcome, status), COUNT(*) FROM runs WHERE job_id='aaaaaaaaaa01' GROUP BY 1"))
            ledger.close()
            assert counted == {"work": 5, "quiet": 2, "failed": 1}, counted
            hub(page, "usecases")
            page.locator(f'[data-st-open="{reminders}"]').click(timeout=15000)
            panel = "[data-stk-panel=usecase]"
            stk("pick-task", panel).click(timeout=20000)
            page.locator("[data-stk-find]").fill("concept-aanmaningen")
            page.locator('.stk-option[data-stk-value="aaaaaaaaaa01"]').click(timeout=15000)
            page.wait_for_selector(".stk-tiles", timeout=15000)
            guide_points_at_something("return")
            tiles = [" ".join(t.split()) for t in page.locator(".stk-tiles .pbx-tile").all_inner_texts()]
            assert [t.lower() for t in tiles] == ["keer gewerkt 4 2 keer niets te doen", "tijd bespaard 3,3 uur schatting", "mislukt 1 laatste 28 dagen"], tiles
            shot("09-measure")
            before = json.loads(tasks_in(own_file)["aaaaaaaaaa01"])
            stk("guess", panel, answer="yes").click()
            page.wait_for_function("() => /bevestigd/i.test(document.querySelector('.stk-tiles')?.innerText || '')", timeout=15000)
            confirmed = json.loads(tasks_in(own_file)["aaaaaaaaaa01"])
            assert confirmed.pop("value")["confidence"] == "confirmed" and before.pop("value") and confirmed == before, confirmed
            ok("Meten counts four working runs, 3,3 hours, two quiet runs and one failure from the ledger; confirming changes only the value")

            # 8. English, and a narrow screen
            page.evaluate("() => { document.documentElement.lang = 'en'; SPStudio.setTab('jobs'); }")
            page.wait_for_selector("[data-stk-part=linked] .stk-row", timeout=20000)
            assert "Belong" in page.locator("#mainStudio").inner_text() or "Not linked" in page.locator("#mainStudio").inner_text()
            page.evaluate("() => { document.documentElement.lang = 'nl'; }")
            page.set_viewport_size({"width": 390, "height": 844})
            page.evaluate("() => SPStudio.setTab('jobs')")
            page.wait_for_selector("[data-stk-part=linked] .stk-row", timeout=20000)
            page.locator("[data-stk-rest] summary").click()
            overflow = page.evaluate("() => { const b = document.querySelector('#mainStudio .main-view-body'); return Math.max(b.scrollWidth - b.clientWidth, document.documentElement.scrollWidth - innerWidth); }")
            small = page.evaluate("""() => [...document.querySelectorAll('#mainStudio [data-stk-act]')].filter(b => b.offsetParent)
                .filter(b => Math.min(b.getBoundingClientRect().height, b.getBoundingClientRect().width) < 43.5).map(b => b.outerHTML.slice(0, 120))""")
            assert overflow <= 0 and not small, (overflow, small[:3])
            shot("10-narrow")
            ok("the section reads in English and fits a narrow screen with buttons of touch size")

            own_after, bot_after = tasks_in(own_file), tasks_in(bot_file)
            changed = [key for key, text in own_before.items() if own_after.get(key) != text]
            assert changed == ["aaaaaaaaaa01"] and set(own_after) - set(own_before) == {planned[0]["id"]} and bot_after == bot_before, (changed, set(own_after))
            ours = [error for error in console_errors if not error.endswith(NOT_HERE)]
            assert not ours, ours
            ok("every other task in both job files is the same text as before; no console errors")
            browser.close()
        code = 0
    except Exception as exc:
        print("FAIL " + repr(exc)[:1500], flush=True)
        if page is not None:
            try:
                page.screenshot(path=str(art / "failure.png"), full_page=True)
            except Exception:
                pass
        print("console errors:", console_errors[-8:])
    finally:
        if proc is not None:
            _terminate_process(proc)
        if log is not None:
            log.close()
        print("artifacts:", art)
        state_tmp.cleanup()
    return code


if __name__ == "__main__":
    sys.exit(main())
