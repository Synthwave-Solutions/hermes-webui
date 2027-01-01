import json
import sqlite3

import pytest

from api import swarm_opencode as oc
from api.org_structure import ViewScope


EMAIL = "person@example.test"
ID = "20270101-120000-abc123"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(oc, "get_active_hermes_home", lambda: tmp_path)
    monkeypatch.setattr(oc, "get_active_profile_name", lambda: "default")
    monkeypatch.setattr(oc, "_is_isolated_profile_mode", lambda: False)
    monkeypatch.setattr(oc, "_request_identity", lambda h: h)
    monkeypatch.setattr(oc, "_local_db", lambda: tmp_path / "opencode.db")
    monkeypatch.delenv("SYNTHPULSE_OPENCODE_OWNER_EMAIL", raising=False)
    return tmp_path


def rows(email=EMAIL, method="oidc"):
    return list(
        oc.opencode(
            {"email": email, "method": method}, ViewScope(email=email), {}, 9999
        )
    )


def job(home, owner=EMAIL):
    root = home / "cache" / "opencode-tasks" / ID
    root.mkdir(parents=True)
    (root / "job.json").write_text(
        json.dumps(dict(id=ID, owner_email=owner, task="SECRET"))
    )
    return root


def test_job_ownership_and_redaction(home):
    root = job(home)
    (root / "result.json").write_text(
        json.dumps(dict(id=ID, status="ready", exit=0, question="SECRET"))
    )
    assert not rows("unrelated@example.test")
    assert not rows(method="auth_disabled")
    found = rows()
    assert len(found) == 1
    assert found[0]["source"] == "opencode"
    assert found[0]["state"] == "completed"
    assert "SECRET" not in str(found)
    assert EMAIL not in str(found)
    assert str(home) not in str(found)


def test_missing_identity(home, monkeypatch):
    job(home, owner="")
    assert not rows()
    assert not rows("")
    monkeypatch.setenv("SYNTHPULSE_OPENCODE_OWNER_EMAIL", EMAIL)
    assert not rows("unrelated@example.test")
    assert rows()[0]["state"] == "unknown"
    monkeypatch.setattr(oc, "_is_isolated_profile_mode", lambda: True)
    assert not rows()


def test_job_status(home, monkeypatch):
    root = job(home)
    assert rows()[0]["state"] == "unknown"
    monkeypatch.setattr(oc, "_active", lambda path: path == root)
    assert rows()[0]["state"] == "running"
    for status, expected in [
        ("blocked", "blocked"),
        ("dropped", "cancelled"),
        ("failed", "failed"),
    ]:
        (root / "result.json").write_text(json.dumps(dict(id=ID, status=status)))
        assert rows()[0]["state"] == expected
    (root / "result.json").write_text(
        json.dumps(dict(id=ID, status="ready", test_exit=1))
    )
    assert rows()[0]["state"] == "failed"


def test_symlink_skipped(home):
    root = job(home)
    (root / "job.json").rename(home / "outside")
    (root / "job.json").symlink_to(home / "outside")
    assert not rows()


def test_db_v2_preferred_and_history_is_not_live(home, monkeypatch):
    with sqlite3.connect(home / "opencode.db") as db:
        db.execute("create table session(id,parent_id,time_updated)")
        db.execute("insert into session values ('child','SECRET',9955000)")
        db.execute(
            "create table session_v2(id,parent_id,time_updated,time_busy,time_idle,idle_outcome,title)"
        )
        db.executemany(
            "insert into session_v2 values (?,?,?,?,?,?,?)",
            [
                ("child", "SECRET", 9955000, None, None, None, "SECRET"),
                ("child2", "SECRET", 9998000, 9995000, 9990000, "succeeded", "SECRET"),
                ("child3", "other", 9998000, 9996000, 9998000, "succeeded", "SECRET"),
            ],
        )
    assert not rows()
    monkeypatch.setenv("SYNTHPULSE_OPENCODE_OWNER_EMAIL", EMAIL)
    assert not rows("another@example.test")
    found = rows()
    assert sorted(row["count"] for row in found) == [1, 2]
    assert {row["state"] for row in found} == {"completed", "unknown"}
    assert "SECRET" not in str(found)
    monkeypatch.setattr(oc, "get_active_profile_name", lambda: "other")
    assert not rows()


def test_legacy_db(home, monkeypatch):
    monkeypatch.setenv("SYNTHPULSE_OPENCODE_OWNER_EMAIL", EMAIL)
    with sqlite3.connect(home / "opencode.db") as db:
        db.execute("create table session(id,parent_id,time_updated)")
        db.execute("insert into session values ('child','SECRET',9955000)")
    assert rows()[0]["state"] == "history"
