"""可复用图表构件。所有图表都由 plotly 生成，保证交互与统一风格。"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from dashboard.theme import NEUTRAL, PALETTE, PRIMARY


def line(df: pd.DataFrame, x: str, y: str, title: str = "", color: str | None = None,
         y_title: str = "", height: int = 320, month_x: bool = False) -> go.Figure:
    fig = px.line(df, x=x, y=y, color=color, title=title, markers=False,
                  color_discrete_sequence=PALETTE)
    fig.update_traces(line=dict(width=2.2))
    fig.update_layout(height=height, yaxis_title=y_title, xaxis_title="", hovermode="x unified")
    if month_x:
        # 形如 "2025-12" 的月份标签：按时间轴每隔 2 个月刻度，标签统一 YYYY-MM，避免窄屏堆叠
        fig.update_xaxes(tickformat="%Y-%m", hoverformat="%Y-%m", dtick="M2", tick0="2025-12-01")
    if color:
        # 多系列时把图例放到绘图区下方，避免与标题重叠
        fig.update_layout(legend=dict(orientation="h", yanchor="top", y=-0.18, x=0),
                          margin=dict(b=50))
    return fig


def area(df: pd.DataFrame, x: str, y: str, title: str = "", height: int = 320) -> go.Figure:
    fig = go.Figure(go.Scatter(x=df[x], y=df[y], mode="lines", fill="tozeroy",
                               line=dict(color=PRIMARY, width=2),
                               fillcolor="rgba(31,111,235,.10)"))
    fig.update_layout(title=title, height=height, xaxis_title="", yaxis_title="")
    return fig


def bar(df: pd.DataFrame, x: str, y: str, title: str = "", horizontal: bool = False,
        color: str | None = None, height: int = 340, text: bool = True) -> go.Figure:
    if horizontal:
        fig = px.bar(df, x=y, y=x, orientation="h", title=title, color=color,
                     color_discrete_sequence=PALETTE, text=y)
        fig.update_layout(yaxis=dict(autorange="reversed"))
    else:
        fig = px.bar(df, x=x, y=y, title=title, color=color,
                     color_discrete_sequence=PALETTE, text=y)
    if text:
        fig.update_traces(texttemplate="%{text:,.0f}", textposition="outside", cliponaxis=False)
    fig.update_layout(height=height, xaxis_title="", yaxis_title="", bargap=0.28)
    return fig


def grouped_bar(df: pd.DataFrame, x: str, y: str, color: str, title: str = "",
                height: int = 340, barmode: str = "group") -> go.Figure:
    fig = px.bar(df, x=x, y=y, color=color, barmode=barmode, title=title,
                 color_discrete_sequence=PALETTE)
    fig.update_layout(height=height, xaxis_title="", yaxis_title="")
    return fig


def donut(df: pd.DataFrame, names: str, values: str, title: str = "", height: int = 300) -> go.Figure:
    fig = px.pie(df, names=names, values=values, hole=0.62, title=title,
                 color_discrete_sequence=PALETTE)
    fig.update_traces(textinfo="percent", textfont_size=12)
    fig.update_layout(height=height, legend=dict(orientation="h", y=-0.1))
    return fig


def histogram(series: pd.Series, title: str = "", nbins: int = 30, color: str = PRIMARY,
              height: int = 320, x_title: str = "") -> go.Figure:
    fig = go.Figure(go.Histogram(x=series, nbinsx=nbins, marker_color=color, opacity=0.9))
    fig.update_layout(title=title, height=height, xaxis_title=x_title, yaxis_title="骑行次数",
                      bargap=0.05)
    return fig


def heatmap(pivot: pd.DataFrame, title: str = "", height: int = 340,
            x_title: str = "", y_title: str = "") -> go.Figure:
    fig = go.Figure(go.Heatmap(
        z=pivot.values, x=list(pivot.columns), y=list(pivot.index),
        colorscale=[[0, "#F4F8FF"], [0.4, "#9FC0F5"], [0.75, "#3D7FE0"], [1, "#0B3F91"]],
        colorbar=dict(thickness=10),
    ))
    fig.update_layout(title=title, height=height, xaxis_title=x_title, yaxis_title=y_title)
    return fig


def scatter_map(df: pd.DataFrame, lat: str, lng: str, size: str, name: str = "",
                hover: list[str] | None = None, height: int = 520,
                color: str | None = None, zoom: float = 10.2) -> go.Figure:
    """基于 open-street-map 的散点地图，无需 Mapbox token。"""
    kwargs: dict = dict(
        lat=lat, lon=lng, size=size, height=height,
        color=color, color_continuous_scale="Blues",
    )
    if name:
        kwargs["hover_name"] = name
    if hover:
        kwargs["hover_data"] = hover
    if color is None:
        kwargs["color_discrete_sequence"] = [PRIMARY]
    # plotly 7 起 mapbox 系列 API 改名为 map（scatter_mapbox → scatter_map）
    _scatter_map = getattr(px, "scatter_map", None) or px.scatter_mapbox
    fig = _scatter_map(df, **kwargs)
    fig.update_layout(
        map=dict(style="open-street-map", center=dict(lat=40.73, lon=-73.97), zoom=zoom),
        margin=dict(l=0, r=0, t=0, b=0),
    )
    return fig


def od_map(od: pd.DataFrame, height: int = 560, top_n: int = 120) -> go.Figure:
    """OD 流向图：起点 -> 终点连线，线宽随流量变化。"""
    d = od.head(top_n)
    fig = go.Figure()
    max_trips = max(d["trips"].max(), 1) if len(d) else 1
    _trace = getattr(go, "Scattermap", None) or go.Scattermapbox
    for _, r in d.iterrows():
        fig.add_trace(_trace(
            lon=[r["o_lng"], r["d_lng"], None], lat=[r["o_lat"], r["d_lat"], None],
            mode="lines",
            line=dict(width=1 + 4 * (r["trips"] / max_trips), color="rgba(31,111,235,0.55)"),
            hoverinfo="skip", showlegend=False,
        ))
    fig.add_trace(_trace(
        lon=d["o_lng"], lat=d["o_lat"], mode="markers",
        marker=dict(size=5, color=PRIMARY),
        text=[f"{o} → {s}：{n:,} 次" for o, s, n in zip(d["origin_id"], d["dest_id"], d["trips"])],
        hoverinfo="text", showlegend=False,
    ))
    fig.update_layout(
        map=dict(style="open-street-map", center=dict(lat=40.73, lon=-73.97), zoom=10.2),
        height=height, margin=dict(l=0, r=0, t=0, b=0),
    )
    return fig


def scatter_static(df: pd.DataFrame, lat: str, lng: str, size: str, name: str = "",
                   height: int = 520, color: str | None = None) -> go.Figure:
    """离线坐标散点图：不使用任何在线瓦片，仅按经纬度作图。

    用于无法访问 OSM/Carto 瓦片服务的网络环境（底图会留白）时替代地图。
    """
    kwargs: dict = dict(x=lng, y=lat, size=size, height=height,
                        color_continuous_scale=[[0, "#C9DCF8"], [1, "#1F6FEB"]], size_max=22)
    if name:
        kwargs["hover_name"] = name
    if color is None:
        kwargs["color"] = size
    fig = px.scatter(df, **kwargs)
    fig.update_traces(marker=dict(opacity=0.8))
    fig.update_layout(margin=dict(l=10, r=10, t=10, b=10),
                      xaxis_title="经度", yaxis_title="纬度")
    fig.update_yaxes(scaleanchor="x", scaleratio=1)   # 等比例坐标，避免形状被拉伸
    return fig


def od_static(od: pd.DataFrame, height: int = 520, top_n: int = 120) -> go.Figure:
    """离线 OD 流向图：经纬度平面上的起终点连线。"""
    d = od.head(top_n)
    fig = go.Figure()
    max_trips = max(d["trips"].max(), 1) if len(d) else 1
    for _, r in d.iterrows():
        fig.add_trace(go.Scatter(
            x=[r["o_lng"], r["d_lng"], None], y=[r["o_lat"], r["d_lat"], None],
            mode="lines",
            line=dict(width=1 + 4 * (r["trips"] / max_trips), color="rgba(31,111,235,0.55)"),
            hoverinfo="skip", showlegend=False,
        ))
    fig.add_trace(go.Scatter(
        x=d["o_lng"], y=d["o_lat"], mode="markers",
        marker=dict(size=5, color=PRIMARY),
        text=[f"{o} → {s}：{n:,} 次" for o, s, n in zip(d["origin_id"], d["dest_id"], d["trips"])],
        hoverinfo="text", showlegend=False,
    ))
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=10, b=10),
                      xaxis_title="经度", yaxis_title="纬度")
    fig.update_yaxes(scaleanchor="x", scaleratio=1)
    return fig


def model_compare(df: pd.DataFrame, metric: str = "test_mae", height: int = 320) -> go.Figure:
    d = df.sort_values(metric)
    fig = go.Figure(go.Bar(
        x=d[metric], y=d["model"], orientation="h",
        marker_color=[PRIMARY if i == 0 else "#9DB7E8" for i in range(len(d))],
        text=[f"{v:.3f}" for v in d[metric]], textposition="outside",
    ))
    fig.update_layout(height=height, xaxis_title=metric, yaxis_title="", bargap=0.3)
    return fig


def feature_importance(imp: pd.DataFrame, top: int = 15, height: int = 380) -> go.Figure:
    d = imp.head(top).sort_values("importance")
    fig = go.Figure(go.Bar(x=d["importance"], y=d["feature"], orientation="h",
                           marker_color=PRIMARY,
                           text=[f"{v:.3f}" for v in d["importance"]], textposition="outside"))
    fig.update_layout(height=height, xaxis_title="重要性", yaxis_title="", bargap=0.3)
    return fig


def actual_vs_pred(df: pd.DataFrame, height: int = 360) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=df["target_hour"], y=df["actual"], mode="lines",
                             name="实际", line=dict(color=NEUTRAL, width=1.6)))
    fig.add_trace(go.Scatter(x=df["target_hour"], y=df["predicted"], mode="lines",
                             name="预测", line=dict(color=PRIMARY, width=1.8)))
    fig.update_layout(height=height, xaxis_title="", yaxis_title="每小时出发量",
                      hovermode="x unified")
    return fig
