"""Task scripts editor backend (api/cron_scripts.py): tree, guards, save, AI parse."""
import json
from pathlib import Path

import pytest

from api import cron_scripts as cs


@pytest.fixture
def store(tmp_path, monkeypatch):
    home = tmp_path / "home"
    hermes = home / ".hermes"
    scripts = hermes / "scripts"
    (hermes / "cron").mkdir(parents=True)
    scripts.mkdir()
    (scripts / "main.sh").write_text(
        '#!/usr/bin/env bash\nset -e\npython3 "$HOME/.hermes/scripts/collect.py"\n'
        'source ./lib.sh\ncat "$HOME/.hermes/.env"\ncurl https://x.example/a.py\n')
    (scripts / "collect.py").write_text("import helper\nprint(helper.X)\n")
    (scripts / "helper.py").write_text("X = 1\n")
    (scripts / "lib.sh").write_text("f(){ echo hi; }\n")
    (scripts / "other.py").write_text("print('not referenced')\n")
    (hermes / ".env").write_text("SECRET=1\n")
    jobs = [{"id": "j1", "name": "test job", "no_agent": True, "script": "main.sh"},
            {"id": "j2", "name": "agent job", "prompt": "Run ~/.hermes/scripts/helper.py and report."}]
    (hermes / "cron" / "jobs.json").write_text(json.dumps({"jobs": jobs}))
    monkeypatch.setattr(cs, "HOME", home.resolve())
    monkeypatch.setattr(cs, "BACKUP_ROOT", hermes / "backups" / "cron-scripts")
    monkeypatch.setattr(cs, "_store_homes", lambda: [("default", hermes)])
    monkeypatch.setenv("HOME", str(home))
    return scripts


def test_tree_follows_references_and_hides_secrets(store):
    job, _, home = cs.find_job("j1")
    tree = cs.build_tree(job, home)
    names = [Path(f["path"]).name for f in tree["files"]]
    assert names[0] == "main.sh"
    assert {"collect.py", "lib.sh", "helper.py"} <= set(names)
    assert ".env" not in names and "other.py" not in names
    helper = next(f for f in tree["files"] if f["path"].endswith("helper.py"))
    assert helper["depth"] == 2


def test_agent_prompt_refs_are_entries(store):
    job, _, home = cs.find_job("j2")
    files = cs.build_tree(job, home)["files"]
    assert [Path(f["path"]).name for f in files] == ["helper.py"]


def test_save_guards_conflict_and_backup(store):
    target = store / "collect.py"
    with pytest.raises(cs.ScriptError) as exc:
        cs.save_file("j1", str(store / "other.py"), "x", "", actor="t")
    assert exc.value.reason == "not_in_tree"
    with pytest.raises(cs.ScriptError) as exc:
        cs.save_file("j1", str(store.parent / ".env"), "x", "", actor="t")
    assert exc.value.reason == "path_not_allowed"
    with pytest.raises(cs.ScriptError) as exc:
        cs.save_file("j1", str(target), "print(2)\n", "bad", actor="t")
    assert exc.value.status == 409

    bad = cs.save_file("j1", str(target), "def (:\n", "", actor="t")
    assert bad["saved"] is False and bad["check"]["ok"] is False
    assert target.read_text() == "import helper\nprint(helper.X)\n"

    sha = cs._sha(target.read_bytes())
    target.chmod(0o750)
    ok = cs.save_file("j1", str(target), "import helper\nprint(helper.X + 1)\n", sha, actor="t")
    assert ok["saved"] is True
    assert target.read_text().endswith("X + 1)\n")
    assert oct(target.stat().st_mode & 0o777) == "0o750"
    backups = list((cs.BACKUP_ROOT).rglob("collect.py"))
    assert backups and backups[0].read_text() == "import helper\nprint(helper.X)\n"
    audit = (cs.BACKUP_ROOT / "audit.jsonl").read_text().strip().splitlines()
    assert json.loads(audit[-1])["job_id"] == "j1"


def test_bash_check(store):
    assert cs.syntax_check(store / "main.sh", "echo ok\n")["ok"] is True
    assert cs.syntax_check(store / "main.sh", "if then\n")["ok"] is False


def test_parse_ai_answer():
    summary, content = cs.parse_ai_answer("SUMMARY: changed X.\n```file\na\nb\n```\n")
    assert summary == "changed X." and content == "a\nb"
    with pytest.raises(cs.ScriptError):
        cs.parse_ai_answer("no file here")
