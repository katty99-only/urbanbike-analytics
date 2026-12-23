"""页面一：数据总览。"""
from __future__ import annotations

import streamlit as st

from dashboard import data
from dashboard.components import charts
from dashboard.theme import fmt_float, fmt_int
from dashboard.ui import components as ui


def _chips(s: dict) -> list[tuple[str, str]]:
    snap = data.snapshot_meta()
    months = data.months()
    window = f"{ui.fmt_month(months[0])} ~ {ui.fmt_month(months[-1])}" if months else "—"
    updated = ui.fmt_ts(snap.get("generated_at") or snap.get("snapshot_at"))
    return [
        ("数据窗口", window),
        ("数据更新时间", updated),
        ("累计样本", f"{fmt_int(s.get('total_trips'))} 次骑行"),
    ]


def render() -> None:
    if not data.db_ready():
        ui.page_head("数据总览", "数据库尚未装载数据")
        ui.empty_state("数据库尚未装载数据")
        return

    d = data.overview()
    s = d["summary"]
    extra = data.home_extra()

    ui.page_head(
        "数据总览",
        "Citi Bike 纽约市公开骑行数据的规模、结构与时间趋势",
        crumb="UrbanBike Analytics · 分析平台",
        chips=_chips(s),
    )

    us = d["user_share"]
    member_share = 0.0
    if not us.empty and us["trips"].sum():
        member_share = float(us.loc[us["user_type"] == "member", "trips"].sum()) / us["trips"].sum() * 100
    us = us.copy()
    us["用户类型"] = us["user_type"].map({"member": "会员", "casual": "单次用户"}).fillna(us["user_type"])

    ui.kpi_grid([
        ui.kpi_card("总骑行量", fmt_int(s["total_trips"]), "全窗口累计", tone="navy", ico="bike"),
        ui.kpi_card("日均骑行量", fmt_int(s["avg_daily_trips"]), f"{s['active_days']} 个有效日", ico="calendar"),
        ui.kpi_card("平均骑行时长", fmt_float(s["avg_duration_minutes"]), 
                    f"中位数 {fmt_float(s['median_duration_minutes'])} 分钟", tone="teal", ico="clock",
                    unit="分钟"),
        ui.kpi_card("活跃站点数", fmt_int(s["active_stations"]), "窗口内产生过骑行的站点", ico="pin"),
        ui.kpi_card("会员骑行占比", f"{member_share:.1f}", "member / 全部骑行", tone="teal", ico="users",
                    unit="%"),
    ])

    # ------------------------------------------------------------ 趋势 + 用户构成
    ui.section("出行规模与用户结构", "月度趋势按自然月统计，环形图为中心汇总口径")
    left, right = st.columns([2.1, 1], gap="medium")
    with left:
        m = d["monthly"].copy()
        m["month_label"] = m["month"].astype(str).str.replace(r"^(\d{4})(\d{2})$", r"\1-\2", regex=True)
        st.plotly_chart(
            charts.line(m, "month_label", "trips", "月度骑行量趋势", y_title="骑行次数", month_x=True),
            use_container_width=True,
        )
    with right:
        st.plotly_chart(
            charts.donut(us, "用户类型", "trips", "用户类型构成", center_label="累计骑行", unit=" 次"),
            use_container_width=True,
        )

    # ------------------------------------------------------------ 每日曲线 + 车型
    left2, right2 = st.columns([2.1, 1], gap="medium")
    with left2:
        st.plotly_chart(charts.area(d["daily"], "d", "trips", "每日骑行量变化"), use_container_width=True)
    with right2:
        bike = d["bike_share"].copy()
        bike["车型"] = bike["bike_type"].map(
            {"electric_bike": "电动自行车", "classic_bike": "经典车"}).fillna(bike["bike_type"])
        st.plotly_chart(
            charts.donut(bike, "车型", "trips", "车型构成", center_label="累计骑行",
                         unit=" 次"),
            use_container_width=True,
        )

    # ------------------------------------------------------------ 新增分析区块
    ui.section("热门站点 TOP 10", "按窗口内累计出发 / 到达骑行次数排序")
    c1, c2 = st.columns(2, gap="medium")
    dep = extra["top_departure"].copy()
    arr = extra["top_arrival"].copy()
    with c1:
        if dep.empty:
            ui.empty_state()
        else:
            dep["站名"] = dep["station_name"].str.slice(0, 26)
            st.plotly_chart(
                charts.bar(dep.sort_values("departures"), "站名", "departures", "热门出发站",
                           horizontal=True, height=340),
                use_container_width=True,
            )
    with c2:
        if arr.empty:
            ui.empty_state()
        else:
            arr["站名"] = arr["station_name"].str.slice(0, 26)
            st.plotly_chart(
                charts.bar(arr.sort_values("arrivals"), "站名", "arrivals", "热门到达站",
                           horizontal=True, height=340),
                use_container_width=True,
            )

    ui.section("时间规律与近期变化", "工作日 / 周末差异、峰值时段与最近 30 天需求变化")
    c3, c4, c5 = st.columns(3, gap="medium")
    ww = extra["weekday_weekend"]
    with c3:
        if ww.empty:
            ui.empty_state()
        else:
            st.plotly_chart(
                charts.donut(ww, "day_type", "trips", "工作日 vs 周末", height=290,
                             center_label="累计骑行", unit=" 次"),
                use_container_width=True,
            )
    with c4:
        ph = extra["peak_hours"].copy()
        wk = ph[ph["day_type"] == "工作日"].sort_values("hour")
        if wk.empty:
            ui.empty_state()
        else:
            peak = wk.loc[wk["trips"].idxmax()]
            top3 = wk.nlargest(3, "trips").sort_values("hour")
            top3["时段"] = top3["hour"].apply(lambda h: f"{int(h):02d}:00")
            st.plotly_chart(
                charts.bar(top3, "时段", "trips", "工作日高峰时段（前三）", height=290),
                use_container_width=True,
            )
            st.caption(f"峰值出现在 {int(peak['hour']):02d}:00，{fmt_int(peak['trips'])} 次出发。")
    with c5:
        recent = extra["recent"]
        if not recent:
            ui.empty_state("暂无近期序列")
        else:
            chg = recent.get("change_pct")
            st.plotly_chart(
                charts.area(recent["series"], "d", "trips", "最近 30 天每日骑行量", height=250),
                use_container_width=True,
            )
            if chg is None:
                st.caption(f"近 30 天累计 {fmt_int(recent['last30_total'])} 次（上一周期无可比数据）。")
            else:
                arrow = "↑" if chg >= 0 else "↓"
                kind = "ok" if chg >= 0 else "bad"
                st.markdown(
                    f"近 30 天累计 {fmt_int(recent['last30_total'])} 次，"
                    f"较前 30 天 {ui.badge(f'{arrow} {abs(chg):.1f}%', kind)}"
                    f"　<span style='color:#97A2B4;font-size:.74rem'>截至 {recent['last_date']}</span>",
                    unsafe_allow_html=True,
                )

    # ------------------------------------------------------------ 明细表
    ui.section("月度明细", "点击列头可排序，右上角可下载")
    ms = d["monthly_stats"].copy()
    if ms.empty:
        ui.empty_state()
        return
    ms["member_ratio"] = (ms["member_trips"] / ms["total_trips"] * 100).round(1)
    ms["weekend_ratio"] = (ms["weekend_trips"] / ms["total_trips"] * 100).round(1)
    ms["month_key"] = ms["month_key"].astype(str).map(ui.fmt_month)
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

    ui.note(
        "指标口径：一次骑行 = 一条 ride_id 记录；日均骑行量 = 总骑行量 / 实际有骑行发生的天数。"
        "电助力骑行按 rideable_type 中含 electric 的记录统计，历史文件中该字段可能缺失。"
        "近 30 天环比仅在同长度窗口间比较，不平滑、不外推。"
    )
