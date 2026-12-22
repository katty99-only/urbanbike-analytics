"""页面五：运营辅助分析。

严格区分“需求预测”与“车辆库存/调度执行”：本项目没有车辆库存、桩位占用数据，
因此只输出需求侧的优先级参考，不宣称识别缺车、满桩或真实调度需求。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from dashboard import data
from dashboard.components import charts
from dashboard.theme import empty_state, fmt_float, fmt_int, page_header, warn
from src.config import get_config


def render() -> None:
    page_header("运营辅助分析", "基于需求预测的站点优先级排序，供调度计划参考（非库存状态判断）")

    warn(
        "本项目不包含车辆库存、桩位占用与调度执行数据，因此以下结果**仅代表需求强度与变化**，"
        "不等同于“缺车/满桩”判断，也不能直接作为调度工单依据。"
    )

    if not data.db_ready():
        empty_state("数据库尚未装载数据")
        return

    window = st.select_slider("对比窗口（天）", options=[7, 14, 30, 60], value=30)
    df = data.station_demand_change(window)
    if df.empty:
        empty_state("日需求聚合表为空")
        return

    df = df.dropna(subset=["station_name"]).copy()
    # 需求侧优先级：近窗口日均需求 + 波动（用 P50/P95 归一化到 0-100）
    df["volatility"] = df["recent_std"].fillna(0)
    p50 = df["recent_daily"].quantile(0.5)
    p95 = df["recent_daily"].quantile(0.95)
    span = max(p95 - p50, 1e-6)
    df["demand_score"] = ((df["recent_daily"] - p50) / span).clip(0, 1) * 70
    vol_p90 = df["volatility"].quantile(0.9)
    df["vol_score"] = (df["volatility"] / max(vol_p90, 1e-6)).clip(0, 1) * 30
    df["priority_score"] = (df["demand_score"] + df["vol_score"]).round(1)

    total = int(df["recent_total"].sum())
    c1, c2, c3, c4 = st.columns(4)
    c1.markdown(f"**站点数**　{fmt_int(len(df))}")
    c2.markdown(f"**近 {window} 天日均总需求**　{fmt_int(total / window)}")
    c3.markdown(f"**需求上升站点**　{fmt_int((df['change_pct'] > 0).sum())}")
    c4.markdown(f"**最高优先级站点**　{df.sort_values('priority_score', ascending=False).iloc[0]['station_name']}")

    st.markdown("#### 需求最高 / 最低站点")
    c5, c6 = st.columns(2)
    with c5:
        top = df.nlargest(12, "recent_daily").rename(columns={"station_name": "站点"})
        st.plotly_chart(charts.bar(top, "站点", "recent_daily", f"近 {window} 天日均需求 Top 12",
                                   horizontal=True, height=400), use_container_width=True)
    with c6:
        low = df[df["recent_daily"] > 0].nsmallest(12, "recent_daily").rename(
            columns={"station_name": "站点"})
        st.plotly_chart(charts.bar(low, "站点", "recent_daily", "日均需求最低 12 站",
                                   horizontal=True, height=400), use_container_width=True)

    st.markdown("#### 站点需求变化")
    chg = df.dropna(subset=["change_pct"]).copy()
    chg = chg[chg["prev_daily"] >= 1]
    increasing = chg.nlargest(10, "change_pct")
    decreasing = chg.nsmallest(10, "change_pct")
    c7, c8 = st.columns(2)
    with c7:
        st.caption("环比增幅最大（近窗口 vs 上一窗口）")
        st.dataframe(
            increasing[["station_name", "prev_daily", "recent_daily", "change_pct"]]
            .rename(columns={"station_name": "站点", "prev_daily": "上一窗口日均",
                             "recent_daily": "本窗口日均", "change_pct": "变化(%)"})
            .style.format({"上一窗口日均": "{:.1f}", "本窗口日均": "{:.1f}", "变化(%)": "{:+.1f}"}),
            use_container_width=True, hide_index=True, height=300,
        )
    with c8:
        st.caption("环比降幅最大")
        st.dataframe(
            decreasing[["station_name", "prev_daily", "recent_daily", "change_pct"]]
            .rename(columns={"station_name": "站点", "prev_daily": "上一窗口日均",
                             "recent_daily": "本窗口日均", "change_pct": "变化(%)"})
            .style.format({"上一窗口日均": "{:.1f}", "本窗口日均": "{:.1f}", "变化(%)": "{:+.1f}"}),
            use_container_width=True, hide_index=True, height=300,
        )

    st.markdown("#### 调度优先级参考")
    pri = df.sort_values("priority_score", ascending=False).head(40)
    st.dataframe(
        pri[["station_name", "recent_daily", "recent_std", "change_pct", "priority_score", "lat", "lng"]]
        .rename(columns={"station_name": "站点", "recent_daily": "日均需求", "recent_std": "需求波动",
                         "change_pct": "环比变化(%)", "priority_score": "优先级得分",
                         "lat": "纬度", "lng": "经度"})
        .style.format({"日均需求": "{:.1f}", "需求波动": "{:.1f}", "环比变化(%)": "{:+.1f}",
                       "优先级得分": "{:.1f}"}),
        use_container_width=True, hide_index=True, height=420,
    )
    st.caption(
        "优先级得分 = 需求水平分（70%）+ 需求波动分（30%），按窗口内 P50/P95 与波动 P90 归一化到 0–100。"
    )

    st.markdown("#### 单站需求走势")
    station = st.selectbox("选择站点", pri["station_name"].tolist())
    sid = pri.loc[pri["station_name"] == station, "station_id"].iloc[0]
    trend = data.query_station_daily(sid)
    if not trend.empty:
        st.plotly_chart(charts.area(trend, "demand_date", "departures", f"{station} 每日出发量"),
                        use_container_width=True)
