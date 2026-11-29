"""Coverage for model-aware cron job creation/editing in the WebUI."""

from __future__ import annotations

import io
import json
import shutil
import sys
import types
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PANELS_JS = (REPO / "static" / "panels.js").read_text(encoding="utf-8")


class _JSONHandler:
    def __init__(self):
        self.status = None
        self.headers = {}
        self.response_headers = []
        self.wfile = io.BytesIO()

    def send_response(self, status):
        self.status = status

    def send_header(self, key, value):
        self.response_headers.append((key, value))

    def end_headers(self):
        pass


def _payload(handler):
    return json.loads(handler.wfile.getvalue().decode("utf-8"))


def _function_body(name: str) -> str:
    marker = f"function {name}("
    start = PANELS_JS.find(marker)
    assert start != -1, f"{name} not found"
    paren = PANELS_JS.find("(", start)
    assert paren != -1, f"{name} params not found"
    depth = 0
    for idx in range(paren, len(PANELS_JS)):
        ch = PANELS_JS[idx]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                brace = PANELS_JS.find("{", idx)
                break
    else:
        raise AssertionError(f"{name} params did not terminate")
    assert brace != -1, f"{name} body not found"
    depth = 0
    for idx in range(brace, len(PANELS_JS)):
        ch = PANELS_JS[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return PANELS_JS[brace + 1 : idx]
    raise AssertionError(f"{name} body did not terminate")


def test_cron_create_persists_model_provider_pair(monkeypatch):
    import api.routes as routes

    created = {"id": "job-model", "name": "Model aware", "prompt": "ping"}
    calls = []
    cron_pkg = types.ModuleType("cron")
    cron_pkg.__path__ = []
    cron_jobs = types.ModuleType("cron.jobs")

    def create_job(**kwargs):
        calls.append(("create", kwargs))
        created.update(kwargs)
        return created.copy()

    def update_job(job_id, updates):
        assert job_id == created["id"]
        created.update(updates)
        return created.copy()

    cron_jobs.create_job = create_job
    cron_jobs.update_job = update_job
    monkeypatch.setitem(sys.modules, "cron", cron_pkg)
    monkeypatch.setitem(sys.modules, "cron.jobs", cron_jobs)

    handler = _JSONHandler()
    routes._handle_cron_create(
        handler,
        {
            "prompt": "ping",
            "schedule": "every 1h",
            "model": "gpt-5.4",
            "provider": "openai-codex",
        },
    )

    assert handler.status == 200
    assert calls[0] == (
        "create",
        {
            "prompt": "ping",
            "schedule": "every 1h",
            "name": None,
            "deliver": "local",
            "skills": [],
            "model": "gpt-5.4",
            "provider": "openai-codex",
        },
    )
    assert _payload(handler)["job"]["provider"] == "openai-codex"
    assert _payload(handler)["job"]["model"] == "gpt-5.4"


def test_cron_create_omits_blank_model_provider_to_use_profile_default(monkeypatch):
    import api.routes as routes

    calls = []
    cron_pkg = types.ModuleType("cron")
    cron_pkg.__path__ = []
    cron_jobs = types.ModuleType("cron.jobs")
    cron_jobs.create_job = lambda **kwargs: calls.append(("create", kwargs)) or {"id": "job-default", **kwargs}
    cron_jobs.update_job = lambda job_id, updates: calls.append(("update", job_id, updates)) or {"id": job_id, **updates}
    monkeypatch.setitem(sys.modules, "cron", cron_pkg)
    monkeypatch.setitem(sys.modules, "cron.jobs", cron_jobs)

    handler = _JSONHandler()
    routes._handle_cron_create(
        handler,
        {
            "prompt": "ping",
            "schedule": "every 1h",
            "model": "",
            "provider": "",
        },
    )

    assert handler.status == 200
    assert calls[0][1]["model"] is None
    assert calls[0][1]["provider"] is None


def test_cron_update_can_set_and_clear_model_provider_pair(monkeypatch):
    import api.routes as routes

    calls = []
    cron_pkg = types.ModuleType("cron")
    cron_pkg.__path__ = []
    cron_jobs = types.ModuleType("cron.jobs")

    def update_job(job_id, updates):
        calls.append((job_id, updates))
        return {"id": job_id, "name": "Updated", **updates}

    cron_jobs.update_job = update_job
    monkeypatch.setitem(sys.modules, "cron", cron_pkg)
    monkeypatch.setitem(sys.modules, "cron.jobs", cron_jobs)

    set_handler = _JSONHandler()
    routes._handle_cron_update(
        set_handler,
        {"job_id": "job-model", "model": "gpt-5.4", "provider": "openai-codex"},
    )
    assert set_handler.status == 200

    clear_handler = _JSONHandler()
    routes._handle_cron_update(clear_handler, {"job_id": "job-model", "model": "", "provider": ""})
    assert clear_handler.status == 200

    assert calls == [
        ("job-model", {"model": "gpt-5.4", "provider": "openai-codex"}),
        ("job-model", {"model": None, "provider": None}),
    ]


def test_cron_form_has_model_picker_and_saves_model_provider_state():
    render_body = _function_body("_renderCronForm")
    save_body = _function_body("saveCronForm")
    edit_body = _function_body("openCronEdit")
    detail_body = _function_body("_renderCronDetail")

    picker_body = _function_body("_populateCronFormModelSelect")

    assert "cronFormModel" in render_body
    assert "cron_model_label" in render_body
    assert "cron_model_use_default" in picker_body
    assert "_populateCronFormModelSelect" in render_body
    assert "_modelStateForSelect" in save_body
    assert "updates.model" in save_body
    assert "updates.provider" in save_body
    assert "body.model" in save_body
    assert "body.provider" in save_body
    assert "model: job.model" in edit_body
    assert "provider: job.provider" in edit_body
    assert "cron_model_use_default" in detail_body


@pytest.mark.parametrize("locale", ["en", "nl"])
def test_cron_model_picker_i18n_keys_exist(locale):
    catalog = (REPO / "static" / "i18n" / f"{locale}.js").read_text()
    for key in ("label", "use_default", "hint", "no_agent_hint", "load_failed"):
        assert f"cron_model_{key}:" in catalog


def test_search_preserves_the_selected_route_until_an_explicit_pick(monkeypatch):
    from playwright.sync_api import sync_playwright

    # Chromium's SingletonSocket has a Unix path length limit. The isolated
    # Hermes scratch directory can exceed it after the routes module loads.
    monkeypatch.delenv("TMPDIR", raising=False)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_content('<input id="cronFormModelSearch" disabled><select id="cronFormModel" disabled></select>'
                         '<div id="cronFormModelNoMatches" hidden>No matches</div><div id="cronFormModelHint"></div>')
        page.evaluate("""() => {
          window.$ = id => document.getElementById(id);
          window.t = key => key;
          window.api = async () => ({groups: [
            {provider_id: 'one', models: [{id: 'same', label: 'Same model'}]},
            {provider_id: 'custom:two', extra_models: [
              {id: '@custom:two:same', label: 'Same model'}, {id: 'other', label: 'Other model'}]}
          ]});
        }""")
        for name, args, prefix in [("_cronModelBareName", "model,provider", ""),
                                   ("_populateCronFormModelSelect", "selectedModel,selectedProvider", "async ")]:
            page.add_script_tag(content=f"{prefix}function {name}({args}) {{" + _function_body(name) + "}")
        search = page.locator("#cronFormModelSearch")
        sel = page.locator("#cronFormModel")
        page.evaluate("() => _populateCronFormModelSelect('same', 'custom:two')")
        assert sel.input_value() == "@custom:two:same"
        search.fill("other")
        assert sel.input_value() == "@custom:two:same"
        assert sel.locator("option").count() == 3  # default, saved, and the match
        search.fill("absent")
        assert page.locator("#cronFormModelNoMatches").is_visible()
        assert sel.input_value() == "@custom:two:same"
        assert sel.get_attribute("data-changed") is None
        search.fill("")
        sel.select_option("other")
        assert sel.get_attribute("data-changed") == "1"
        # A pin missing from its own provider must survive a same-ID match elsewhere.
        page.evaluate("() => _populateCronFormModelSelect('same', 'gone')")
        assert sel.locator("option:checked").get_attribute("data-provider") == "gone"
        browser.close()
