"""Contract tests for frozen Studio business cases and retrospective measurements."""
import io
import os
import shutil
import zipfile

import pytest

from api import studio_results as results
from api import value_tracking

DOCS = [{"id": "uc_1", "owner": "example@example.test", "title": "Ordercontrole",
         "goals": [{"name": "Minder herstelwerk"}],
         "process": {"baseline": {"minutes_before": 18, "minutes_after": 6}, "frequency": {"count": 100, "per": "month"}}}]
BASE = {"hourly_rate": 50, "implementation_cost": 3000, "monthly_cost": 250}
DESIGN = {"resources": [{"step": "Check", "name": "Orderbot", "type": "bot", "reason": "Bestaande controle"}],
          "roadmap": {"rows": [{"name": "Start pilot", "start_week": 2}]}}
DAY = 86400
NOW = 100 * DAY


def test_example_and_missing_evidence():
    result = results.generate(DOCS, BASE, DESIGN)
    f = result["forecast"]
    assert f["hours_monthly"] == 20
    assert (f["months"], f["costs_cents"], f["value_cents"]) == (12, 600000, 1200000)
    assert (f["payback_months"], f["roi_pct"], f["cash_roi_pct"]) == (4, 100, None)
    report = result["report"]
    assert all(x in report for x in ("Minder herstelwerk", "Orderbot", "Start pilot", "ai-quickscan-rapport"))
    f = results.generate(DOCS, {}, {})["forecast"]
    assert f["hours_monthly"] == 20 and f["value_cents"] is f["roi_pct"] is None
    f = results.generate(DOCS, dict(BASE, implementation_cost=0, monthly_cost=0), {})["forecast"]
    assert f["costs_cents"] == 0 and f["roi_pct"] is None
    f = results.generate(DOCS, dict(BASE, minutes_saved=-3, cash_monthly=250), {})["forecast"]
    assert f["hours_monthly"] == -5 and f["roi_pct"] == -150 and f["cash_roi_pct"] == -50
    assert f["payback_months"] is None


@pytest.mark.parametrize("options", [
    {"months": 1.1}, {"months": 0}, {"months": 2000}, {"hourly_rate": "inf"},
    {"monthly_cases": "nan"}, {"hourly_rate": True}, {"implementation_cost": -1},
    {"cost_lines": [{"label": "License", "amount": 10, "period": "month", "shares": [{"name": "A", "pct": 99}]}]},
])
def test_bad_options(options):
    with pytest.raises(ValueError):
        results.generate(DOCS, options, {})


def test_allocations_reconcile_without_rounding_drift():
    cost = {"label": "Inrichting", "amount": "10.01", "period": "once",
            "shares": [{"name": "A", "pct": 50}, {"name": "B", "pct": 50}]}
    f = results.generate(DOCS, dict(BASE, cost_lines=[cost]), {})["forecast"]
    assert f["costs_cents"] == 601001
    assert sum(x["cents"] for x in f["cost_lines"][0]["shares"]) == 1001


def test_read_real_ledger_scope_and_deduplication(tmp_path, monkeypatch):
    monkeypatch.setattr(value_tracking, "_db_path", lambda: tmp_path / "ledger.db")
    conn = value_tracking._connect()
    try:
        for i, status, outcome, job, scan, cost in (
            (1, "ok", "work", "a", "uc_1", 1), (2, "ok", "work", "a", "uc_1", 1),
            (3, "ok", "quiet", "a", "uc_1", 1), (4, "failed", None, "a", "uc_1", 1),
            (5, "ok", "work", "b", "uc_1", 1), (6, "ok", "work", "a", "uc_2", 100),
            (7, "ok", "work", "c", "uc_1", 100), (8, "ok", "work", "a", "uc_1", 1),
        ):
            conn.execute("INSERT INTO runs (exec_id,store,job_id,status,outcome,finished_at,use_case,"
                         "value_per,before_minutes,review_minutes,provider_cost_usd,value_confidence)"
                         " VALUES (?, 'p', ?, ?, ?, ?, ?, 'day', 10, 4, ?, 'estimated')",
                         (str(i), job, status, outcome, NOW - (40 * DAY if i == 8 else i), scan, cost))
        conn.commit()
    finally:
        conn.close()
    f = results.generate(DOCS, dict(BASE, primary_job="p:a"), {})["forecast"]
    o = results.outcomes(DOCS, f, now=NOW, allowed_jobs={"p:a", "p:b"})
    assert o["cases"] == 1 and o["failed"] == 1 and o["hours"] == .1
    assert o["model_cost_cents"] == round(500 * value_tracking.USD_TO_EUR)
    assert o["evidence_grade"] == "mixed"
    assert o["coverage_pct"] == 100
    assert results.review(o, {"min_cases": 1})["lesson"]
    assert results.review(o, {"min_cases": 20}) is None
    old = results.outcomes(DOCS, f, now=NOW, since=NOW - DAY, allowed_jobs={"p:a", "p:b"})
    assert old["coverage_pct"] < 100 and results.review(old, {"min_cases": 1}) is None
    assert results.outcomes(DOCS, f, now=NOW, allowed_jobs=set())["cases"] == 0
    assert results.outcomes(DOCS, f, now=NOW)["cases"] == 0
    ambiguous = results.generate(DOCS, BASE, {})["forecast"]
    o = results.outcomes(DOCS, ambiguous, now=NOW, allowed_jobs={"p:a", "p:b"})
    assert o["hours"] is None and results.review(o, {"min_cases": 1}) is None


def test_export_formats_are_data_only():
    data = results.generate([dict(DOCS[0], title="<script>alert(1)</script> ![foo](http://example.test)")],
                            dict(BASE, cost_lines=[{"label": "=cmd()", "period": "once", "amount": 5}]), DESIGN)
    assert "<script>" not in data["report"] and "![foo](" not in data["report"]
    assert results.export(data, "md")[2].decode() == data["report"]
    html = results.export(data, "html")[2].decode()
    assert "<script>" not in html and "Content-Security-Policy" in html
    mime, filename, content = results.export(data, "xlsx")
    assert filename.endswith(".xlsx") and "spreadsheetml" in mime
    assert zipfile.is_zipfile(io.BytesIO(content))
    import openpyxl
    book = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
    values = [row[1].value for row in book.active.rows]
    assert 6005 in values
    formulas = openpyxl.load_workbook(io.BytesIO(content))
    assert any(cell.data_type == "f" for row in formulas.active.rows for cell in row)
    assert all("cmd" not in cell.value for row in formulas.active.rows for cell in row if cell.data_type == "f")
    with pytest.raises(ValueError):
        results.export(data, "../test")


@pytest.mark.skipif(not shutil.which("chromium") or getattr(os, "geteuid", lambda: 0)() == 0,
                    reason="Needs a sandboxed non-root Chromium")
def test_real_pdf():
    result = results.generate(DOCS, BASE, DESIGN)
    mime, filename, content = results.export(result, "pdf")
    assert mime == "application/pdf" and filename.endswith(".pdf") and content.startswith(b"%PDF-")


def test_stale_process_cannot_inflate_a_different_solution():
    doc = dict(DOCS[0], process_solution="o1s1", selected="o1s2",
               opportunities=[dict(id="o1", title="Controle", solutions=[dict(id="o1s2", title="Controle B")])])
    assert results.generate([doc], BASE, {})["forecast"]["hours_monthly"] is None


def test_unknown_coverage_and_real_cost_overruns(monkeypatch):
    f = results.generate(DOCS, dict(BASE, monthly_cost=0), {})["forecast"]
    run = dict(exec_id="1", store="p", job_id="a", finished_at=NOW-1, owner_email=DOCS[0]["owner"],
               status="ok", outcome="work", use_case="uc_1", before_minutes=1200, review_minutes=0,
               provider_cost_usd=2000, value_confidence="confirmed")
    monkeypatch.setattr(value_tracking, "runs_between", lambda *_: [run, run])
    monkeypatch.setattr(value_tracking, "ledger_since", lambda: NOW-50*DAY)
    monkeypatch.setattr(value_tracking, "last_collect_at", lambda: NOW-2*DAY)
    o = results.outcomes(DOCS, f, now=NOW)
    assert o["cases"] == 1
    assert o["coverage_pct"] < 100 and results.review(o, {"min_cases": 1}) is None
    monkeypatch.setattr(value_tracking, "last_collect_at", lambda: NOW-1)
    o = results.outcomes(DOCS, f, now=NOW)
    assert o["coverage_pct"] == 100
    assert o["net_cents"] < 0 and results.review(o, {"min_cases": 1})["cause"] == "costs"
    run.update(status="failed", outcome=None)
    o = results.outcomes(DOCS, f, now=NOW)
    assert o["cases"] == 0 and o["failed"] == 1 and o["hours"] == 0
    assert o["net_cents"] == -o["model_cost_cents"] and o["roi_pct"] == -100
    assert results.review(o, {"min_cases": 1})["cause"] == "failures"


def test_invalid_xml_label_and_pdf_fallback(monkeypatch):
    result = results.generate(DOCS, dict(BASE, cost_lines=[{"label": "a\x01b", "amount": 1, "period": "once"}]), {})
    import openpyxl
    book = openpyxl.load_workbook(io.BytesIO(results.export(result, "xlsx")[2]))
    assert book.active["B17"].value == 1
    monkeypatch.setattr(shutil, "which", lambda _: None)
    with pytest.raises(ValueError, match="HTML"):
        results.export(result, "pdf")


def test_packaged_quickscan_skill_handles_multi_scan_and_retains_all_clusters():
    points=[dict(id=f"o{i}", title=f"Belemmering {i}", pain="Herwerk", evidence="Vertrouwelijke uitspraak",
                 solutions=[dict(id=f"o{i}s1", title=f"Verbetering {i}", impact=5, effort=1)]) for i in range(1,8)]
    doc=dict(DOCS[0], notes=[{"text":"geheime interne notitie"}], opportunities=points, selected="o1s1")
    design=dict(DESIGN, graph={"to_be":[dict(id="n1",actor="Medewerker",label="Controleer de bron"),
                                      dict(id="n2",actor="Orderbot",label="Vergelijk producten",building_block="bot")],
                              "edges":[{"from":"n1","to":"n2","label":"Akkoord"}]})
    data = results.generate([doc,dict(DOCS[0],id="uc_2")], BASE, design)
    assert data["skill"]["name"] == "ai-quickscan-rapport"
    assert data["skill"]["gaps"] and data["skill"]["sources"] == ["uc_1","uc_2"]
    report = data["report"]
    page = results.export(data, "html")[2].decode()
    for text in (report,page):
        assert "Pijnpunt 7" in text and "Verbetering 7" in text
        assert "Begrippenlijst" in text and "Met AI" in text and "Super Agent" in text
        assert "Vertrouwelijke uitspraak" not in text and "geheime interne notitie" not in text
        assert "€" not in text and "uc_1" not in text and "ai-quickscan-rapport" in text
        assert "Vergelijk producten" in text and "Akkoord" in text
    assert 'class="doc-table impact"' in page and '1, 2, 3, 4, 5, 6, 7' in page
    assert 'class="pain"' in page and 'class="doc-table prio"' in page
    assert data["forecast"]["roi_pct"] == 100
