"""页面二：出行行为分析（时间维度 + 用户行为）。"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard import data
from dashboard.components import charts
from dashboard.theme import empty_state, note, page_header
from src.database.query import DOW_NAMES


def render() -> None:
    page_header("出行行为分析", "小时分布、星期规律、工作日与周末差异，以及会员与单次用户的行为对比")

    if not data.db_ready():
        empty_state("数据库尚未装载数据")
        return

    d = data.behavior()
    t = d["temporal"]
    u = d["users"]

    st.markdown("#### 时间规律")
    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(charts.line(t["hourly"], "hour", "trips", "全天小时分布", y_title="骑行次数"),
                        use_container_width=True)
    with c2:
        wk = t["weekday"].copy()
        wk["day_name"] = wk["dow"].map(lambda i: DOW_NAMES[int(i)])
        st.plotly_chart(charts.bar(wk, "day_name", "trips", "星期分布"), use_container_width=True)

    hb = t["hour_by_daytype"].copy()
    hb["day_type"] = hb["day_type"].map({"weekday": "工作日", "weekend": "周末"})
    st.plotly_chart(charts.line(hb, "hour", "trips", "工作日与周末的小时曲线", color="day_type",
                                y_title="骑行次数", height=340), use_container_width=True)

    peaks = t["peaks"]
    if not peaks.empty:
        cols = st.columns(len(peaks))
        for col, (_, r) in zip(cols, peaks.iterrows()):
            with col:
                st.metric(f"{r['day_type']}高峰 {int(r['hour']):02d}:00", f"{int(r['trips']):,} 次")

    st.markdown("#### 星期 × 小时热力图")
    hm = t["heatmap"]
    if not hm.empty:
        pivot = hm.pivot(index="dow", columns="hour", values="trips").fillna(0)
        pivot.index = [DOW_NAMES[int(i)] for i in pivot.index]
        st.plotly_chart(charts.heatmap(pivot, "骑行需求的星期-小时分布", x_title="小时", y_title=""),
                        use_container_width=True)

    st.markdown("#### 用户行为对比")
    c3, c4 = st.columns(2)
    with c3:
        hu = u["hourly"].copy()
        hu["user_type"] = hu["user_type"].map({"member": "会员", "casual": "单次用户"})
        st.plotly_chart(charts.line(hu, "hour", "trips", "不同用户的出行时段", color="user_type",
                                    y_title="骑行次数"), use_container_width=True)
    with c4:
        du = u["duration"].copy()
        du["user_type"] = du["user_type"].map({"member": "会员", "casual": "单次用户"})
        st.plotly_chart(charts.grouped_bar(du, "user_type", "avg_duration", None,
                                           "平均骑行时长对比（分钟）", height=320),
                        use_container_width=True)

    st.plotly_chart(charts.histogram(d["duration_sample"], "骑行时长分布（≤90 分钟）",
                                     nbins=45, x_title="分钟"), use_container_width=True)

    st.markdown("#### 用户类型 × 工作日/周末")
    dt = u["daytype"].copy()
    dt["user_type"] = dt["user_type"].map({"member": "会员", "casual": "单次用户"})
    dt["day_type"] = dt["day_type"].astype(str)
    st.dataframe(
        dt.rename(columns={"user_type": "用户类型", "day_type": "日期类型",
                           "trips": "骑行次数", "avg_duration": "平均时长(分)"})
        .style.format({"骑行次数": "{:,.0f}", "平均时长(分)": "{:.1f}"}),
        use_container_width=True, hide_index=True,
    )

    st.markdown("#### 热门站点（按用户类型）")
    c5, c6 = st.columns(2)
    with c5:
        st.caption("会员热门出发站")
        m = u["top_member"].rename(columns={"station_name": "站点", "trips": "骑行次数"})
        st.dataframe(m[["站点", "骑行次数"]].style.format({"骑行次数": "{:,.0f}"}),
                     use_container_width=True, hide_index=True, height=280)
    with c6:
        st.caption("单次用户热门出发站")
        cs = u["top_casual"].rename(columns={"station_name": "站点", "trips": "骑行次数"})
        st.dataframe(cs[["站点", "骑行次数"]].style.format({"骑行次数": "{:,.0f}"}),
                     use_container_width=True, hide_index=True, height=280)

    note(
        "分析口径：数据仅包含 member（会员/订阅）与 casual（单次/短期通行证）两种订阅类型，"
        "不含收入、职业等个人属性，因此本节只描述骑行行为差异，不对用户身份做推断。"
    )
