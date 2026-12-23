"""页面六：报告中心（CSV / PDF 导出、质量与模型报告查看）。"""
from __future__ import annotations

import io  # noqa: F401
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from dashboard import data
from dashboard.theme import fmt_int
from dashboard.ui import components as ui
from src.config import project_path


def _read(path) -> str:
    p = project_path(*path) if isinstance(path, tuple) else path
    return p.read_text(encoding="utf-8") if p.exists() else ""


def render() -> None:
    ui.page_head(
        "报告中心",
        "导出真实分析结果：CSV 数据、PDF 分析报告、数据质量与模型评价",
        crumb="UrbanBike Analytics · 交付与导出",
        chips=[("导出格式", "CSV / PDF"), ("数据源", "与页面同源")],
    )

    if not data.db_ready():
        ui.empty_state("数据库尚未装载数据")
        return

    # ------------------------------------------------------------------ 数据导出
    ui.section("数据导出", "站点指标、月度统计与站点小时需求（CSV，UTF-8 BOM 便于 Excel 打开）")
    c1, c2, c3 = st.columns(3, gap="medium")
    with c1:
        stations = data.export_frame("stations")
        st.download_button(
            "站点指标 CSV", stations.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"stations_{datetime.now():%Y%m%d}.csv", mime="text/csv",
            use_container_width=True,
        )
        st.caption(f"共 {fmt_int(len(stations))} 行")
    with c2:
        monthly = data.export_frame("monthly")
        st.download_button(
            "月度统计 CSV", monthly.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"monthly_statistics_{datetime.now():%Y%m%d}.csv", mime="text/csv",
            use_container_width=True,
        )
        st.caption(f"共 {fmt_int(len(monthly))} 行")
    with c3:
        hourly = data.export_frame("hourly")
        st.download_button(
            "站点小时需求 CSV（前 20 万行）", hourly.to_csv(index=False).encode("utf-8-sig"),
            file_name=f"hourly_demand_{datetime.now():%Y%m%d}.csv", mime="text/csv",
            use_container_width=True,
        )
        st.caption(f"共 {fmt_int(len(hourly))} 行")

    # ------------------------------------------------------------------ PDF
    ui.section("PDF 分析报告", "由当前数据库与模型指标实时生成，内容与页面数据同源")
    b1, b2 = st.columns([1, 3], gap="medium")
    with b1:
        gen = st.button("生成 PDF 报告", type="primary", use_container_width=True)
    if gen:
        try:
            from src.reporting.pdf_report import build_pdf_report

            path = build_pdf_report()
            st.session_state["pdf_path"] = str(path)
            st.success("报告已生成")
        except Exception as exc:  # noqa: BLE001
            st.error(f"生成失败：{exc}")

    pdf_path = st.session_state.get("pdf_path")
    if pdf_path:
        p = Path(pdf_path)
        if p.exists():
            with b2:
                st.download_button("下载 PDF 报告", p.read_bytes(), file_name=p.name,
                                   mime="application/pdf", use_container_width=True)
                st.caption(f"{p.name} · {p.stat().st_size / 1024:.0f} KB")

    # ------------------------------------------------------------------ 数据质量
    ui.section("数据质量报告", "清洗前后的记录数与每月保留率")
    q = project_path("reports", "data_quality_summary.json")
    if q.exists():
        import json

        summary = json.loads(q.read_text(encoding="utf-8"))
        ui.kpi_grid([
            ui.kpi_card("覆盖月份", str(len(summary.get("months", []))), "完整月度分区", tone="navy",
                        ico="chart"),
            ui.kpi_card("原始记录", fmt_int(summary.get("total_rows_read", 0)), "清洗前", ico="table"),
            ui.kpi_card("清洗后记录", fmt_int(summary.get("total_rows_kept", 0)), "入库有效记录",
                        tone="teal", ico="table"),
            ui.kpi_card("保留率", f"{summary.get('retention_rate', 0) * 100:.2f}%",
                        "删除越界坐标与异常时长", tone="navy", ico="spark"),
        ])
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
        ui.empty_state("尚未生成 data_quality_summary.json")

    # ------------------------------------------------------------------ 模型评价
    ui.section("模型评价报告", "reports/model_evaluation.md")
    md = _read(("reports", "model_evaluation.md"))
    if md:
        with st.container(border=True):
            st.markdown(md)
    else:
        ui.empty_state("尚未生成 reports/model_evaluation.md，请运行 `python run.py evaluate`")

    # ------------------------------------------------------------------ 数据来源
    ui.section("数据来源清单", "原始文件、下载时间与校验信息")
    manifest = _read(("reports", "data_source_manifest.json"))
    if manifest:
        with st.expander("查看 data_source_manifest.json"):
            st.code(manifest[:8000], language="json")
    else:
        ui.empty_state("尚未生成 data_source_manifest.json")

    ui.note(
        "所有导出均直接读取当前数据库与报告文件，不做二次加工；页面数据、CSV 与 PDF 使用同一口径。"
    )
