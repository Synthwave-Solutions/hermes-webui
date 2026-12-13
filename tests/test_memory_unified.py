import sqlite3
from types import SimpleNamespace
from api import personal_consolidation as facts
from api.memory_statements import clean_statement


def test_system_messages():
    assert not clean_statement(
        "[IMPORTANT: Background process abc completed]\nCommand: something"
    )
    assert not clean_statement(
        "[System note: the language server reported problems in files you edited this turn, after those tool results had returned. Fix them if they are real, then give your final answer.]\n\nLSP diagnostics introduced by your earlier edit of file"
    )
    assert clean_statement(
        "Waarom zie ik [IMPORTANT: Background process abc completed]?"
    )


def test_dutch_rules_replay_and_visibility():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute(
        "create table working_memory(id text,content text,session_id text,timestamp text,metadata_json text)"
    )
    facts.schema(db)

    def remember(text, memory_id, **kwargs):
        db.execute(
            """insert into working_memory values(?,?,'personal','2026-01-01','{"kind":"consolidated"}')""",
            (memory_id, text),
        )
        return memory_id

    mem = SimpleNamespace(conn=db, remember=remember)
    texts = [
        "Gebruik voortaan Nederlands voor mijn rapporten.",
        "Gebruik eenmalig Nederlands voor dit rapport.",
        "Ik ontvang mijn verslagen het liefst als pdf.",
    ]
    for i, t in enumerate(texts):
        db.execute(
            """insert into working_memory values(?,?,'personal','2026-01-01','{"chat":"xyz"}')""",
            (str(i), t),
        )
    batch = facts.sources(db)

    def candidate(i):
        return dict(
            category="preference" if i == 2 else "instruction",
            topic="test_" + str(i),
            content=texts[i],
            confidence=0.98,
            evidence=[dict(source_id=str(i), quote=texts[i])],
        )

    assert (
        facts.apply(
            mem,
            [
                candidate(0),
                candidate(1),
                candidate(2),
                dict(candidate(0), confidence=0.4),
            ],
            batch,
        )
        == 2
    )
    assert "voortaan" in facts.recall(db, "ok")
    assert "eenmalig" not in facts.recall(db, "ok")
    assert not facts.pending_sources(db, replay=True)
    from api.memdash_structured import snapshot

    data = snapshot(db)
    assert len(data["instructions"]) == len(data["preferences"]) == 1
    assert data["audit"]["low_confidence"] == 1 and data["audit"]["temporary"] == 1
    db.execute(
        "UPDATE working_memory SET content='[ASYNC DELEGATION COMPLETE test]' WHERE id='0'"
    )
    assert not snapshot(db)["instructions"]
    assert "voortaan" not in facts.recall(db, "ok")
    db.execute("delete from working_memory where id='0'")
    assert not snapshot(db)["instructions"]


def test_delegation_retraction():
    from api.memory_statements import automatic

    for status in ("COMPLETE", "BATCH COMPLETE", "TASK FAILED"):
        assert automatic(
            "[ASYNC DELEGATION " + status + " " + chr(8212) + " task-id]\noutput"
        )
    assert not automatic("Vertaal het woord [ASYNC DELEGATION COMPLETE]")
    assert automatic("[Background process xyz heartbeat #1\nCommand: test")


def test_dashboard_reads_only_live_edges_and_pages(tmp_path):
    from api import memdash_views
    from api.third_party import mnemosyne_dashboard as md

    p = tmp_path / "test.db"
    db = sqlite3.connect(p)
    facts.schema(db)
    db.executescript("""
    CREATE TABLE working_memory(id TEXT,content TEXT,session_id TEXT,timestamp TEXT,metadata_json TEXT);
    CREATE TABLE personal_graph_edges(triple_id INTEGER PRIMARY KEY,memory_id TEXT,fingerprint TEXT,quote TEXT);
    CREATE TABLE triples(id INTEGER PRIMARY KEY,subject TEXT,predicate TEXT,object TEXT,confidence REAL);
    INSERT INTO working_memory VALUES('f','Project Koraal bij studio Groen','personal','2026-01-01','{"kind":"consolidated"}');
    INSERT INTO personal_facts VALUES('company','f','relation',1,0,'2026-01-01');
    INSERT INTO triples VALUES(1,'Studio Groen','heeft project','Koraal',0.9),
      (2,'Koraal','hoort bij','Studio Groen',0.9),
      (3,'Onbekend','hoort bij','Studio Groen',0.9),
      (4,'Vervallen','hoort bij','Studio Groen',0.9);
    """)
    digest = facts.fingerprint("Project Koraal bij studio Groen")
    db.executemany(
        "INSERT INTO personal_graph_edges VALUES (?,'f',?,?)",
        [
            (1, digest, "Project Koraal bij studio Groen"),
            (2, digest, "Koraal bij studio Groen"),
            (3, digest, "Onbekend"),
            (4, "old", "Koraal bij studio Groen"),
        ],
    )
    db.commit()
    md.allow_paths([str(p)])
    try:
        store = md.DashboardStore(p)

        def view(name, **kwargs):
            return memdash_views.call(store, "memoria/" + name, kwargs)[0]

        assert view("stats")["tables"]["memoria_kg"]["count"] == 2
        assert view("stats")["categories"] == {"relation": 1}
        page = view("kg", q="KORAAL", offset=1, limit=1)
        assert page["total"] == 2 and page["items"][0]["subject"] == "Studio Groen"
        db.execute("update personal_facts set deleted=1")
        db.commit()
        assert view("kg")["items"] == []
        assert view("stats")["tables"]["memoria_facts"]["count"] == 0
    finally:
        md.allow_paths([])
        db.close()
