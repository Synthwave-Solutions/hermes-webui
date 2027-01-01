import pytest
from api import studio, studio_dossier as ds, org_structure as org


@pytest.fixture
def case(tmp_path, monkeypatch):
    from api import config, models

    monkeypatch.setattr(config, "STATE_DIR", tmp_path)
    v = org.ViewScope(email="a@example.com")
    project = dict(project_id="p1", name="A", owner_email=v.email)
    monkeypatch.setattr(models, "load_projects", lambda **kw: [project])
    doc = studio.update(v, dict(title="Payroll"))
    return v, doc, project


def test_binding(case):
    v, doc, p = case
    uid = doc["id"]
    assert ds.read(v, uid)["revision"] == 0
    with pytest.raises(PermissionError):
        ds.change(v, uid, dict(op="bind", project_id="p2", revision=0))
    body = dict(op="bind", project_id="p1", revision=0)
    assert ds.change(v, uid, body)["revision"] == 1
    with pytest.raises(ds.Conflict):
        ds.change(v, uid, body)
    studio.update(v, dict(id=uid, notes=[dict(role="user", text="Keep invoices")]))
    assert "Keep invoices" in str(ds.read(v, uid)["evidence"])
    p["deleted"] = True
    with pytest.raises(PermissionError):
        ds.read(v, uid)


def _bind(case):
    view, doc, p = case
    uid = doc["id"]
    studio.update(
        view,
        dict(
            id=uid,
            opportunities=[dict(id="o1", title="Collect orders", impact=4, effort=2)],
        ),
    )

    def act(op, **kw):
        return ds.change(
            view, uid, dict(op=op, revision=ds.read(view, uid)["revision"], **kw)
        )

    act("bind", project_id=p["project_id"])
    return act


def test_project_publication(case, monkeypatch):
    from api import studio_design

    monkeypatch.setattr(studio_design, "accessible_catalog", lambda v: [])
    act = _bind(case)
    v, doc, _ = case
    opts = dict(
        weekly_hours=8,
        monthly_cases=100,
        minutes_saved=12,
        monthly_cost=250,
        hourly_rate=50,
        implementation_cost=3000,
    )
    data = act("generate", options=opts)
    snap = data["versions"][0]
    assert snap["results"]["forecast"]["roi_pct"] == 100
    ver = snap["version"]
    with pytest.raises(ds.Conflict):
        act("publish", version=ver)
    act("approve", version=ver)
    live = act("publish", version=ver)
    assert live["versions"][0]["state"] == "published"
    act("generate", options=opts)
    studio.update(v, dict(id=doc["id"], title="Correction"))
    data = ds.read(v, doc["id"])
    assert all(s["stale"] for s in data["versions"])
    with pytest.raises(ds.Conflict):
        act("approve", version=data["versions"][0]["version"])
    with pytest.raises(ds.Conflict):
        ds._download(None, v, doc["id"], dict(version=str(ver), format="md"))


def test_review_and_expiry(case, monkeypatch):
    from api import studio_design

    monkeypatch.setattr(studio_design, "accessible_catalog", lambda v: [])
    act = _bind(case)
    v, doc, p = case
    ver = act("generate")["versions"][0]["version"]
    act("approve", version=ver)
    act("publish", version=ver)
    act("schedule", interval_days=7)
    monkeypatch.setattr(
        ds,
        "_outcome",
        lambda *args: dict(
            coverage_pct=100,
            ambiguous=False,
            unknown=0,
            cases=9,
            failed=6,
            work_runs=9,
            end=ds.time.time(),
        ),
    )
    monkeypatch.setattr(org, "scope_for", lambda email: v)

    def advance():
        with ds._db(True) as db:
            state = ds._state(db, "p1")
            state["due"] = 1
            ds._save(db, "p1", state)
        ds.tick()

    advance()
    data = act("review")
    assert len(data["reviews"]) == 1 and not data["lessons"]
    rid = data["reviews"][0]["id"]
    lesson = act("decide", review_id=rid, accept=True, reason="confirmed")["lessons"][0]
    assert lesson in ds.context(v, doc)
    assert not ds._lessons([dict(lesson="expired", state="accepted", expires_at=1)])
    assert not act("retract", review_id=rid)["lessons"]
    p["deleted"] = True
    advance()
    with ds._db() as db:
        assert ds._state(db, "p1")["interval_days"] == 0


def test_two_scans_and_concurrent_binding(case):
    from concurrent.futures import ThreadPoolExecutor

    v, doc, p = case
    _bind(case)
    studio.update(
        v, dict(id=doc["id"], notes=[dict(role="user", text="Order numbers required")])
    )
    other = studio.update(v, dict(title="Collect"))

    def bind(_):
        try:
            return ds.change(
                v, other["id"], dict(op="bind", project_id="p1", revision=0)
            )["revision"]
        except ds.Conflict:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert set(pool.map(bind, range(2))) == {2, "conflict"}
    assert "Order numbers required" in ds.context(v, other)
    assert not ds.context(v, dict(other, team="other"))
    studio.update(v, dict(id=doc["id"], notes=[]))
    assert "Order numbers required" not in ds.context(v, other)


def test_personal_project_recall_keeps_evidence_private(case):
    from api import device_memory as dm

    view, doc, project = case
    _bind(case)
    studio.update(
        view,
        dict(
            id=doc["id"],
            notes=[
                {"role": "user", "text": "Invoices require a reference"},
                {"role": "user", "text": "password is very sensitive"},
            ],
        ),
    )
    bank = dm.bank("project", dm.project_key(project))

    def memory():
        return str(ds.memory_items(view.email, bank, "p1"))

    assert "Invoices require" in memory()
    assert "password" not in memory()
    assert not ds.memory_items(view.email, bank, "another")
    studio.update(view, dict(id=doc["id"], notes=[]))
    assert "Invoices require" not in memory()
    project["deleted"] = True
    assert not ds.memory_items(view.email, bank, "p1")
