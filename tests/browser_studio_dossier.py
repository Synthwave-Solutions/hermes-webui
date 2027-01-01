"""Real, isolated Studio project flow. Run with python tests/browser_studio_dossier.py."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright, expect
from browser_org_management import ADMIN, PASSWORD, seed, start_server
from browser_studio import ANSWERS
from browser_conversation_lifecycle import _terminate_process


def run(page, art):
    request = page.context.request
    assert request.post("/api/auth/login", data={"password": PASSWORD}).ok
    for name in ("Other project", "Test Finance"):
        created = request.post("/api/projects/create", data={"name": name})
        assert created.ok, created.text()
    case = request.post("/api/studio/usecase", data={
        **ANSWERS["opportunity solution tree (QuickScan)"], "selected": "o1s1",
        "process": ANSWERS["Deep Dive op een gekozen oplossing"],
        "components": ANSWERS["uitvoerbaar Playbook"]["components"],
        "notes": [{"role": "user", "text": "No external messages. <img src=x>"}],
    })
    assert case.ok, case.text()
    page.goto("/", wait_until="domcontentloaded")
    page.wait_for_selector("#studioHubNav [data-st-hub]", timeout=20000)
    page.evaluate("id => SPStudio.openUseCase(id)", case.json()["id"])
    page.wait_for_selector(".st-stepper")
    page.evaluate("closeMobileSidebar()")
    dismiss = page.locator(".sp-help-btn", has_text="Not now")
    if dismiss.is_visible():
        dismiss.click()
    panel = page.locator("[data-dossier]")
    for w in (1440, 960, 390):
        page.set_viewport_size({"width": w, "height": 940})
        page.screenshot(animations="disabled",path=art / f"case-{w}.png")
    panel.locator("summary").first.click(timeout=3000)
    panel.locator("select[name=project_id]").select_option(label="Test Finance")
    page.on("dialog", lambda dialog: dialog.accept())
    action = lambda op: panel.locator(f'[data-do="{op}"]')
    action("bind").click()
    expect(panel).to_contain_text("Test Finance")
    assert not panel.locator('img[src="x"]').count()
    panel.locator("[data-pane=inputs]").click()
    for key, value in {"hourly_rate": 50, "minutes_saved": 12, "implementation_cost": 3000,
                       "monthly_cases": 100, "monthly_cost": 200, "months": 12, "weekly_hours": 20}.items():
        panel.locator(f"[name={key}]").fill(str(value))
    panel.locator("[data-expenses] summary").click()
    action("add").click()
    panel.locator("[name=label]").fill("Licence")
    panel.locator("[name=amount]").fill("50")
    panel.locator("[name=period]").select_option("month")
    panel.locator("[name=shares]").fill("HR=60; IT=40")
    with page.expect_response("**/api/studio/dossier") as generation:
        action("generate").click()
    skill = generation.value.json()["versions"][0]["results"].get("skill")
    expect(action("approve")).to_be_visible(timeout=15000)
    panel.locator("[data-rm-edit]").first.click()
    panel.locator("[name=fixed_week]").first.fill("2")
    with page.expect_response("**/api/studio/dossier") as generated:
        action("generate").click()
    draft = generated.value.json()["versions"][0]
    assert draft["roadmap"]["rows"][0]["fixed"]
    assert draft["roadmap"]["rows"][0]["start_week"] == 2
    assert draft["results"]["forecast"]["roi_pct"] == 100
    for key in ("roadmap", "process", "results", "scout"):
        panel.locator(f"[data-pane={key}]").click()
        if key == "process":
            expect(panel.locator(".mermaid-viewer")).to_have_count(2)
        for w in (1440, 960, 390):
            page.set_viewport_size({"width": w, "height": 940})
            assert panel.evaluate("el => el.scrollWidth <= el.clientWidth + 2"), (w, key)
            page.screenshot(animations="disabled",path=art / f"{key}-{w}.png")
    panel.locator("[data-pane=results]").click()
    expect(panel).to_contain_text("100%")
    if skill:
        expect(panel.locator("[data-sheet=results]")).to_contain_text(skill["name"])
    action("approve").click()
    with page.expect_response("**/api/studio/dossier") as publication:
        action("publish").click()
    exports = {"xlsx": b"PK", "md": b"#", "html": b"<"}
    if publication.value.json().get("pdf_available"):
        exports["pdf"] = b"%PDF-"
    for extension, prefix in exports.items():
        with page.expect_download(timeout=40000) as downloaded:
            panel.locator(f'a[href*="format={extension}"]').click()
        assert downloaded.value.path().read_bytes().lstrip().startswith(prefix)
    panel.locator("[data-pane=scout]").click()
    panel.locator("[name=interval_days]").select_option("30")
    action("schedule").click()
    page.wait_for_function("document.querySelector('[name=interval_days]')?.value === '30' && !document.querySelector('[data-do=schedule]').disabled")
    with page.expect_response("**/api/studio/dossier") as reviewed:
        action("review").click()
    assert reviewed.value.json()["last_review"]
    assert request.post("/api/studio/usecase", data={"id": case.json()["id"], "title": "Changed"}).ok
    action("reload").click()
    expect(panel.locator("a[download]")).to_have_count(0)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        art = Path(os.environ.get("ST_ARTIFACT_DIR") or tmp)
        art.mkdir(parents=True, exist_ok=True)
        home = Path(tmp) / "home"
        home.mkdir()
        seed(home)
        policy = home / "governance.yaml"
        policy.write_text(f"version: 1\nmode: report_only\ndefault_effect: deny\nbootstrap_admins:\n- {ADMIN}\ninstallation:\n  kind: hq\n")
        env = dict(PATH=os.environ["PATH"], HOME=str(home), HERMES_HOME=str(home), HERMES_BASE_HOME=str(home),
                   HERMES_WEBUI_AGENT_DIR=str(os.environ.get("HERMES_WEBUI_AGENT_DIR") or Path.home()/".hermes/hermes-agent"),
                   HERMES_WEBUI_STATE_DIR=str(home/"webui"), HERMES_CONFIG_PATH=str(home/"config.yaml"),
                   HERMES_WEBUI_HOST="127.0.0.1", HERMES_WEBUI_DEFAULT_WORKSPACE=str(home),
                   HERMES_WEBUI_GOVERNANCE_POLICY=str(policy), HERMES_WEBUI_PASSWORD=PASSWORD,
                   HERMES_WEBUI_PASSWORD_IDENTITY=ADMIN, HERMES_WEBUI_PREWARM="0", HERMES_WEBUI_SKIP_ONBOARDING="1")
        proc, log, base = start_server(env, art)
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
                page = browser.new_page(base_url=base)
                page.set_default_timeout(6000)
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                try:
                    run(page, art)
                    assert not errors, errors
                except Exception:
                    page.screenshot(path=art / "failure.png")
                    print(errors, page.locator("[data-dossier]").all_text_contents())
                    raise
                finally:
                    browser.close()
        finally:
            _terminate_process(proc)
            log.close()


if __name__ == "__main__":
    main()
