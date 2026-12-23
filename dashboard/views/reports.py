"""页面六：报告中心（CSV / PDF 导出、质量与模型报告查看）。"""
from __future__ import annotations

import io
from datetime import datetime

import pandas as pd
import streamlit as st

from dashboard import data
from dashboard.theme import empty_state, note, page_header
from src.config import project_path


def _read(path) -> str:
    p = project_path(*path) if isinstance(path, tuple) else path
    return p.read_text(encoding="utf-8") if p.exists() else ""


def render() -> None:
    page_header("报告中心", "导出真实分析结果：CSV 数据、PDF 分析报告、数据质量与模型评价")

    if not data.db_ready():
        empty_state("数据库尚未装载数据")
        return

    st.markdown("#### 数据导出（CSV）")
    c1, c2, c3 = st.columns(3)
    with c1:
        stations = data.export_frame("stations")
        st.download_button(
            "站点指标 CSV", stations.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"stations_{datetime.now():%Y%m%d}.csv", mime="text/csv",
            use_container_width=True,
        )
    with c2:
        monthly = data.export_frame("monthly")
        st.download_button(
            "月度统计 CSV", monthly.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"monthly_statistics_{datetime.now():%Y%m%d}.csv", mime="text/csv",
            use_container_width=True,
        )
    with c3:
        hourly = data.export_frame("hourly")
        st.download_button(
            "站点小时需求 CSV（前 20 万行）", hourly.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"hourly_demand_{datetime.now():%Y%m%d}.csv", mime="text/csv",
            use_container_width=True,
        )

    st.markdown("#### PDF 分析报告")
    note("PDF 报告由当前数据库与模型指标实时生成，内容与页面数据同源。")
    if st.button("生成 PDF 报告", type="primary"):
        try:
            from src.reporting.pdf_report import build_pdf_report

            path = build_pdf_report()
            st.session_state["pdf_path"] = str(path)
            st.success("报告已生成")
        except Exception as exc:  # noqa: BLE001
            st.error(f"生成失败：{exc}")

    pdf_path = st.session_state.get("pdf_path")
    if pdf_path:
        p = project_path(pdf_path) if not str(pdf_path).startswith(str(project_path())) else None
        from pathlib import Path

        p = Path(pdf_path)
        if p.exists():
            st.download_button("下载 PDF 报告", p.read_bytes(), file_name=p.name,
                               mime="application/pdf")

    st.markdown("#### 数据质量报告")
    q = project_path("reports", "data_quality_summary.json")
    if q.exists():
        import json

        summary = json.loads(q.read_text(encoding="utf-8"))
        cols = st.columns(4)
        cols[0].metric("覆盖月份", len(summary.get("months", [])))
        cols[1].metric("原始记录", f"{summary.get('total_rows_read', 0):,}")
        cols[2].metric("清洗后记录", f"{summary.get('total_rows_kept', 0):,}")
        cols[3].metric("保留率", f"{summary.get('retention_rate', 0) * 100:.2f}%")
        per = pd.DataFrame(summary.get("per_month", []))
        if not per.empty:
            per = per.copy()
            per["month"] = per["month"].astype(str).str.replace(
                r"^(\d{4})(\d{2})$", r"\1-\2", regex=True)
            st.dataframe(
                per.rename(columns={
                    "month": "月份", "rows_read": "原始行数", "rows_kept": "保留行数",
                    "rows_dropped": "删除行数", "retention_rate": "保留率",
                })[["月份", "原始行数", "保留行数", "删除行数", "保留率"]]
                .style.format({"原始行数": "{:,.0f}", "保留行数": "{:,.0f}",
                               "删除行数": "{:,.0f}", "保留率": "{:.2%}"}),
                use_container_width=True, hide_index=True,
            )
    else:
        st.caption("尚未生成 data_quality_summary.json")

    st.markdown("#### 模型评价报告")
    md = _read(("reports", "model_evaluation.md"))
    if md:
        st.markdown(md)
    else:
        st.caption("尚未生成 reports/model_evaluation.md，请运行 `python run.py evaluate`")

    st.markdown("#### 数据来源清单")
    manifest = _read(("reports", "data_source_manifest.json"))
    if manifest:
        with st.expander("查看 data_source_manifest.json"):
            st.code(manifest[:8000], language="json")
