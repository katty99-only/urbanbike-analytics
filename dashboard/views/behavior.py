"""页面二：出行行为分析（时间维度 + 用户行为）。"""
from __future__ import annotations

import streamlit as st

from dashboard import data
from dashboard.components import charts
from dashboard.ui import components as ui
from src.database.query import DOW_NAMES


def _chips() -> list[tuple[str, str]]:
    months = data.months()
    window = f"{ui.fmt_month(months[0])} ~ {ui.fmt_month(months[-1])}" if months else "—"
    return [("数据窗口", window), ("分析维度", "小时 / 星期 / 用户类型")]


def render() -> None:
    if not data.db_ready():
        ui.page_head("出行行为分析", "数据库尚未装载数据")
        ui.empty_state("数据库尚未装载数据")
        return

    d = data.behavior()
    t = d["temporal"]
    u = d["users"]

    ui.page_head(
        "出行行为分析",
        "小时分布、星期规律、工作日与周末差异，以及会员与单次用户的行为对比",
        crumb="UrbanBike Analytics · 行为洞察",
        chips=_chips(),
    )

    # ---------------------------------------------------------------- 峰值 KPI
    peaks = t["peaks"].copy()
    ww = t["weekday_weekend"].copy()
    dur = u["duration"].copy()
    if not peaks.empty:
        wk = peaks[peaks["day_type"] == "工作日"]
        we = peaks[peaks["day_type"] == "周末"]
        total_trips = float(ww["trips"].sum()) if not ww.empty else 0.0
        wk_share = 0.0
        if total_trips:
            wk_row = ww[ww["day_type"] == "工作日"]
            if not wk_row.empty:
                wk_share = float(wk_row["trips"].iloc[0]) / total_trips * 100
        cards = []
        if not wk.empty:
            r = wk.iloc[0]
            cards.append(ui.kpi_card("工作日高峰", f"{int(r['hour']):02d}:00",
                                     f"{ui.fmt_int(r['trips'])} 次出发", tone="navy", ico="clock"))
        if not we.empty:
            r = we.iloc[0]
            cards.append(ui.kpi_card("周末高峰", f"{int(r['hour']):02d}:00",
                                     f"{ui.fmt_int(r['trips'])} 次出发", tone="teal", ico="clock"))
        cards.append(ui.kpi_card("工作日骑行占比", f"{wk_share:.1f}", "工作日 / 全部骑行",
                                 ico="calendar", unit="%"))
        mem = dur[dur["user_type"] == "member"]
        cas = dur[dur["user_type"] == "casual"]
        if not mem.empty and not cas.empty:
            cards.append(ui.kpi_card("会员 / 单次平均时长",
                                     f"{mem['avg_duration'].iloc[0]:.1f} / {cas['avg_duration'].iloc[0]:.1f}",
                                     "会员更短、单次更休闲", tone="teal", ico="bike", unit="分钟",
                                     size="sm"))
        ui.kpi_grid(cards)

    # ---------------------------------------------------------------- 时间规律
    ui.section("时间规律", "全窗口小时与星期分布，反映通勤双峰与周末休闲差异")
    c1, c2 = st.columns([1.15, 1], gap="medium")
    with c1:
        st.plotly_chart(charts.line(t["hourly"], "hour", "trips", "全天小时分布", y_title="骑行次数"),
                        use_container_width=True)
    with c2:
        wk_df = t["weekday"].copy()
        wk_df["day_name"] = wk_df["dow"].map(lambda i: DOW_NAMES[int(i)])
        st.plotly_chart(charts.bar(wk_df, "day_name", "trips", "星期分布", height=330),
                        use_container_width=True)

    hb = t["hour_by_daytype"].copy()
    hb["day_type"] = hb["day_type"].map({"weekday": "工作日", "weekend": "周末"})
    st.plotly_chart(
        charts.line(hb, "hour", "trips", "工作日与周末的小时曲线", color="day_type",
                    y_title="骑行次数", height=340),
        use_container_width=True,
    )

    # ---------------------------------------------------------------- 热力图
    ui.section("星期 × 小时热力分布", "颜色越深表示该时段骑行越集中")
    hm = t["heatmap"]
    if not hm.empty:
        pivot = hm.pivot(index="dow", columns="hour", values="trips").fillna(0)
        pivot.index = [DOW_NAMES[int(i)] for i in pivot.index]
        pivot = pivot.iloc[::-1]  # 让周一出现在顶部
        st.plotly_chart(charts.heatmap(pivot, "", x_title="小时", y_title=""), use_container_width=True)
    else:
        ui.empty_state()

    # ---------------------------------------------------------------- 用户对比
    ui.section("用户行为对比", "会员以通勤为主，单次用户更偏休闲、时长更长")
    c3, c4 = st.columns(2, gap="medium")
    with c3:
        hu = u["hourly"].copy()
        hu["user_type"] = hu["user_type"].map({"member": "会员", "casual": "单次用户"})
        st.plotly_chart(charts.line(hu, "hour", "trips", "不同用户的出行时段", color="user_type",
                                    y_title="骑行次数", height=330), use_container_width=True)
    with c4:
        du = u["duration"].copy()
        du["user_type"] = du["user_type"].map({"member": "会员", "casual": "单次用户"})
        du["时长"] = du["avg_duration"].round(1)
        st.plotly_chart(
            charts.bar(du, "user_type", "时长", "平均骑行时长对比", height=330, text=True,
                       value_fmt=".1f"),
            use_container_width=True,
        )

    st.plotly_chart(
        charts.histogram(d["duration_sample"], "骑行时长分布（≤90 分钟）", nbins=45),
        use_container_width=True,
    )

    # ---------------------------------------------------------------- 明细表
    ui.section("用户类型 × 工作日/周末", "骑行次数与平均时长（分钟）")
    dt = u["daytype"].copy()
    dt["user_type"] = dt["user_type"].map({"member": "会员", "casual": "单次用户"})
    st.dataframe(
        dt.rename(columns={"user_type": "用户类型", "day_type": "日期类型",
                           "trips": "骑行次数", "avg_duration": "平均时长(分)"})
        .style.format({"骑行次数": "{:,.0f}", "平均时长(分)": "{:.1f}"}),
        use_container_width=True, hide_index=True,
    )

    ui.section("热门站点（按用户类型）", "窗口内累计出发骑行次数")
    c5, c6 = st.columns(2, gap="medium")
    with c5:
        m = u["top_member"].rename(columns={"station_name": "站点", "trips": "骑行次数"})
        st.caption("会员热门出发站")
        st.dataframe(m[["站点", "骑行次数"]].style.format({"骑行次数": "{:,.0f}"}),
                     use_container_width=True, hide_index=True, height=280)
    with c6:
        cs = u["top_casual"].rename(columns={"station_name": "站点", "trips": "骑行次数"})
        st.caption("单次用户热门出发站")
        st.dataframe(cs[["站点", "骑行次数"]].style.format({"骑行次数": "{:,.0f}"}),
                     use_container_width=True, hide_index=True, height=280)

    ui.note(
        "分析口径：数据仅包含 member（会员/订阅）与 casual（单次/短期通行证）两种订阅类型，"
        "不含收入、职业等个人属性，因此本节只描述骑行行为差异，不对用户身份做推断。"
    )
