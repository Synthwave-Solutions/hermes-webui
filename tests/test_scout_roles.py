import json
import sqlite3
from tests.test_scout_cadence import collector


def test_private_tasks_match_assignee_only(collector, tmp_path):
    db = tmp_path / "kanban.db"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE tasks(id,title,status,body,last_failure_error,created_at,started_at,last_heartbeat_at,assignee,created_by)")
        for i, owner in enumerate(["A@test.org", "b@test.org", "bot"]):
            conn.execute("INSERT INTO tasks VALUES (?, 'test', 'review', '', '',1,NULL,NULL,?,'a@test.org')", (str(i),owner))
    ctx = dict(kanban_db=db, local_only=True, person="a@test.org", profile="bot", person_explicit=True)
    results = collector.collect_kanban(ctx,2)
    assert len(results)==1 and results[0]["id_or_url"].startswith("0:")
    assert not collector.collect_kanban(dict(ctx, person_explicit=False),2)


def test_separate_focus(collector,tmp_path):
    folder=tmp_path/"scripts/scout"
    folder.mkdir(parents=True)
    (folder/"focus.json").write_text(json.dumps({"a":{"instruction":"finance"},"b":{"instruction":"support"}}))
    ctx=dict(home=tmp_path,person_explicit=True,person="a")
    assert collector.scout_focus(ctx)=={"instruction":"finance"}
    assert collector.scout_focus(dict(ctx,person="b"))=={"instruction":"support"}
    assert not collector.scout_focus(dict(ctx,person_explicit=False))


def test_role_order(collector):
    generic=dict(source="bot_chat",title="Meeting",summary="",ts=23)
    relevant=dict(generic,title="Factuur",ts=1)
    failure=dict(generic,source="person_job_failure")
    assert sorted([generic,relevant,failure],key=lambda item:collector.focus_rank(item,["factuur"]))==[failure,relevant,generic]


def test_private_prompt_survives_resave(tmp_path):
    from api.bot_scout import job_prompt
    folder=tmp_path/"scripts/scout"
    folder.mkdir(parents=True)
    (folder/"local-users.json").write_text(json.dumps(["a@example.org","b@example.org"]))
    (folder/"focus.json").write_text(json.dumps({
        "a@example.org":{"instruction":"Reconcile invoices","check_sources":True},
        "b@example.org":{"instruction":"Draft notes"}}))
    a=job_prompt(tmp_path,[],"a@example.org","Follow up")
    b=job_prompt(tmp_path,[],"b@example.org")
    assert "Reconcile invoices" in a and "Follow up" in a and "leesacties" in a
    assert "Draft notes" not in a and "Reconcile invoices" not in b
    assert "Gebruik geen tools" in b
