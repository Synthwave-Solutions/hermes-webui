"""My connections: per-user status of the install's connection probes."""
import json
import sys
import textwrap
from types import SimpleNamespace

import pytest

from api import connection_status as cs
from api.governance import loader
from api.governance.enforce import OWN_DATA_ROUTES, evaluate_request
from api.governance.catalog import route_permission
from api.governance.loader import parse_governance_policy

EMAIL = "alice@example.com"


@pytest.fixture(autouse=True)
def probes(tmp_path, monkeypatch):
    path = tmp_path / "connection_probes.json"
    monkeypatch.setenv(cs.PROBES_ENV, str(path))
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("SECRET_SERVER_VALUE", "do-not-leak")
    cs.clear_cache()
    yield path
    cs.clear_cache()


def script(tmp_path, name, body):
    path = tmp_path / f"{name}.py"
    path.write_text(textwrap.dedent(body))
    return [sys.executable, "-I", str(path)]


def write(path, entries):
    path.write_text(json.dumps(entries))


def by_id(payload):
    return {item["id"]: item for item in payload["items"]}


def test_statuses_ok_fail_timeout_not_configured(tmp_path, probes):
    write(probes, [
        {"id": "mail", "label_nl": "Mail", "label_en": "Mail", "timeout": 5,
         "command": script(tmp_path, "ok", "print('connected')")},
        {"id": "agenda", "label_nl": "Agenda", "label_en": "Calendar", "timeout": 5,
         "fix_hint_nl": "Meld je opnieuw aan.", "fix_hint_en": "Sign in again.",
         "command": script(tmp_path, "fail", "import sys; sys.stderr.write('token expired\\nsecond line'); sys.exit(2)")},
        {"id": "files", "label_nl": "Bestanden", "timeout": 0.5,
         "command": script(tmp_path, "slow", "import time; time.sleep(30)")},
        {"id": "portal", "label_nl": "Portaal", "command": ["/nonexistent/probe-binary", "whoami"]},
        {"id": "whatsapp", "label_nl": "WhatsApp", "timeout": 5,
         "command": script(tmp_path, "none", "import sys; sys.exit(78)")},
        {"id": "regex", "label_nl": "Regex", "timeout": 5, "ok_regex": "^status: up$",
         "command": script(tmp_path, "regex", "print('status: down')")},
    ])
    payload = cs.render(cs.check(EMAIL), "nl")
    items = by_id(payload)
    assert [i["id"] for i in payload["items"]] == ["mail", "agenda", "files", "portal", "whatsapp", "regex"]
    assert items["mail"] == {"id": "mail", "label": "Mail", "status": "ok"}
    assert items["agenda"]["status"] == "fail"
    assert items["agenda"]["reason"] == "token expired"
    assert items["agenda"]["fix_hint"] == "Meld je opnieuw aan."
    assert items["files"]["status"] == "timeout" and "reason" not in items["files"]
    assert items["portal"]["status"] == "not_configured"
    assert items["whatsapp"]["status"] == "not_configured"
    assert items["regex"]["status"] == "fail"
    assert payload["configured"] is True and payload["checked_at"]
    en = by_id(cs.render(cs.check(EMAIL), "en"))
    assert en["agenda"]["label"] == "Calendar" and en["agenda"]["fix_hint"] == "Sign in again."
    assert en["files"]["label"] == "Bestanden"  # falls back to the other language


def test_no_config_means_empty_list(probes):
    payload = cs.render(cs.check(EMAIL), "nl")
    assert payload["items"] == [] and payload["configured"] is False


def test_invalid_entries_are_skipped(tmp_path, probes):
    write(probes, [
        {"id": "shell", "command": "echo hi"},
        {"id": "Bad Id", "command": ["true"]},
        {"id": "regex", "command": ["true"], "ok_regex": "("},
        {"id": "mail", "command": script(tmp_path, "ok", "pass")},
        {"id": "mail", "command": ["true"]},
    ])
    assert [i["id"] for i in cs.render(cs.check(EMAIL), "nl")["items"]] == ["mail"]


def test_probe_gets_only_the_allowed_environment(tmp_path, probes, monkeypatch):
    out = tmp_path / "env.json"
    write(probes, [{"id": "mail", "timeout": 5, "command": script(
        tmp_path, "env", f"import json, os; open({str(out)!r}, 'w').write(json.dumps(dict(os.environ)))")}])
    monkeypatch.setenv("HOME", str(tmp_path))
    assert by_id(cs.render(cs.check(EMAIL), "nl"))["mail"]["status"] == "ok"
    env = json.loads(out.read_text())
    env.pop("LC_CTYPE", None)  # some Python builds add this on start-up
    assert env == {
        "PATH": __import__("os").environ["PATH"],
        "HOME": str(tmp_path),
        "HERMES_HOME": str(tmp_path / "home"),
        "HERMES_SESSION_USER_ID": EMAIL,
        "HERMES_SESSION_PLATFORM": "webui",
    }


def test_caller_input_never_reaches_the_command(tmp_path, probes, captured):
    out = tmp_path / "argv.json"
    write(probes, [{"id": "mail", "timeout": 5, "command": script(
        tmp_path, "argv", f"import json, sys; open({str(out)!r}, 'w').write(json.dumps(sys.argv[1:]))") + ["fixed"]}])
    handler = FakeHandler(accept="nl")
    cs.handle(handler, "refresh=1&lang=en&user=bob@example.com&command=rm")
    assert json.loads(out.read_text()) == ["fixed"]


def test_no_raw_output_leaks(tmp_path, probes):
    token = "A" * 40
    write(probes, [
        {"id": "mail", "timeout": 5, "command": script(
            tmp_path, "leak_ok", f"print('subject: salary review {token}')")},
        {"id": "agenda", "timeout": 5, "command": script(tmp_path, "leak_fail", f"""
            import sys
            print('meeting with bob@example.com about secrets')
            sys.stderr.write('denied for bob@example.com and {EMAIL} key={token}' + 'x' * 300)
            sys.exit(1)
        """)},
    ])
    payload = cs.render(cs.check(EMAIL), "nl")
    text = json.dumps(payload)
    assert "salary" not in text and "secrets" not in text and token not in text
    assert "bob@example.com" not in text
    reason = by_id(payload)["agenda"]["reason"]
    assert reason.startswith(f"denied for [address] and {EMAIL} key=[hidden]")
    assert len(reason) <= 160
    assert "reason" not in by_id(payload)["mail"]


def test_cache_and_refresh_rate_limit(tmp_path, probes):
    counter = tmp_path / "count.txt"
    write(probes, [{"id": "mail", "timeout": 5, "command": script(
        tmp_path, "count", f"p={str(counter)!r}\nimport os\nn=int(open(p).read()) if os.path.exists(p) else 0\nopen(p,'w').write(str(n+1))")}])
    runs = lambda: int(counter.read_text())
    first = cs.check(EMAIL, now=1000)
    assert runs() == 1 and first["cached"] is False
    assert cs.check(EMAIL, now=1030)["cached"] is True and runs() == 1
    limited = cs.check(EMAIL, refresh=True, now=1010)
    assert limited["cached"] and limited["refresh_limited"] and runs() == 1
    assert cs.check(EMAIL, refresh=True, now=1016)["cached"] is False and runs() == 2
    assert cs.check(EMAIL, now=1070)["cached"] is True and runs() == 2
    assert cs.check(EMAIL, now=1077)["cached"] is False and runs() == 3
    # Another user has their own cache.
    assert cs.check("carol@example.com", now=1078)["cached"] is False and runs() == 4


def test_config_change_invalidates_cache(tmp_path, probes):
    write(probes, [{"id": "mail", "command": ["true"]}])
    cs.check(EMAIL, now=1000)
    write(probes, [{"id": "mail", "command": ["true"]}, {"id": "agenda", "command": ["true"]}])
    assert len(cs.check(EMAIL, now=1001)["results"]) == 2


def test_probes_run_in_parallel(tmp_path, probes):
    import time
    write(probes, [{"id": f"p{i}", "timeout": 5, "command": script(tmp_path, f"s{i}", "import time; time.sleep(0.6)")}
                   for i in range(4)])
    start = time.monotonic()
    payload = cs.render(cs.check(EMAIL), "nl")
    assert all(i["status"] == "ok" for i in payload["items"])
    assert time.monotonic() - start < 2.0


class FakeHandler:
    def __init__(self, accept=""):
        self.headers = {"Accept-Language": accept}


@pytest.fixture
def captured(monkeypatch):
    seen = {}
    monkeypatch.setattr(cs, "request_owner_email", lambda handler: EMAIL)
    monkeypatch.setattr(cs, "j", lambda handler, payload, status=200, extra_headers=None: seen.update(
        payload=payload, status=status, headers=extra_headers))
    return seen


def test_handle_language_and_shape(tmp_path, probes, captured):
    write(probes, [{"id": "agenda", "label_nl": "Agenda", "label_en": "Calendar", "command": ["true"]}])
    assert cs.handle(FakeHandler("en-GB,en;q=0.8"), "") is True
    assert captured["payload"]["items"] == [{"id": "agenda", "label": "Calendar", "status": "ok"}]
    assert captured["headers"]["Cache-Control"] == "private, no-store"
    cs.handle(FakeHandler("en-GB"), "lang=nl")
    assert captured["payload"]["items"][0]["label"] == "Agenda"
    cs.handle(FakeHandler("de-DE"), "")
    assert captured["payload"]["items"][0]["label"] == "Agenda"
    assert set(captured["payload"]) >= {"checked_at", "items"}


def test_handle_requires_identity(monkeypatch):
    seen = {}
    monkeypatch.setattr(cs, "request_owner_email", lambda handler: None)
    monkeypatch.setattr(cs, "bad", lambda handler, msg, status=400: seen.update(status=status))
    assert cs.handle(FakeHandler(), "") is True
    assert seen["status"] == 401


POLICY = {
    "version": 1, "mode": "enforce", "default_effect": "deny", "bootstrap_admins": ["boss@example.com"],
    "roles": {
        "member": {"grants": {"permissions": ["chat:use"], "routes": ["/api/chat/*"]}},
        "viewer": {"grants": {"permissions": ["config:read"], "routes": ["/api/settings"]}},
    },
    "users": {EMAIL: {"roles": ["member"]}, "carol@example.com": {"roles": ["viewer"]}},
}


def test_governance_chat_use_reaches_route_without_allowlist(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    policy = parse_governance_policy(POLICY)
    loader.set_policy_loader(lambda: policy)
    try:
        ident = lambda email: {"email": email, "groups": [], "claims_subset": {}, "method": "oidc"}
        assert "/api/connections/status" in OWN_DATA_ROUTES
        assert route_permission("/api/connections/status", "GET") == "chat:use"
        assert evaluate_request(ident(EMAIL), "GET", "/api/connections/status").allow
        assert not evaluate_request(ident("carol@example.com"), "GET", "/api/connections/status").allow
    finally:
        loader.set_policy_loader(None)


def test_route_is_dispatched_from_routes():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "api" / "routes.py").read_text()
    assert 'parsed.path == "/api/connections/status"' in src
    assert "from api.connection_status import handle" in src
