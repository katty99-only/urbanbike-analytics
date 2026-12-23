"""可复用图表构件。

统一走 `dashboard.ui.chart_theme` 的模板：同样的字体、网格、图例、悬停样式；
这里只负责“选对图形 + 把真实数据放进去”。
"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from dashboard.ui import chart_theme, tokens as T

__all__ = [
    "line", "area", "bar", "grouped_bar", "donut", "histogram", "heatmap",
    "scatter_map", "od_map", "scatter_static", "od_static",
    "model_compare", "feature_importance", "actual_vs_pred",
]


def _finish(fig: go.Figure, height: int, legend_below: bool = False) -> go.Figure:
    chart_theme.apply(fig, height=height, legend_below=legend_below)
    fig.update_layout(dragmode=False)
    return fig


# ------------------------------------------------------------------ 时序
def line(df: pd.DataFrame, x: str, y: str, title: str = "", color: str | None = None,
         y_title: str = "", height: int = 320, month_x: bool = False,
         fill: bool = True, markers: bool = False) -> go.Figure:
    """折线（可选面积填充），用于月度/每日/趋势类序列。"""
    fig = px.line(df, x=x, y=y, color=color, title=title, markers=markers,
                  color_discrete_sequence=T.PALETTE)
    fig.update_traces(line=dict(width=2.2, shape="spline", smoothing=0.55),
                      marker=dict(size=5))
    if fill and not color:
        fig.update_traces(fill="tozeroy", fillcolor="rgba(52,120,246,.10)")
    fig.update_layout(yaxis_title=y_title, xaxis_title="", hovermode="x unified")
    if month_x:
        fig.update_xaxes(tickformat="%Y-%m", hoverformat="%Y-%m", dtick="M2", tick0="2025-12-01")
        fig.update_layout(hovermode="x unified")
    chart_theme.thousands(fig, "y")
    return _finish(fig, height, legend_below=bool(color))


def area(df: pd.DataFrame, x: str, y: str, title: str = "", height: int = 320,
         y_title: str = "", tickformat: str = "%m-%d") -> go.Figure:
    fig = go.Figure(go.Scatter(
        x=df[x], y=df[y], mode="lines", fill="tozeroy",
        line=dict(color=T.BLUE, width=2, shape="spline", smoothing=0.4),
        fillcolor="rgba(52,120,246,.12)",
        hovertemplate="%{x}<br>骑行量 %{y:,.0f}<extra></extra>",
    ))
    fig.update_layout(title=title, xaxis_title="", yaxis_title=y_title)
    fig.update_xaxes(tickformat=tickformat, hoverformat="%Y-%m-%d")
    chart_theme.thousands(fig, "y")
    return _finish(fig, height)


# ------------------------------------------------------------------ 对比
def bar(df: pd.DataFrame, x: str, y: str, title: str = "", horizontal: bool = False,
        color: str | None = None, height: int = 340, text: bool = True,
        value_fmt: str | None = None, highlight: str | None = None) -> go.Figure:
    """柱状图；`highlight` 指定某类别的颜色强调（用于“最优模型”“最高站点”）。

    横向条形图默认用紧凑单位（165k）标注，避免长数字被画布裁切；悬停仍显示精确值。
    """
    fmt = value_fmt or (".4~s" if horizontal else ",.0f")
    if color is not None:
        fig = px.bar(df, x=x, y=y, color=color, title=title, barmode="group",
                     color_discrete_sequence=T.PALETTE)
    else:
        colors = [T.BLUE] * len(df)
        if highlight is not None and x in df.columns:
            colors = [T.TEAL if str(v) == str(highlight) else "#C9D9F5" for v in df[x]]
        fig = go.Figure(go.Bar(
            x=df[x] if not horizontal else df[y],
            y=df[y] if not horizontal else df[x],
            orientation="h" if horizontal else "v",
            marker=dict(color=colors, line=dict(width=0)),
            text=df[y],
            texttemplate=f"%{{text:{fmt}}}" if text else None,
            textposition="outside",
            textfont=dict(size=10.5, color=T.TEXT_2),
            cliponaxis=False,
            hovertemplate=("%{y}<br>%{x:,.0f}<extra></extra>" if horizontal
                           else "%{x}<br>%{y:,.0f}<extra></extra>"),
        ))
    fig.update_traces(marker_line_width=0)
    if horizontal:
        fig.update_layout(xaxis=dict(title=""), yaxis=dict(title="", autorange="reversed"),
                          margin=dict(r=58))
        chart_theme.thousands(fig, "x")
    else:
        fig.update_layout(xaxis=dict(title=""), yaxis=dict(title=""))
        chart_theme.thousands(fig, "y")
    fig.update_layout(title=title)
    return _finish(fig, height)


def grouped_bar(df: pd.DataFrame, x: str, y: str, color: str, title: str = "",
                height: int = 320, barmode: str = "group") -> go.Figure:
    fig = px.bar(df, x=x, y=y, color=color, title=title, barmode=barmode,
                 color_discrete_sequence=T.PALETTE)
    fig.update_traces(marker_line_width=0)
    fig.update_layout(xaxis_title="", yaxis_title="")
    chart_theme.thousands(fig, "y")
    return _finish(fig, height, legend_below=True)


# ------------------------------------------------------------------ 构成
def donut(df: pd.DataFrame, names: str, values: str, title: str = "", height: int = 300,
          center_label: str = "合计", center_value: str | None = None,
          colors: list[str] | None = None, unit: str = "") -> go.Figure:
    fig = px.pie(df, names=names, values=values, hole=0.64, title=title,
                 color_discrete_sequence=colors or T.PALETTE)
    fig.update_traces(
        textposition="outside", textinfo="percent",
        textfont=dict(size=11, color=T.TEXT_2),
        marker=dict(line=dict(color="#FFFFFF", width=2)),
        hovertemplate="%{label}<br>%{value:,.0f}" + f"{unit}<extra></extra>",
    )
    total = df[values].sum()
    total_txt = center_value if center_value is not None else f"{total:,.0f}"
    fig.add_annotation(text=f"<span style='font-size:11px;color:{T.TEXT_2}'>{center_label}</span><br>"
                            f"<b style='font-size:17px;color:{T.NAVY}'>{total_txt}</b>",
                       showarrow=False, font=dict(family=T.FONT_STACK))
    fig.update_layout(legend=dict(orientation="h", yanchor="top", y=-0.02, x=0.5, xanchor="center"),
                      margin=dict(l=8, r=8, t=44, b=8))
    return _finish(fig, height)


def histogram(series: pd.Series, title: str = "", nbins: int = 30,
              color: str = T.BLUE, height: int = 300) -> go.Figure:
    fig = go.Figure(go.Histogram(x=series, nbinsx=nbins, marker=dict(color=color),
                                 opacity=.85, hovertemplate="时长 %{x} 分钟<br>%{y:,} 次<extra></extra>"))
    fig.update_layout(title=title, xaxis_title="骑行时长（分钟）", yaxis_title="骑行次数", bargap=.05)
    chart_theme.thousands(fig, "y")
    return _finish(fig, height)


# ------------------------------------------------------------------ 热力
def heatmap(pivot: pd.DataFrame, title: str = "", height: int = 340,
            x_title: str = "", y_title: str = "") -> go.Figure:
    fig = go.Figure(go.Heatmap(
        z=pivot.values, x=[str(c) for c in pivot.columns], y=[str(i) for i in pivot.index],
        colorscale=[[0, "#F4F8FF"], [0.35, "#BFD6FB"], [0.7, "#5B95F7"], [1, T.NAVY]],
        hovertemplate="%{y} · %{x}<br>%{z:,.0f}<extra></extra>",
        colorbar=dict(thickness=10, outlinewidth=0, tickfont=dict(size=10, color=T.TEXT_2)),
        xgap=1.5, ygap=1.5,
    ))
    fig.update_layout(title=title, xaxis_title=x_title, yaxis_title=y_title)
    return _finish(fig, height)


# ------------------------------------------------------------------ 空间
def scatter_map(df: pd.DataFrame, lat: str, lng: str, size: str, name: str = "",
                hover: list[str] | None = None, height: int = 520,
                color: str | None = None, zoom: float = 10.9) -> go.Figure:
    """基于 open-street-map 的散点地图，无需 Mapbox token。"""
    kwargs: dict = dict(lat=lat, lon=lng, size=size, height=height,
                        color=color, color_continuous_scale=[[0, "#C9DCF8"], [1, T.BLUE]],
                        size_max=18)
    if name:
        kwargs["hover_name"] = name
    if hover:
        kwargs["hover_data"] = hover
    if color is None:
        kwargs["color_discrete_sequence"] = [T.BLUE]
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
            line=dict(width=1 + 4 * (r["trips"] / max_trips), color="rgba(52,120,246,0.5)"),
            hoverinfo="skip", showlegend=False,
        ))
    fig.add_trace(_trace(
        lon=d["o_lng"], lat=d["o_lat"], mode="markers",
        marker=dict(size=6, color=T.NAVY),
        text=[f"{o} → {s}：{n:,} 次" for o, s, n in zip(d["origin_id"], d["dest_id"], d["trips"])],
        hoverinfo="text", showlegend=False,
    ))
    fig.update_layout(
        map=dict(style="open-street-map", center=dict(lat=40.73, lon=-73.97), zoom=10.9),
        height=height, margin=dict(l=0, r=0, t=0, b=0),
    )
    return fig


def scatter_static(df: pd.DataFrame, lat: str, lng: str, size: str, name: str = "",
                   height: int = 520, color: str | None = None) -> go.Figure:
    """离线坐标散点图：不依赖任何在线瓦片，用真实经纬度等比例绘制。"""
    kwargs: dict = dict(x=lng, y=lat, size=size, height=height,
                        color_continuous_scale=[[0, "#C9DCF8"], [1, T.BLUE]], size_max=18)
    if name:
        kwargs["hover_name"] = name
    if color is None:
        kwargs["color"] = size
    fig = px.scatter(df, **kwargs)
    fig.update_traces(marker=dict(opacity=0.85, line=dict(width=0)))
    fig.update_layout(margin=dict(l=10, r=10, t=10, b=10),
                      xaxis_title="经度", yaxis_title="纬度",
                      coloraxis_colorbar=dict(thickness=10, outlinewidth=0, len=0.7))
    fig.update_yaxes(scaleanchor="x", scaleratio=1)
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
            line=dict(width=1 + 4 * (r["trips"] / max_trips), color="rgba(52,120,246,0.45)"),
            hoverinfo="skip", showlegend=False,
        ))
    fig.add_trace(go.Scatter(
        x=d["o_lng"], y=d["o_lat"], mode="markers",
        marker=dict(size=5, color=T.NAVY),
        text=[f"{o} → {s}：{n:,} 次" for o, s, n in zip(d["origin_id"], d["dest_id"], d["trips"])],
        hoverinfo="text", showlegend=False,
    ))
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=10, b=10),
                      xaxis_title="经度", yaxis_title="纬度")
    fig.update_yaxes(scaleanchor="x", scaleratio=1)
    return fig


# ------------------------------------------------------------------ 模型
def model_compare(df: pd.DataFrame, metric: str = "test_mae", height: int = 320) -> go.Figure:
    d = df.sort_values(metric)
    best = str(d.iloc[0]["model"])
    colors = [T.BLUE if str(m) != best else T.TEAL for m in d["model"]]
    fig = go.Figure(go.Bar(
        x=d[metric], y=d["model"], orientation="h",
        marker=dict(color=colors, line=dict(width=0)),
        text=[f"{v:.3f}" for v in d[metric]], textposition="outside",
        textfont=dict(size=11, color=T.TEXT_2), cliponaxis=False,
    ))
    fig.update_layout(title="模型对比（测试集 MAE，越低越好）", xaxis_title="MAE（次/站点·小时）",
                      yaxis_title="", margin=dict(r=30))
    return _finish(fig, height)


def feature_importance(imp: pd.DataFrame, top: int = 15, height: int = 380) -> go.Figure:
    d = imp.head(top).iloc[::-1]
    fig = go.Figure(go.Bar(
        x=d["importance"], y=d["feature"], orientation="h",
        marker=dict(color=T.BLUE, line=dict(width=0)),
        text=[f"{v:.3f}" for v in d["importance"]], textposition="outside",
        textfont=dict(size=10.5, color=T.TEXT_2), cliponaxis=False,
    ))
    fig.update_layout(title="", xaxis_title="重要性", yaxis_title="")
    return _finish(fig, height)


def actual_vs_pred(df: pd.DataFrame, height: int = 360) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=df["target_hour"], y=df["actual"], name="实际值",
                             mode="lines", line=dict(color=T.NAVY, width=1.8)))
    fig.add_trace(go.Scatter(x=df["target_hour"], y=df["predicted"], name="预测值",
                             mode="lines", line=dict(color=T.TEAL, width=1.8, dash="dot")))
    fig.update_layout(title="实际值 vs 预测值（站点小时出发量）",
                      xaxis_title="", yaxis_title="出发骑行次数")
    fig.update_xaxes(tickformat="%m-%d", hoverformat="%Y-%m-%d %H:%M")
    fig.update_yaxes(hoverformat=",.0f")
    return _finish(fig, height, legend_below=True)
