"""Plotly 统一主题。

所有图表都必须经过 `apply(fig)`，从而共享同一套字体、网格、图例位置、悬停样式。
"""
from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio

from dashboard.ui import tokens as T

TEMPLATE_NAME = "urbanbike"


def register() -> None:
    """注册并设为默认模板（幂等，可在每次 rerun 调用）。"""
    pio.templates[TEMPLATE_NAME] = go.layout.Template(
        layout=go.Layout(
            colorway=T.PALETTE,
            font=dict(family=T.FONT_STACK, size=12, color="#5A6678"),
            paper_bgcolor=T.CARD,
            plot_bgcolor=T.CARD,
            title=dict(x=0, xanchor="left", y=0.97, yanchor="top",
                       font=dict(size=13.5, color=T.NAVY, family=T.FONT_STACK),
                       pad=dict(b=6)),
            margin=dict(l=6, r=6, t=46, b=8),
            xaxis=dict(gridcolor="#EFF3F8", zeroline=False, linecolor=T.BORDER,
                       tickfont=dict(size=11, color=T.TEXT_2), title=dict(font=dict(size=11)),
                       automargin=True),
            yaxis=dict(gridcolor="#EFF3F8", zeroline=False, linecolor=T.BORDER,
                       tickfont=dict(size=11, color=T.TEXT_2), title=dict(font=dict(size=11)),
                       automargin=True),
            legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0,
                        font=dict(size=11), bgcolor="rgba(0,0,0,0)"),
            hoverlabel=dict(bgcolor="#FFFFFF", bordercolor=T.BORDER,
                            font=dict(size=12, color=T.TEXT, family=T.FONT_STACK)),
            hovermode="x unified",
            separators=".,",
            modebar=dict(bgcolor="rgba(0,0,0,0)", color=T.TEXT_2, activecolor=T.BLUE),
        )
    )
    pio.templates.default = TEMPLATE_NAME


def apply(fig: go.Figure, height: int | None = None,
          legend_below: bool = False, show_title: bool = True) -> go.Figure:
    """统一收口：图例位置、边距、标题开关。"""
    if height:
        fig.update_layout(height=height)
    fig.update_layout(legend_title_text="")  # 图例不显示列名，避免暴露字段名
    if legend_below:
        fig.update_layout(legend=dict(orientation="h", yanchor="top", y=-0.18, x=0),
                          margin=dict(b=54))
    if not show_title:
        fig.update_layout(title=None, margin=dict(t=16))
    return fig


def thousands(fig: go.Figure, axis: str = "y") -> go.Figure:
    """数值轴紧凑单位：大数用 12k / 3.4M，小数避免出现 500m 这类 SI 前缀。"""
    vals: list[float] = []
    for tr in fig.data:
        seq = getattr(tr, axis, None)
        if seq is None:
            continue
        for v in seq:
            if isinstance(v, (int, float)) and v == v:
                vals.append(abs(float(v)))
    amax = max(vals) if vals else 0.0
    if amax and amax < 10:
        tickformat = ",.1f"
    elif amax and amax < 1000:
        tickformat = ",.0f"
    else:
        tickformat = "~s"
    key = f"{axis}axis"
    fig.update_layout(**{key: dict(tickformat=tickformat)})
    return fig
