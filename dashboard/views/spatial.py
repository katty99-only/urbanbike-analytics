"""页面三：空间分析（站点分布、热门站点、OD 流向、地理热点）。"""
from __future__ import annotations

import streamlit as st

from dashboard import data
from dashboard.components import charts
from dashboard.theme import fmt_int
from dashboard.ui import components as ui


def render() -> None:
    ui.page_head(
        "空间分析",
        "站点级需求分布、热门站点排名与主要 OD 流向；坐标已过滤到纽约市范围",
        crumb="UrbanBike Analytics · 空间分布",
        chips=[("坐标范围", "40.45–41.10 N / -74.35–-73.55 W"), ("过滤", "越界坐标已置空")],
    )

    if not data.db_ready():
        ui.empty_state("数据库尚未装载数据")
        return

    d = data.spatial()
    stations = d["stations"]
    if stations.empty:
        ui.empty_state("站点数据为空")
        return

    ui.kpi_grid([
        ui.kpi_card("有有效坐标的站点", fmt_int(len(stations)), "参与地图与热点统计", tone="navy", ico="pin"),
        ui.kpi_card("单站最高出发量", fmt_int(stations["total_trips"].max()), "窗口内累计", ico="bike",
                    unit="次"),
        ui.kpi_card("OD 流向数", fmt_int(len(d["od"])), "流量 ≥ 30 次的站点对", tone="teal", ico="spark"),
    ])

    ui.section("站点地图", "按累计骑行量排序展示前 N 个站点")
    ctl1, ctl2 = st.columns([1, 2.2], gap="medium")
    with ctl1:
        basemap = st.radio(
            "底图模式", ["在线底图", "离线坐标图"], index=0, horizontal=False,
            help="在线底图需要能访问 OpenStreetMap / Carto 瓦片服务；内网或受限网络请切换为离线坐标图。",
        )
    with ctl2:
        top_n = st.slider("显示站点数量", 50, min(1500, len(stations)), 400, step=50)
    sub = stations.head(top_n)
    if basemap == "在线底图":
        fig_stations = charts.scatter_map(sub, "lat", "lng", "total_trips", name="station_name",
                                          hover=["total_trips", "departures", "arrivals"])
    else:
        fig_stations = charts.scatter_static(sub, "lat", "lng", "total_trips", name="station_name")
    st.plotly_chart(fig_stations, use_container_width=True)

    ui.section("热门站点排名", "窗口内累计出发 / 到达骑行次数")
    c4, c5 = st.columns(2, gap="medium")
    with c4:
        dep = d["top_departures"].head(12).rename(columns={"station_name": "站点"})
        dep["站点"] = dep["站点"].str.slice(0, 24)
        st.plotly_chart(
            charts.bar(dep.sort_values("departures"), "站点", "departures", "出发量 Top 12",
                       horizontal=True, height=380),
            use_container_width=True,
        )
    with c5:
        arr = d["top_arrivals"].head(12).rename(columns={"station_name": "站点"})
        arr["站点"] = arr["站点"].str.slice(0, 24)
        st.plotly_chart(
            charts.bar(arr.sort_values("arrivals"), "站点", "arrivals", "到达量 Top 12",
                       horizontal=True, height=380),
            use_container_width=True,
        )

    ui.section("OD 流向", "起终点连线示意，线宽代表流量大小")
    od = d["od_map"]
    if od.empty:
        ui.empty_state("暂无满足阈值的 OD 流向")
    else:
        if basemap == "在线底图":
            st.plotly_chart(charts.od_map(od, top_n=100), use_container_width=True)
        else:
            st.plotly_chart(charts.od_static(od, top_n=100), use_container_width=True)
        st.caption("连线为起终点直线示意，非实际骑行路径。")
        od_tbl = d["od"].head(15).copy()
        od_tbl["origin_id"] = od_tbl["origin_id"].astype(float).round().astype("int64")
        od_tbl["dest_id"] = od_tbl["dest_id"].astype(float).round().astype("int64")
        st.dataframe(
            od_tbl.rename(columns={
                "origin_id": "出发站 ID", "dest_id": "到达站 ID", "trips": "骑行次数",
            }).style.format({"骑行次数": "{:,.0f}"}),
            use_container_width=True, hide_index=True,
        )

    ui.section("地理热点（0.02° 网格近似）", "出发量最高的网格，仅用于观察聚集，不代表行政区划")
    grid = d["grid"]
    if not grid.empty:
        grid = grid.copy()
        grid["网格"] = grid["lat_bin"].astype(str) + ", " + grid["lng_bin"].astype(str)
        st.plotly_chart(
            charts.bar(grid.head(15), "网格", "departures", "出发量最高的网格", horizontal=True,
                       height=380),
            use_container_width=True,
        )
    else:
        ui.empty_state()

    ui.note(
        "坐标处理：清洗阶段按纽约市经纬度范围过滤（纬度 40.45–41.10，经度 -74.35–-73.55），"
        "越界或缺失坐标被置空，不会出现在地图与网格统计中。"
    )
