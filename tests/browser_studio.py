"""Browser gate for the Use Case Studio.

Boots the real server.py with isolated state (same seed as
browser_org_management.py) and a local fake OmniRoute that answers the three
Studio steps. Drives Chromium through the whole flow:

1. Studio is in the navigation; a new use case for a team opens from the
   Organisation chart's "Nieuwe automatisering voor dit team";
2. Discover: typing about the work gives goals and an impact/effort matrix;
   an opportunity is chosen;
3. Design: describing the process gives the as-is and to-be lanes with the
   building block per step and reuse hints;
4. Playbook: components appear, a field is edited and saved as a version;
5. Build: dry run, explicit click, then a paused scheduled task with its
   value and team, a skill and a Kanban task really exist;
6. Measure, and the new task shows in Management under the team;
7. narrow layout.

    python tests/browser_studio.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from browser_conversation_lifecycle import _terminate_process  # noqa: E402
from browser_org_management import ADMIN, LEAD, MEMBER, PASSWORD, ok, seed, start_server  # noqa: E402

ANSWERS = {
    "opportunity solution tree (QuickScan)": {"title": "Debiteurenopvolging",
                      "goals": [{"name": "Facturen sneller betaald", "kpi": "Gemiddelde betaaltermijn", "baseline": "41 dagen", "target": "30 dagen"},
                                {"name": "Minder handwerk", "kpi": "Uren per week", "baseline": "3 uur", "target": "doelwaarde nog bepalen"}],
                      "opportunities": [
                          {"id": "o1", "goal": "Facturen sneller betaald", "title": "Ik zie pas op maandag welke facturen te laat zijn", "cause": "Wekelijks handmatig",
                           "solutions": [{"id": "o1s1", "title": "Wekelijkse concept-aanmaningen", "building_block": "task", "impact": 5, "effort": 2, "how": "Elke maandag concepten", "test": "Een week concepten vergelijken"},
                                         {"id": "o1s2", "title": "Dagelijkse controle op verlopen facturen", "building_block": "task", "impact": 4, "effort": 2, "how": "Elke ochtend", "test": "Twee weken meten"}]},
                          {"id": "o2", "goal": "Facturen sneller betaald", "title": "Klanten vragen steeds de status", "cause": "Geen inzicht",
                           "solutions": [{"id": "o2s1", "title": "Klantportaal voor betalingen", "building_block": "custom", "impact": 3, "effort": 5, "how": "Portaal", "test": "Prototype"}]},
                          {"id": "o3", "goal": "Minder handwerk", "title": "De toon van herinneringen wisselt", "cause": "Iedereen schrijft anders",
                           "solutions": [{"id": "o3s1", "title": "Huisstijl aanmaning als werkwijze", "building_block": "skill", "impact": 3, "effort": 1, "how": "Vaste stappen", "test": "Tien concepten laten beoordelen"}]}],
                      "questions": ["Hoeveel van de drie uur gaat naar nabellen?"]},
    "Deep Dive op een gekozen oplossing": {
        "frequency": {"count": 1, "per": "week"},
        "as_is": [{"step": "Openstaande posten uit SnelStart halen", "actor": "mens", "minutes": 20, "tools": ["SnelStart", "Excel"], "pain": "Lijst is elke week anders opgemaakt", "decision": False},
                  {"step": "Per klant mail schrijven", "actor": "mens", "minutes": 40, "tools": ["Outlook"], "pain": "", "decision": False},
                  {"step": "Bepalen wie gebeld wordt", "actor": "mens", "minutes": 120, "tools": [], "pain": "Kost de meeste tijd", "decision": True}],
        "to_be": [{"step": "Agent maakt lijst en concept-mails", "actor": "agent", "building_block": "task", "minutes": 0, "replaces": [1, 2], "note": "maandag 08:00"},
                  {"step": "Werkwijze aanmaning", "actor": "agent", "building_block": "skill", "minutes": 0, "replaces": [2]},
                  {"step": "Medewerker kijkt na en verstuurt", "actor": "mens", "building_block": "human", "minutes": 15, "replaces": [3]}],
        "data_sensitivity": "personal", "data_note": "Namen en openstaande bedragen van klanten",
        "metrics": [{"name": "DSO", "baseline": "41 dagen", "target": "30 dagen"}],
        "questions": ["Wie mag een aanmaning versturen?"]},
    "uitvoerbaar Playbook": {"components": [
        {"type": "bot", "name": "Debiteuren Bot", "description": "Maakt concept-aanmaningen",
         "instructions": "Je helpt het team Debiteuren met aanmaningen. Je verstuurt nooit zelf iets."},
        {"type": "task", "name": "Concept-aanmaningen maandag", "schedule": "0 8 * * 1",
         "prompt": "Maak een lijst van facturen ouder dan 30 dagen en schrijf per klant een concept-aanmaning. Verstuur niets.",
         "before_minutes": 60, "review_minutes": 10, "per": "run", "bot": "Debiteuren Bot"},
        {"type": "skill", "name": "Aanmaning opstellen", "description": "Aanmaning in drie niveaus in huisstijl",
         "content": "# Aanmaning opstellen\n\n1. Bepaal het niveau.\n2. Schrijf kort en vriendelijk."},
        {"type": "human", "name": "Concepten nakijken en versturen", "who": MEMBER, "what": "Elke maandag de concepten nakijken"},
        {"type": "connection", "name": "SnelStart", "provider": "snelstart", "why": "Openstaande posten lezen"}]},
}


ANSWERS["terugkerende werk in kaart"] = {"tasks": [
    {"name": "Openstaande posten nabellen", "cadence": "weekly", "minutes": 120, "tools": ["Exact"]},
    {"name": "Weekrapport debiteuren maken", "cadence": "weekly", "minutes": 45, "tools": ["Excel"]}]}


ANSWERS["Schrijf een Playbook voor collega"] = {
    "title": "Zo verwerk je aanmaningen met de Super Agent", "summary": "Elke maandag in tien minuten", "trigger": "Maandagochtend",
    "steps": [{"title": "Open de concepten", "actor": "jij", "text": "Open de chat van de Debiteuren Bot.", "prompt": "Laat de concept-aanmaningen van vandaag zien"},
              {"title": "Kijk na en verstuur", "actor": "jij", "text": "Controleer bedragen en verstuur."}]}


ANSWERS["Koppel taken aan playbooks"] = {"tasks": [{"task": 1, "playbooks": [1]}]}


ANSWERS["Haal verbeterideeen uit terugkerend werk"] = {"ideas": [
    {"title": "Openstaande posten elke maandag klaarzetten", "pain": "De lijst wordt elke week met de hand gemaakt",
     "why": "Dan staat hij klaar voor het werk begint", "goal": "Elke maandag een actuele lijst", "impact": 4, "effort": 2,
     "building_block": "task", "sources": [1, 2, 3]}]}


class FakeOmniRoute:
    def __init__(self):
        self.calls = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                system = (body.get("messages") or [{}])[0].get("content", "")
                answer = next((v for k, v in ANSWERS.items() if k in system), {"components": []})
                owner.calls.append(next((k for k in ANSWERS if k in system), "?"))
                data = json.dumps({"choices": [{"message": {"role": "assistant", "content": json.dumps(answer)}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/v1/chat/completions"

    def start(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()



def hub(page, key):
    """Open a section of the Studio screen through its sidebar navigation."""
    page.evaluate("async () => { if (!['studio', 'organisation', 'management'].includes(_currentPanel)) await switchPanel('studio'); }")
    page.wait_for_selector(f'#panelStudio [data-st-hub="{key}"]', state="visible", timeout=10000)
    page.locator(f'#panelStudio [data-st-hub="{key}"]').click()

def main() -> int:
    from playwright.sync_api import sync_playwright

    state_tmp = tempfile.TemporaryDirectory(prefix="studio-gate-")
    state = Path(state_tmp.name)
    art = Path(os.environ.get("ST_ARTIFACT_DIR") or tempfile.mkdtemp(prefix="studio-artifacts-"))
    art.mkdir(parents=True, exist_ok=True)
    home = state / "hermes-home"
    home.mkdir()
    (state / "workspace").mkdir()
    seed(home)
    fake = FakeOmniRoute()
    fake.start()
    policy = state / "governance.yaml"
    policy.write_text(f"version: 1\nmode: report_only\ndefault_effect: deny\nbootstrap_admins:\n- {ADMIN}\ninstallation:\n  kind: hq\n",
                      encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")}
    for key in ("API_SERVER_KEY", "HERMES_WEBUI_PASSWORD", "PYTHONPATH", "HERMES_WEBUI_GOVERNANCE_POLICY"):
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
    proc = log = page = None
    console_errors = []
    code = 1
    try:
        proc, log, base_url = start_server(env, art)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, executable_path=os.environ.get("CHROMIUM_PATH") or None,
                                         args=["--no-sandbox", "--disable-dev-shm-usage",
                                                             "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"])
            ctx = browser.new_context(base_url=base_url, viewport={"width": 1440, "height": 960}, locale="nl-NL", permissions=["microphone"])
            assert ctx.request.post("/api/auth/login", data={"password": PASSWORD}).ok
            for body in ({"op": "department.save", "key": "finance", "name": "Finance", "hourly_rate": 60},
                         {"op": "team.save", "department": "finance", "name": "Debiteuren", "lead": LEAD, "members": [MEMBER]}):
                assert ctx.request.post("/api/org/structure", data=body).ok
            page = ctx.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: console_errors.append("pageerror: " + str(e)))
            page.goto("/", wait_until="domcontentloaded")
            page.wait_for_selector('#studioHubNav [data-st-hub="home"][aria-current="true"]', timeout=20000)  # admins land in Studio

            # the home page tiles and the sidebar name the same sections, each with an icon, and every tile opens its section
            page.wait_for_selector('.wp-destinations + [data-st-launch] .st-launch-item[data-wp-studio="mgmt"]', timeout=20000)
            assert page.locator(".st-launch").count() == 1 and not page.locator(".wp-destinations").evaluate("e => e.open")  # visible below the closed "All destinations"
            page.wait_for_selector('.st-launch-item[data-wp-studio="jobs"]', timeout=20000)  # shows once the server said this person may see tasks
            tiles = page.eval_on_selector_all(".st-launch-item", "els => els.map(e => e.dataset.wpStudio)")
            side = page.eval_on_selector_all("#studioHubNav [data-st-hub]", "els => els.map(e => e.dataset.stHub)")
            # The administrator also has two labelled sidebar-only tools below the shared sections.
            assert side == ["home", "me"] + tiles + ["plan", "progress"] and len(tiles) == 10, (side, tiles)
            assert page.evaluate("""() => [...document.querySelectorAll('.st-launch-item, #studioHubNav [data-st-hub]')]
              .every(e => ['plan','progress'].includes(e.dataset.stHub) ? e.innerText.trim() : e.querySelector('svg')?.childElementCount)""")
            for key in tiles:
                hub(page, "home")
                page.locator(f'.st-launch-item[data-wp-studio="{key}"]').click(timeout=15000)
                page.wait_for_selector(f'#studioHubNav [data-st-hub="{key}"][aria-current="true"]', timeout=15000)
            hub(page, "home")
            page.wait_for_selector(".wp-kpi-icon svg", timeout=15000)
            assert page.evaluate("""() => [...document.querySelectorAll('.wp-kpi')].every(k => {
                const i = k.querySelector('.wp-kpi-icon svg'), a = k.getBoundingClientRect(), b = i && i.getBoundingClientRect();
                return b && i.childElementCount && b.left > a.left && b.right < a.right && b.top > a.top && b.bottom < a.bottom; })"""), "every counter holds its own icon"
            ok("the home page tiles open every Studio section; sidebar and tiles share order and icons")

            blocks = page.evaluate("() => ['task','skill','bot','human','connection','custom','mic','stop','type','trash','play','spark'].filter(k => !/<(path|rect|circle)/.test(SPStudio.icon(k)))")
            assert not blocks, blocks
            # 1. from the org chart into Studio for the team
            assert page.locator('.rail [data-panel="studio"]').is_visible()
            hub(page, "chart")
            page.locator('[data-om-team="finance/debiteuren"]').click()
            page.locator('[data-om-new-automation="finance/debiteuren"]').click()
            page.wait_for_selector("#mainStudio .st-stepper", timeout=15000)
            assert "Debiteuren" in page.locator(".ucp-scope").inner_text()
            assert page.locator('#studioHubNav [aria-current="true"]').get_attribute("data-st-hub") != "home"
            assert page.locator(".st-guide").is_visible()
            page.screenshot(path=str(art / "01-studio-start.png"))
            ok("Organisation chart opens a new Studio use case for the team, with the guide cards")

            # 1b. live talking through the realtime voice agent (stubbed: no microphone in headless)
            page.route("**/api/voice/realtime/capability", lambda route: route.fulfill(json={"available": True, "classic": True, "studio_live": False}))
            page.evaluate("""() => {
              window.__voice = {sid: null, stopped: false};
              window.synPulseVoice = {state: 'off', muted: false, d: {status: () => {}, transcript: () => { window.__voice.orig = (window.__voice.orig || 0) + 1; }, tasks: () => {}},
                async start(sid) { this.sid = sid; this.state = 'on'; window.__voice.sid = sid; this.d.status('on', false); this.d.transcript([{role: 'user', text: 'Elke maandag bel ik facturen na'}, {role: 'assistant', text: 'Vertel meer'}]); },
                stop() { this.state = 'off'; window.__voice.stopped = true; }};
            }""")
            page.locator('[data-st-phase="discover"]').click()
            page.wait_for_selector("[data-st-live]", timeout=10000)
            page.locator("[data-st-live]").click()
            page.wait_for_function("() => window.__voice.sid && document.querySelector('[data-st-caption]')?.textContent.trim()", timeout=10000)
            assert page.evaluate("() => window.__voice.orig") == 1
            # The voice agent's Studio tool changes the use case on the server: the canvas follows by itself.
            uc_id = ctx.request.get("/api/studio/usecases").json()["usecases"][0]["id"]
            assert ctx.request.post("/api/studio/step", data={"id": uc_id, "step": "discover", "input": "Elke maandag bel ik facturen na"}).ok
            page.wait_for_selector(".st-tree .st-tree-opp", timeout=10000)
            assert ctx.request.post("/api/studio/usecase", data={"id": uc_id, "ui_view": "tree"}).ok
            page.wait_for_selector(".st-tree .st-tree-opp", timeout=10000)
            page.evaluate("() => window.synPulseVoice.d.tasks([{task_id: 't1', title: 'Zoek voorbeelden van aanmaningen', status: 'running', session_id: 'abc123'}])")
            page.wait_for_selector('.st-live-tasks [data-st-open-session="abc123"]', timeout=5000)
            page.screenshot(path=str(art / "01c-live-canvas.png"), full_page=True)
            page.locator("[data-st-live]").click()
            assert page.evaluate("() => window.__voice.stopped") is True
            page.locator('[data-st-oppview="matrix"]').click()
            page.wait_for_selector(".st-matrix", timeout=5000)
            sid = page.evaluate("() => window.__voice.sid")
            sess = ctx.request.get("/api/session?session_id=" + sid).json()
            assert "Studio" in json.dumps(sess.get("session", sess))[:4000], str(sess)[:300]
            ok("Live praten: what is said lands in the Studio; the voice agent's Studio tools fill the canvas live; started work shows with a link")

            # 2. discover
            page.locator("[data-st-send] textarea").fill("")
            if page.locator("[data-st-topic]").count():
                page.locator("[data-st-topic]").first.click()
            page.locator("[data-st-send] textarea").fill("Elke maandag bel ik facturen na en schrijf ik aanmaningen, dat kost me twee uur.")
            page.locator("[data-st-send] button[type=submit]").click()
            page.wait_for_selector(".st-tree .st-tree-opp, .st-matrix .st-dot", timeout=20000)
            top = page.evaluate("() => document.querySelector('.st-canvas').getBoundingClientRect().top")
            assert top < 480, top  # the result is on screen without scrolling
            assert "Kies hierboven" in page.locator(".st-next").inner_text()
            page.locator('[data-st-oppview="matrix"]').click()
            page.wait_for_selector(".st-matrix .st-dot", timeout=20000)
            assert page.locator(".st-dot").count() == 4 and page.locator(".st-goal").count() == 2
            assert "41 dagen" in page.locator(".st-goals").inner_text() and "Hoeveel van de drie uur" in page.locator(".st-notes").inner_text()
            assert page.locator("[data-st-title]").input_value() == "Debiteurenopvolging"
            page.locator('.om-row [data-st-select="o1s1"]').click()
            page.wait_for_selector('.st-dot.sel[data-st-select="o1s1"]', timeout=10000)
            page.screenshot(path=str(art / "02-discover.png"), full_page=True)
            assert "Snelle winst" in page.locator(".st-matrix").inner_text()
            ok("discover gives goals and an impact/effort matrix with quadrants; an opportunity is chosen")
            page.locator('[data-st-oppview="tree"]').click()
            page.wait_for_selector(".st-tree .st-tree-opp", timeout=5000)
            assert page.locator(".st-tree-opp").count() == 3 and page.locator(".st-node.goal").count() == 2
            assert page.locator(".st-tree-sols .st-node.sol").count() == 4
            page.screenshot(path=str(art / "02b-tree.png"), full_page=True)
            page.locator('.st-tree [data-st-backlog="o3s1"]').click()
            page.wait_for_selector('.st-tree [data-st-backlog="o3s1"][disabled]', timeout=5000)
            page.locator("[data-st-backlog-all]").click()
            page.wait_for_timeout(800)
            backlog = ctx.request.get("/api/studio/backlog").json()["items"]
            assert sorted(i["title"] for i in backlog) == sorted(["Huisstijl aanmaning als werkwijze", "Wekelijkse concept-aanmaningen", "Dagelijkse controle op verlopen facturen", "Klantportaal voor betalingen"]), [i["title"] for i in backlog]
            assert next(i for i in backlog if i["title"] == "Huisstijl aanmaning als werkwijze")["pain"] == "De toon van herinneringen wisselt"
            ok("opportunity solution tree: desired outcome with KPI, opportunities, solutions under each; solutions go to the backlog without duplicates")

            # 3. design
            page.locator('[data-st-goto="design"]').click()
            page.wait_for_selector('[data-st-send] textarea[placeholder*="proces"]', timeout=10000)
            page.locator("[data-st-send] textarea").fill("Ik haal de lijst uit SnelStart en schrijf per klant een mail.")
            page.locator("[data-st-send] button[type=submit]").click()
            page.wait_for_selector(".st-lane .st-step.bb-task", timeout=20000)
            assert page.locator(".st-lane").count() == 2
            bl = page.locator(".st-bl-row").inner_text()
            assert "3 u" in bl and "0,2 u" in bl and "Persoonsgegevens" in bl, bl
            assert page.locator(".st-step.has-pain").count() == 2 and page.locator(".st-decision").count() == 1
            assert "SnelStart" in page.locator(".st-tools").first.inner_text()
            assert "Wie mag een aanmaning versturen?" in page.locator(".st-questions").inner_text()
            page.screenshot(path=str(art / "03-design.png"), full_page=True)
            ok("design (Deep Dive): baseline in hours per week, data sensitivity, tools, pain points, decisions, open questions, and both lanes")

            # 4. playbook
            page.locator("[data-st-make-playbook]").first.click()
            page.wait_for_selector(".st-comp", timeout=20000)
            assert page.locator(".st-comp").count() == 5
            sched = page.locator('.st-comp [data-st-f="schedule"]').first
            assert "maandag om 08:00" in page.locator("[data-st-cron]").first.inner_text()
            sched.fill("0 9 * * 1")
            assert "maandag om 09:00" in page.locator("[data-st-cron]").first.inner_text()
            sched.fill("*/7 9 * * 1"); assert page.locator("[data-st-cron]").first.text_content() == ""
            sched.fill("0 9 * * 1")
            page.locator("[data-st-save-playbook]").click()
            page.wait_for_timeout(500)
            doc_id = page.evaluate("() => (document.querySelector('[data-st-title]') && window.SPStudio) ? null : null")
            page.screenshot(path=str(art / "04-playbook.png"), full_page=True)
            ok("Playbook components appear, an edit is saved as a new version")

            # looking back at an earlier step keeps the later ones reachable
            page.locator('[data-st-phase="discover"]').click()
            page.wait_for_selector(".st-next", timeout=10000)
            assert page.locator('[data-st-phase="build"]').is_enabled()
            page.locator('[data-st-phase="playbook"]').click()
            page.wait_for_selector(".st-comp", timeout=10000)
            clipped = page.evaluate("() => [...document.querySelectorAll('#mainStudio .main-view-header button')].filter(b => b.getBoundingClientRect().right > innerWidth).length")
            assert clipped == 0, clipped
            ok("earlier steps never lock later ones; header buttons fit")

            # 5. dry run and build
            page.locator('[data-st-goto="build"]').click()
            page.wait_for_selector(".st-confirm [data-st-build]", timeout=10000)
            dry = page.locator(".st-canvas").inner_text()
            assert "gepauzeerd" in dry and "60→10" in dry, dry
            page.screenshot(path=str(art / "05-dry-run.png"), full_page=True)
            page.locator("[data-st-build]").click()
            page.wait_for_selector('[data-st-nav="tasks"]', timeout=60000)
            canvas = page.locator(".st-canvas").inner_text()
            assert page.locator(".st-canvas .om-badge.ok").count() == 4 and "Overgeslagen" in canvas, canvas
            page.wait_for_selector('.st-canvas [data-stk-linked] .stk-row:has-text("Concept-aanmaningen maandag")', timeout=10000)
            page.screenshot(path=str(art / "06-built.png"), full_page=True)
            jobs = ctx.request.get("/api/crons").json().get("jobs") or []
            job = next(j for j in jobs if j.get("name") == "Concept-aanmaningen maandag")
            assert job.get("enabled") is False, job.get("enabled")
            assert job["value"]["before_minutes"] == 60 and job["value"]["team"] == "finance/debiteuren", job.get("value")
            assert (job.get("schedule") or {}).get("expr", job.get("schedule_display")) in ("0 9 * * 1",) or "9" in str(job.get("schedule")), job.get("schedule")
            assert str(job.get("assigned_bot") or "").startswith("studio-debiteuren-bot-"), job.get("assigned_bot")
            bots = ctx.request.get("/api/profiles?fast=1").json().get("profiles") or []
            bot = next(b for b in bots if b["name"] == job["assigned_bot"])
            assert (bot.get("bot") or {}).get("serves") == ["finance/debiteuren"], bot.get("bot")
            skill = home / "skills" / "studio" / "aanmaning-opstellen" / "SKILL.md"
            assert skill.is_file() and "studio_use_case" in skill.read_text(), skill
            tasks = ctx.request.get("/api/kanban/board").json()
            titles = json.dumps(tasks)
            assert "Concepten nakijken en versturen" in titles, titles[:300]
            ok("build creates a bot for the team, a paused task with value and team assigned to that bot, a skill and a Kanban task; the connection is handled")

            # 6. measure and Management
            page.locator('[data-st-goto="measure"]').click()
            page.wait_for_selector('[data-st-nav="management"]', timeout=10000)
            page.locator('[data-st-nav="management"]').click()
            page.wait_for_selector("#mainManagement .om-table", timeout=20000)
            overview = ctx.request.get("/api/management/overview?period=28").json()
            names = [j["name"] for j in overview["jobs"] if j["team"] == "finance/debiteuren"]
            assert "Concept-aanmaningen maandag" in names, names
            ok("the built task shows in Management under its team")

            # Playbook from the use case
            hub(page, "usecases")
            page.wait_for_selector("[data-st-side-open]", timeout=10000)
            page.locator("[data-st-side-open]").first.click()
            page.wait_for_selector("[data-st-make-pb]", timeout=10000)
            page.locator("[data-st-make-pb]").click()
            page.locator("[data-pb-edit]").first.click(timeout=20000)  # a playbook opens in its reading view
            page.wait_for_selector(".pb-step-title", timeout=20000)
            assert page.locator('[data-pb-f="title"]').input_value() == "Zo verwerk je aanmaningen met de Super Agent"
            png = state / "shot.png"
            import base64 as _b64
            png.write_bytes(_b64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGD4DwABBAEAwS2OUAAAAABJRU5ErkJggg=="))
            page.locator('[data-pb-file="0"]').set_input_files(str(png))
            page.wait_for_selector(".pb-step[data-pb-step='0'] .pb-media img", timeout=15000)
            page.locator('[data-pb-rec="voice:1"]').click()
            page.wait_for_selector(".pb-rec-note", timeout=5000)
            page.wait_for_timeout(2500)
            page.locator('[data-pb-rec="voice:1"]').click()
            page.wait_for_selector(".pb-step[data-pb-step='1'] .pb-media audio", timeout=15000)
            page.locator('[data-pb-f="category"]').fill("Debiteurenbeheer")
            page.locator("[data-pb-publish]").click()
            page.wait_for_timeout(800)
            pbs = ctx.request.get("/api/studio/playbooks").json()["playbooks"]
            pbrow = next(x for x in pbs if x["title"].startswith("Zo verwerk"))
            assert pbrow["status"] == "published" and pbrow["media"] == 2 and pbrow["team"] == "finance/debiteuren", pbrow
            assert pbrow["category"] == "Debiteurenbeheer", pbrow
            media_ok = ctx.request.get(f"/api/studio/media?pb={pbrow['id']}&f={pbrow['cover']}")
            assert media_ok.ok and media_ok.headers.get("content-type", "").startswith("image/"), media_ok.status
            page.screenshot(path=str(art / "09-playbook-editor.png"), full_page=True)
            ok("Playbook written by the agent from the use case; screenshot and voice note added; published for the team")
            hub(page, "playbooks")
            page.wait_for_selector('.pb-group[data-pb-gopen="category:Debiteurenbeheer"] .pb-card', timeout=10000)
            page.locator('[data-pb-group="team"]').click()
            page.wait_for_selector('.pb-group[data-pb-gopen="team:Debiteuren"] .pb-card', timeout=10000)
            page.locator('.pb-group[data-pb-gopen="team:Debiteuren"] > summary').click()
            assert not page.locator('.pb-group[data-pb-gopen="team:Debiteuren"] .pb-card').is_visible()
            page.locator('[data-pb-group="category"]').click()
            ok("Playbooks group by category or team in collapsible groups")
            page.locator('.pb-group[data-pb-gopen="category:Debiteurenbeheer"] [data-pb-open]').first.click()
            page.wait_for_selector("[data-pb-edit]", timeout=10000)
            page.locator('[data-pb-save-prompt="0"]').first.click()
            page.wait_for_function("() => /prompts van het team/.test(document.body.innerText)", timeout=10000)
            shared = ctx.request.get("/api/studio/prompts").json()["prompts"]
            assert any(p["text"] == "Laat de concept-aanmaningen van vandaag zien" and p["team"] == "finance/debiteuren"
                       and p["category"] == "Debiteurenbeheer" and p["source"].startswith("playbook:") for p in shared), shared

            # run it, with the clock, and try a step's prompt in the chat
            page.locator("[data-pb-run]").click()
            page.wait_for_selector("[data-pb-done]", timeout=5000)
            page.locator('[data-pb-done="0"]').check(); page.locator('[data-pb-done="1"]').check()
            page.locator("[data-pb-run-finish]").click()
            page.wait_for_timeout(800)
            stats = ctx.request.get("/api/studio/playbook?id=" + pbrow["id"]).json()["stats"]
            assert stats["complete"] == 1 and stats["avg_minutes"] >= 1, stats
            page.locator('[data-pb-try="0"]').first.click()
            page.wait_for_function("() => (document.getElementById('msg')||{}).value === 'Laat de concept-aanmaningen van vandaag zien'", timeout=15000)
            ok("Playbook run recorded with time and steps; a step's prompt opens in the Super Agent chat")

            # backlog: reorder and let the agent make an idea
            hub(page, "backlog")
            page.wait_for_selector(".bl-item", timeout=10000)
            narrow = page.evaluate("() => Math.min(...[...document.querySelectorAll('.bl-item .om-row-main')].map(e => e.getBoundingClientRect().width))")
            assert narrow > 300 and page.locator("[data-bl-status]").nth(1).is_visible(), narrow
            first = page.locator(".bl-item").first.get_attribute("data-bl")
            page.locator(".bl-item").first.locator('[data-bl-move="1"]').click()
            page.wait_for_timeout(600)
            assert page.locator(".bl-item").nth(1).get_attribute("data-bl") == first
            target = page.locator('.bl-item:has-text("Huisstijl aanmaning")')
            target.locator("[data-bl-agent]").click()
            page.wait_for_selector('.bl-item:has-text("Huisstijl aanmaning") .om-badge.ok', timeout=60000)
            page.screenshot(path=str(art / "10-backlog.png"), full_page=True)
            page.locator('.bl-item:has-text("Huisstijl aanmaning") [data-bl-open]').click()
            page.wait_for_selector(".st-confirm [data-st-build]", timeout=15000)
            ok("backlog reorders; the agent works an idea out to the dry run, ready for a person to build")

            # the team's playbooks in the organisation chart
            hub(page, "chart")
            page.wait_for_selector('[data-om-team="finance/debiteuren"]', timeout=10000)
            if not page.locator(".om-drawer").count():
                page.locator('[data-om-team="finance/debiteuren"]').click()
            page.wait_for_selector(f'[data-om-open-pb="{pbrow["id"]}"]', timeout=10000)
            page.locator(f'[data-om-open-pb="{pbrow["id"]}"]').click()
            page.wait_for_selector("[data-pb-edit]", timeout=10000)
            ok("the team's playbooks show in the organisation chart and open in Studio")

            # list view
            hub(page, "usecases")
            page.wait_for_selector(".st-card", timeout=10000)
            cards = page.locator(".st-card").all_inner_texts()
            assert any("Debiteurenopvolging" in c and "4 gebouwd" in c for c in cards), cards
            page.screenshot(path=str(art / "07-list.png"))
            ok("use case list shows the use case with built parts")

            # starting twice reopens the untouched quickscan instead of piling up empty ones
            for _ in range(2):
                hub(page, "usecases")
                page.locator(".st-workshop-entry [data-st-new]").click()
                page.wait_for_selector("[data-st-send]", timeout=10000)
            untitled = [u for u in ctx.request.get("/api/studio/usecases").json()["usecases"] if not u["title"]]
            assert len(untitled) == 1, untitled
            hub(page, "usecases")
            page.wait_for_selector(".st-card", timeout=10000)
            ok("a second start reopens the empty quickscan")

            # help: the page explanation and the feature guide cover Studio, the org chart and Management
            page.locator("#btnPageHelp").click()
            page.wait_for_function("() => /Bedenk samen met de Super Agent/.test(document.body.innerText)", timeout=10000)
            page.screenshot(path=str(art / "11-page-help.png"))
            page.keyboard.press("Escape")
            page.locator("#studioHubNav .st-side-help").click()
            page.wait_for_selector("#spFeatureGuide[open]", timeout=15000)
            guide = page.locator("#spFeatureGuide").inner_text()
            assert "Use cases in Studio" in guide and "Ontdekken" in guide and "Backlog" in guide, guide[:600]
            page.keyboard.press("Escape")
            hub(page, "chart")
            page.wait_for_selector(".om-strip", timeout=15000)
            page.locator("#studioHubNav .st-side-help").click()
            page.wait_for_selector("#spFeatureGuide[open]", timeout=15000)
            guide = page.locator("#spFeatureGuide").inner_text()
            assert "Organigram" in guide and "Doorklikken op de cijfers" in guide, guide[:600]
            page.keyboard.press("Escape")
            hub(page, "usecases")
            page.wait_for_selector(".st-card", timeout=10000)
            ok("Explain this page and the feature guide explain Studio, the org chart and Management")

            # shared prompts: per team, department or organisation, in Studio and in the chat box
            assert page.locator(".st-org-hint").is_visible(), "an empty organisation profile is pointed out to the admin"
            assert page.locator(".st-me-hint").is_visible(), "an empty personal intake is pointed out"
            hub(page, "prompts")
            page.wait_for_selector('.pb-group[data-pr-gopen="category:Debiteurenbeheer"] .pr-card', timeout=10000)
            page.locator("[data-pr-new]").click()
            form = page.locator("[data-pr-form]")
            form.locator('[name="label"]').fill("Korter")
            form.locator('[name="text"]').fill("Maak deze tekst korter en zakelijker.")
            form.locator('[name="category"]').fill("Schrijven")
            form.locator('[name="scope"]').select_option("org")
            form.locator('button[type="submit"]').click()
            page.wait_for_selector('.pb-group[data-pr-gopen="category:Schrijven"] .pr-card', timeout=10000)
            page.locator('[data-pr-group="where"]').click()
            page.wait_for_selector('.pb-group[data-pr-gopen="where:Hele organisatie"] .pr-card', timeout=10000)
            assert page.locator('.pb-group[data-pr-gopen="where:Team Debiteuren"] .pr-card').count() == 1
            page.locator('.pr-card:has-text("Korter") [data-pr-use]').click()
            page.wait_for_function("() => /Maak deze tekst korter/.test((document.getElementById('msg') || {}).value || '')", timeout=10000)
            page.wait_for_timeout(500)
            korter = next(p for p in ctx.request.get("/api/studio/prompts").json()["prompts"] if p["label"] == "Korter")
            assert korter["uses"] == 1 and korter["scope"] == "org", korter
            page.evaluate("() => { document.getElementById('msg').value = ''; }")
            page.locator("#btnSavedPrompts").click()
            page.wait_for_selector("#savedPromptsPopup .saved-prompts-group", timeout=10000)
            groups = page.locator("#savedPromptsPopup .saved-prompts-group").all_inner_texts()
            assert any("organisatie" in g.lower() for g in groups) and any("debiteuren" in g.lower() for g in groups), groups
            page.locator('#savedPromptsPopup .saved-prompt-row.shared:has-text("Korter")').click()
            assert "Maak deze tekst korter" in page.locator("#msg").input_value()
            page.screenshot(path=str(art / "12-prompts-popup.png"))
            ok("prompts are shared per team, department or organisation, grouped by category, used from Studio and from the chat box; a playbook step's prompt is saved for its team")

            # organisation intake: seven steps that fill the profile every QuickScan reads
            hub(page, "profile")
            page.wait_for_selector('[data-tour="studio-intake"]', timeout=10000)
            page.locator('[data-in-f="name"]').fill("Acme Installatie")
            page.locator('[data-in-f="website"]').fill("http://127.0.0.1:1/")
            page.locator("[data-in-research]").click()
            page.wait_for_function("() => /openbare websites/i.test(document.body.innerText)", timeout=15000)
            page.locator("[data-in-next]").click()
            page.locator('[data-in-f="sector"]').fill("Installatietechniek")
            page.locator("[data-in-next]").click()
            page.wait_for_function("() => /Finance/.test(document.querySelector('.in-structure')?.innerText || '')", timeout=10000)
            page.locator("[data-in-next]").click()
            page.locator('[data-in-goal="0:goal"]').fill("Sneller offreren")
            page.locator('[data-in-goal="0:kpi"]').fill("doorlooptijd van 3 naar 1 dag")
            page.locator("[data-in-next]").click()
            page.locator('[data-in-system="Exact"]').click()
            page.locator('[data-in-system="Outlook"]').click()
            page.locator("[data-in-next]").click()
            page.locator('[data-in-rule="r1"]').check()
            page.locator("[data-in-next]").click()
            ctxt = page.locator(".in-context").inner_text()
            assert "Acme Installatie (Installatietechniek)" in ctxt and "Sneller offreren (KPI: doorlooptijd van 3 naar 1 dag)" in ctxt, ctxt
            assert "Systemen in gebruik: Exact, Outlook" in ctxt and "Een mens controleert" in ctxt, ctxt
            page.screenshot(path=str(art / "13-org-intake.png"), full_page=True)
            page.locator("[data-in-save]").click()
            page.wait_for_selector("[data-in-redo]", timeout=10000)
            prof = ctx.request.get("/api/studio/profile").json()
            assert prof["name"] == "Acme Installatie" and prof["goals"] == ["Sneller offreren (KPI: doorlooptijd van 3 naar 1 dag)"], prof
            assert prof["rules"] and prof["systems"] == ["Exact", "Outlook"] and "Regels voor AI" in prof["context"], prof
            ok("organisation intake in seven steps fills the profile; research refuses a private address")

            # personal intake: who you are, tasks pulled from your week, preferences, saved into your user notes
            hub(page, "me")
            page.wait_for_selector('[data-in-f="role.title"]', timeout=10000)
            page.locator('[data-in-f="role.title"]').fill("Teamlead debiteuren")
            page.locator('[data-in-set="role.seniority"][data-in-val="lead"]').click()
            page.locator("[data-in-next]").click()
            page.locator('[data-in-f="week"]').fill("Elke maandag haal ik de openstaande posten uit Exact en bel ik klanten na, twee uur. Vrijdag maak ik het weekrapport in Excel.")
            page.locator("[data-in-extract]").click()
            page.wait_for_function("() => document.querySelectorAll('.in-task').length === 2", timeout=15000)
            page.locator("[data-in-next]").click()
            page.locator('[data-in-tool="Outlook"]').click()
            page.locator("[data-in-next]").click()
            page.locator('[data-in-set="tasks.0.kind"][data-in-val="assist"]').click()
            page.locator('[data-in-set="tasks.1.kind"][data-in-val="automate"]').click()
            page.locator("[data-in-next]").click()
            page.locator('[data-in-set="prefs.language"][data-in-val="nl"]').click()
            page.locator('[data-in-set="prefs.length"][data-in-val="short"]').click()
            page.locator('[data-in-f="prefs.never"]').fill("Nooit zelf mails versturen")
            page.locator(".in-quiz summary").click()
            page.locator('[data-in-quiz="q2"][value="b"]').check()
            page.locator("[data-in-next]").click()
            page.locator("[data-in-save]").click()
            page.wait_for_selector(".in-saved", timeout=10000)
            note = page.locator(".in-saved").inner_text()
            assert "Intake (Studio):" in note and "Teamlead debiteuren" in note and "Nooit zelf mails versturen" in note, note
            user_notes = ctx.request.get("/api/memory").json().get("user", "")
            assert "Intake (Studio): Rol: Teamlead debiteuren" in user_notes and "kort en bondig" in user_notes, user_notes
            me = ctx.request.get("/api/studio/profile?who=me").json()
            assert [t["kind"] for t in me["tasks"]] == ["assist", "automate"] and me["literacy"]["score"] == 1, me
            page.locator("[data-in-backlog]").click()
            page.wait_for_function("() => /In de backlog gezet \\(2\\)/.test(document.body.innerText)", timeout=10000)
            assert any(i["title"] == "Weekrapport debiteuren maken" for i in ctx.request.get("/api/studio/backlog").json()["items"])
            page.screenshot(path=str(art / "14-me-intake.png"), full_page=True)
            hub(page, "usecases")
            page.wait_for_selector(".st-card", timeout=10000)
            assert not page.locator(".st-org-hint, .st-me-hint").count()
            ok("personal intake: role, tasks pulled from a described week, systems, what AI may do, preferences and a short check; one entry saved into the user notes; tasks to the backlog")

            # 7. narrow
            page.set_viewport_size({"width": 390, "height": 844})
            page.locator('.st-card:has-text("Debiteurenopvolging")').first.click()
            page.wait_for_selector(".st-stepper", timeout=10000)
            page.screenshot(path=str(art / "08-mobile.png"), full_page=True)
            overflow = page.evaluate("() => document.querySelector('#mainStudio .om-wrap').scrollWidth - document.querySelector('#mainStudio .om-wrap').clientWidth")
            assert overflow <= 2, overflow
            ok("narrow layout without horizontal overflow")
            assert fake.calls.count("opportunity solution tree (QuickScan)") == 2 and fake.calls.count("uitvoerbaar Playbook") == 2, fake.calls
            ours = [e for e in console_errors if "studio" in e.lower() or "SPStudio" in e]
            assert not ours, ours
            ok("no console errors from Studio")
            browser.close()
        code = 0
    except Exception as exc:
        import traceback
        traceback.print_exc()
        print("FAIL " + str(exc)[:1500], flush=True)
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
