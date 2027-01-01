import sqlite3

from api import cron_projects, models


def test_receipts_and_private_projects(tmp_path, monkeypatch):
    monkeypatch.setenv("SYNTHPULSE_MEMORY_BRIDGE", str(tmp_path / "offline"))
    monkeypatch.setattr(models, "PROJECTS_FILE", tmp_path / "projects.json")
    monkeypatch.setattr("api.semantic_adapter.register", lambda *_: None)
    path = tmp_path / "state.db"
    with sqlite3.connect(path) as db:
        db.execute("create table session_admissions(target_session_id,request_id,principal_id)")
        db.executemany("insert into session_admissions values(?,?,?)", [
            ("s1","cron:a:1","cron-owner"), ("s2","cron:b:2","cron-owner"),
            ("s3","cron:a:3","other"), ("s4","cron:b:4","cron-owner"),
            ("s4","cron:a:5","cron-owner")])
    jobs = [dict(id=k, owner_email=k+"@example.invalid") for k in ("a","b")]
    receipts = cron_projects.assignments(path)
    def lookup(sid):
        who = cron_projects.owner(sid, receipts, jobs)
        return models.ensure_cron_project(profile="team", owner_email=who)
    assert lookup("s1") != lookup("s2")
    assert lookup("s1") == lookup("cron_a_20260101")
    assert not lookup("s3") and not lookup("s4") and not lookup("missing")
    jobs[0]["scout_person"] = jobs[1]["owner_email"]
    assert not lookup("s1")
    assert len(models.load_projects(_migrate=False)) == 2


def test_guidance_has_no_private_payload():
    from api.personal_mnemosyne import memory_guidance
    assert "alle deelnemers" in memory_guidance(True)
    assert "expliciete correcties" in memory_guidance()
