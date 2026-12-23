"""页面五：运营辅助分析。

严格区分“需求预测”与“车辆库存/调度执行”：本项目没有车辆库存、桩位占用数据，
因此只输出需求侧的优先级参考，不宣称识别缺车、满桩或真实调度需求。
"""
from __future__ import annotations

import streamlit as st

from dashboard import data
from dashboard.components import charts
from dashboard.theme import fmt_int
from dashboard.ui import components as ui


def render() -> None:
    ui.page_head(
        "运营辅助分析",
        "基于需求预测的站点优先级排序，供调度计划参考（非库存状态判断）",
        crumb="UrbanBike Analytics · 运营决策",
        chips=[("口径", "需求侧优先级"), ("不含", "车辆库存 / 桩位占用")],
    )
    ui.warn(
        "本项目不包含车辆库存、桩位占用与调度执行数据，因此以下结果仅代表需求强度与变化，"
        "不等同于“缺车/满桩”判断，也不能直接作为调度工单依据。"
    )

    if not data.db_ready():
        ui.empty_state("数据库尚未装载数据")
        return

    cwin, _ = st.columns([1, 1.75], gap="medium")
    with cwin:
        window = st.select_slider("对比窗口（天）", options=[7, 14, 30, 60], value=30)
    df = data.station_demand_change(window)
    if df.empty:
        ui.empty_state("日需求聚合表为空")
        return

    df = df.dropna(subset=["station_name"]).copy()
    # 需求侧优先级：近窗口日均需求 + 波动（P50/P95 归一化到 0-100）
    df["volatility"] = df["recent_std"].fillna(0)
    p50 = df["recent_daily"].quantile(0.5)
    p95 = df["recent_daily"].quantile(0.95)
    span = max(p95 - p50, 1e-6)
    df["demand_score"] = ((df["recent_daily"] - p50) / span).clip(0, 1) * 70
    vol_p90 = df["volatility"].quantile(0.9)
    df["vol_score"] = (df["volatility"] / max(vol_p90, 1e-6)).clip(0, 1) * 30
    df["priority_score"] = (df["demand_score"] + df["vol_score"]).round(1)

    total = int(df["recent_total"].sum())
    top_station = df.sort_values("priority_score", ascending=False).iloc[0]
    rising = int((df["change_pct"] > 0).sum())
    falling = int((df["change_pct"] < 0).sum())

    ui.kpi_grid([
        ui.kpi_card("监测站点数", fmt_int(len(df)), f"窗口 {window} 天", tone="navy", ico="pin"),
        ui.kpi_card("日均总需求", fmt_int(total / window), f"近 {window} 天累计 {fmt_int(total)} 次",
                    ico="bike", unit="次/天"),
        ui.kpi_card("需求上升站点", fmt_int(rising), f"另有 {fmt_int(falling)} 站下降", tone="teal",
                    ico="spark"),
        ui.kpi_card("最高优先级站点", str(top_station["station_name"])[:18],
                    f"得分 {top_station['priority_score']:.1f}", tone="navy", ico="chart"),
    ])

    ui.section("需求最高 / 最低站点", "按近窗口日均出发需求排序")
    c5, c6 = st.columns(2, gap="medium")
    with c5:
        top = df.nlargest(12, "recent_daily").rename(columns={"station_name": "站点"})
        top["站点"] = top["站点"].str.slice(0, 24)
        st.plotly_chart(
            charts.bar(top.sort_values("recent_daily"), "站点", "recent_daily",
                       f"日均需求 Top 12（近 {window} 天）", horizontal=True, height=400,
                       value_fmt=".0f"),
            use_container_width=True,
        )
    with c6:
        low = df[df["recent_daily"] > 0].nsmallest(12, "recent_daily").rename(
            columns={"station_name": "站点"})
        low["站点"] = low["站点"].str.slice(0, 24)
        st.plotly_chart(
            charts.bar(low.sort_values("recent_daily", ascending=False), "站点", "recent_daily",
                       "日均需求最低 12 站（刻度独立）", horizontal=True, height=400, value_fmt=".1f"),
            use_container_width=True,
        )
        st.caption("注：下图为独立刻度（日均 0–2 次量级），柱长不可与上图直接比较。")

    ui.section("站点需求变化", "本窗口 vs 上一窗口，仅比较上一窗口日均 ≥ 1 次的站点")
    chg = df.dropna(subset=["change_pct"]).copy()
    chg = chg[chg["prev_daily"] >= 1]
    increasing = chg.nlargest(10, "change_pct")
    decreasing = chg.nsmallest(10, "change_pct")
    c7, c8 = st.columns(2, gap="medium")
    fmt_cols = {"上一窗口日均": "{:.1f}", "本窗口日均": "{:.1f}", "变化(%)": "{:+.1f}"}
    cols = {"station_name": "站点", "prev_daily": "上一窗口日均",
            "recent_daily": "本窗口日均", "change_pct": "变化(%)"}
    with c7:
        st.caption("环比增幅最大")
        st.dataframe(
            increasing[["station_name", "prev_daily", "recent_daily", "change_pct"]]
            .rename(columns=cols).style.format(fmt_cols),
            use_container_width=True, hide_index=True, height=300,
        )
    with c8:
        st.caption("环比降幅最大")
        st.dataframe(
            decreasing[["station_name", "prev_daily", "recent_daily", "change_pct"]]
            .rename(columns=cols).style.format(fmt_cols),
            use_container_width=True, hide_index=True, height=300,
        )

    ui.section("调度优先级参考", "优先级得分 = 需求水平分 70% + 需求波动分 30%")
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
        "得分按窗口内 P50/P95 与波动 P90 归一化到 0–100；100 表示需求水平与波动都已进入前 5% 区间。"
        "分数高代表“需求强且不稳定”，只用于排班/巡检关注顺序，不代表车辆缺口数量。"
    )

    ui.section("单站需求走势", "选择站点查看窗口内逐日出发量")
    station = st.selectbox("选择站点", pri["station_name"].tolist())
    sid = pri.loc[pri["station_name"] == station, "station_id"].iloc[0]
    trend = data.query_station_daily(sid)
    if not trend.empty:
        st.plotly_chart(charts.area(trend, "demand_date", "departures", f"{station} 每日出发量",
                                    height=300), use_container_width=True)
    else:
        ui.empty_state()
