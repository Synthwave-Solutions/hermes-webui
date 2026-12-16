"""Migration to private by default: dry run first, never publishes."""
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "migrate_private_by_default.py"
ADMIN = "admin@example.com"


def _skill(root, key, body="---\nname: x\n---\nsteps\n"):
    d = root / key
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text(body, encoding="utf-8")
    return d


def _install(tmp_path):
    home = tmp_path / "home"
    state = home / "webui"
    shared = home / "profiles" / "shared"
    _skill(home / "skills", "tools/pdf-reader")
    (home / "skills" / ".bundled_manifest").write_text("pdf-reader:abc\n")
    _skill(shared / "skills", "sales/follow-up")
    _skill(shared / "skills", "family/weekend", body="weekly going out tips please")
    _skill(shared / "skills", "ops/howto")
    state.mkdir(parents=True)
    (state / "skill_ownership.json").write_text(json.dumps({"sales/follow-up": {"owner_email": "alice@example.com", "status": "approved"}}))
    (shared / "webui").mkdir(parents=True)
    (shared / "webui" / "saved_prompts.json").write_text(json.dumps([
        {"id": "p1", "label": "mine", "text": "Summarise my week"},
        {"id": "p2", "label": "unknown", "text": "Nobody sent this"}]))
    (state / "sessions").mkdir()
    (state / "sessions" / "s1.json").write_text(json.dumps({"owner_email": "bob@example.com", "messages": [
        {"role": "user", "content": "Summarise my week"}]}))
    (state / "studio").mkdir()
    (state / "studio" / "prompts.json").write_text(json.dumps({"prompts": [
        {"id": "pr1", "owner": "carol@example.com", "scope": "org", "text": "personal text"},
        {"id": "pr2", "owner": ADMIN, "scope": "org", "text": "org text"}]}))
    (shared / "cron").mkdir()
    (shared / "cron" / "jobs.json").write_text(json.dumps({"jobs": [
        {"id": "j1", "origin": {"platform": "webui", "chat_id": "s1"}},
        {"id": "j2", "owner_email": "alice@example.com"},
        {"id": "j3"}]}))
    return home, state, shared


def _run(home, *extra):
    out = subprocess.run([sys.executable, str(SCRIPT), "--home", str(home), "--admin", ADMIN, *extra],
                         capture_output=True, text=True, check=True)
    return out.stdout


def test_dry_run_reports_and_changes_nothing(tmp_path):
    home, state, shared = _install(tmp_path)
    before = {p: p.read_bytes() for p in home.rglob("*") if p.is_file()}
    report = _run(home)
    assert "DRY RUN" in report
    assert "| shared | family/weekend | admin@example.com | global (no owner) | org | use_only | CHECK: looks personal |" in report
    assert "| default | tools/pdf-reader |" in report and "bundled, unchanged" in report
    assert "| shared | sales/follow-up | alice@example.com | org (approved) | org | visible | from legacy registry |" in report
    assert "owner from chat" in report and "owner unknown, admin decides" in report
    assert "published by a non-admin, back to private" in report
    assert "owner set from creating chat" in report and "stays on the profile visibility rule" in report
    after = {p: p.read_bytes() for p in home.rglob("*") if p.is_file()}
    assert before == after


def test_apply_with_decisions_and_backups(tmp_path):
    home, state, shared = _install(tmp_path)
    decisions = tmp_path / "decisions.json"
    decisions.write_text(json.dumps({"shared:family/weekend": {"owner": ADMIN, "visibility": "private"}}))
    _run(home, "--decisions", str(decisions), "--apply")
    access = lambda key: json.loads((shared / "skills" / key / ".access.json").read_text())
    assert access("family/weekend")["visibility"] == "private"
    assert access("ops/howto") == {**access("ops/howto"), "visibility": "org", "content": "use_only", "owner_email": ADMIN}
    assert access("sales/follow-up")["owner_email"] == "alice@example.com"
    assert not (home / "skills" / "tools" / "pdf-reader" / ".access.json").exists()
    prompts = {p["id"]: p for p in json.loads((state / "saved_prompts.json").read_text())["prompts"]}
    assert prompts["p1"]["owner_email"] == "bob@example.com" and prompts["p1"]["visibility"] == "private"
    assert prompts["p2"]["owner_email"] == ADMIN and prompts["p2"]["visibility"] == "private"
    assert prompts["lib-pr1"]["owner_email"] == "carol@example.com"
    assert all(p["visibility"] == "private" for p in prompts.values()), "never auto-published"
    lib = json.loads((state / "studio" / "prompts.json").read_text())["prompts"]
    assert [p["id"] for p in lib] == ["pr2"]
    jobs = {j["id"]: j for j in json.loads((shared / "cron" / "jobs.json").read_text())["jobs"]}
    assert jobs["j1"]["owner_email"] == "bob@example.com" and "owner_email" not in jobs["j3"]
    assert (state / "skill_ownership.json.bak-private-default").exists()
    assert (shared / "cron" / "jobs.json.bak-private-default").exists()
    # Running again is a no-op for skills already migrated.
    assert "already migrated" in _run(home)
