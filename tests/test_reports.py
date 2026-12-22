"""报告与导出测试：PDF 生成、质量报告汇总。"""
from __future__ import annotations

import json

from src.reporting import pdf_report, quality


def test_build_pdf_report(seeded_db, tmp_path, monkeypatch):
    out = tmp_path / "reports" / "report.pdf"
    monkeypatch.setattr(pdf_report, "project_path", lambda *parts: tmp_path.joinpath(*parts))
    path = pdf_report.build_pdf_report("report.pdf")
    assert out.exists()
    assert out.stat().st_size > 2000
    with open(path, "rb") as f:
        assert f.read(4) == b"%PDF"


def test_build_quality_reports(tmp_path, monkeypatch):
    qdir = tmp_path / "reports" / "quality"
    qdir.mkdir(parents=True)
    (qdir / "202601.json").write_text(json.dumps({
        "month": "202601", "rows_read": 1000, "rows_kept": 950, "rows_dropped": 50,
        "retention_rate": 0.95, "csv_members": 2, "invalid_or_missing_time": 10,
        "negative_duration_rows": 5, "over_max_duration_rows": 5, "missing_ride_id_rows": 0,
        "duplicate_within_month_rows": 30, "start_out_of_bbox_rows": 2,
    }, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(quality, "project_path", lambda *parts: tmp_path.joinpath(*parts))
    summary = quality.build_quality_reports()
    assert summary["month_count"] == 1
    assert summary["total_rows_read"] == 1000
    assert summary["total_rows_kept"] == 950
    assert summary["retention_rate"] == 0.95
    assert (tmp_path / "reports" / "data_quality_report.md").exists()
