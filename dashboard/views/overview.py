"""页面一：数据总览。"""
from __future__ import annotations

import streamlit as st

from dashboard import data
from dashboard.components import charts
from dashboard.theme import empty_state, fmt_float, fmt_int, kpi, note, page_header


def render() -> None:
    page_header("数据总览", "Citi Bike 纽约市公开骑行数据的规模、结构与时间趋势")

    if not data.db_ready():
        empty_state("数据库尚未装载数据")
        return

    d = data.overview()
    s = d["summary"]

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        st.markdown(kpi("总骑行量", fmt_int(s["total_trips"]), "全窗口累计"), unsafe_allow_html=True)
    with c2:
        st.markdown(kpi("日均骑行量", fmt_int(s["avg_daily_trips"]), f"{s['active_days']} 个有效日"),
                    unsafe_allow_html=True)
    with c3:
        st.markdown(kpi("平均骑行时长", f"{fmt_float(s['avg_duration_minutes'])} 分钟",
                        f"中位数 {fmt_float(s['median_duration_minutes'])} 分钟"), unsafe_allow_html=True)
    with c4:
        st.markdown(kpi("活跃站点数", fmt_int(s["active_stations"]), "窗口内产生过骑行的站点"),
                    unsafe_allow_html=True)
    with c5:
        member_share = 0.0
        us = d["user_share"]
        if not us.empty and us["trips"].sum():
            member_share = float(us.loc[us["user_type"] == "member", "trips"].sum()) / us["trips"].sum() * 100
        st.markdown(kpi("会员骑行占比", f"{member_share:.1f}%", "member / 全部骑行"), unsafe_allow_html=True)

    st.write("")
    left, right = st.columns([2, 1])
    with left:
        m = d["monthly"].copy()
        m["month_label"] = m["month"].astype(str).str.replace(r"^(\d{4})(\d{2})$", r"\1-\2", regex=True)
        st.plotly_chart(charts.line(m, "month_label", "trips", "月度骑行量趋势", y_title="骑行次数",
                                    month_x=True),
                        use_container_width=True)
    with right:
        st.plotly_chart(charts.donut(d["user_share"], "user_type", "trips", "用户类型构成"),
                        use_container_width=True)

    left2, right2 = st.columns([2, 1])
    with left2:
        st.plotly_chart(charts.area(d["daily"], "d", "trips", "每日骑行量变化"), use_container_width=True)
    with right2:
        st.plotly_chart(charts.donut(d["bike_share"], "bike_type", "trips", "车型构成"),
                        use_container_width=True)

    st.markdown("#### 月度明细")
    ms = d["monthly_stats"].copy()
    if ms.empty:
        empty_state()
        return
    ms["member_ratio"] = (ms["member_trips"] / ms["total_trips"] * 100).round(1)
    ms["weekend_ratio"] = (ms["weekend_trips"] / ms["total_trips"] * 100).round(1)
    show = ms[[
        "month_key", "total_trips", "active_stations", "avg_duration_minutes",
        "median_duration_minutes", "member_ratio", "weekend_ratio", "electric_trips",
    ]].rename(columns={
        "month_key": "月份", "total_trips": "骑行量", "active_stations": "活跃站点",
        "avg_duration_minutes": "平均时长(分)", "median_duration_minutes": "中位时长(分)",
        "member_ratio": "会员占比(%)", "weekend_ratio": "周末占比(%)", "electric_trips": "电助力骑行",
    })
    st.dataframe(
        show.style.format({
            "骑行量": "{:,.0f}", "平均时长(分)": "{:.1f}", "中位时长(分)": "{:.1f}",
            "会员占比(%)": "{:.1f}", "周末占比(%)": "{:.1f}", "电助力骑行": "{:,.0f}",
        }),
        use_container_width=True, hide_index=True,
    )

    note(
        "指标口径：一次骑行 = 一条 ride_id 记录；日均骑行量 = 总骑行量 / 实际有骑行发生的天数。"
        "电助力骑行按 rideable_type 中含 electric 的记录统计，历史文件中该字段可能缺失。"
    )
