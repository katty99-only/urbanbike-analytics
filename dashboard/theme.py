"""统一的视觉主题：明亮商务数据分析风格。

设计约束：
* 白色卡片 + 浅灰底 + 单一主色（#1F6FEB），避免花哨渐变；
* 图表统一模板，保证跨页面视觉一致；
* 所有布局使用响应式列，禁止出现横向溢出。
"""
from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

PRIMARY = "#1F6FEB"
PRIMARY_LIGHT = "#E8F0FE"
ACCENT = "#F2994A"
SUCCESS = "#2E9E6B"
DANGER = "#D64545"
NEUTRAL = "#6B7280"
GRID = "#EEF1F5"

PALETTE = ["#1F6FEB", "#F2994A", "#2E9E6B", "#8E6FD8", "#D64545", "#12A5B8"]

CSS = """
<style>
    .block-container {padding-top: 3.2rem; padding-bottom: 2.5rem; max-width: 1400px;}
    h1, h2, h3 {font-family: "Segoe UI", "Microsoft YaHei", sans-serif; color: #0F172A;}
    h1 {font-size: 1.75rem !important; font-weight: 650; margin-bottom: .2rem;}
    h2 {font-size: 1.25rem !important; font-weight: 600; margin-top: 1.2rem;}
    h3 {font-size: 1.02rem !important; font-weight: 600;}
    .ub-sub {color: #6B7280; font-size: .88rem; margin-bottom: 1.0rem;}
    .ub-kpi {background: #fff; border: 1px solid #E6EAF0; border-radius: 14px;
             padding: 16px 18px; box-shadow: 0 1px 2px rgba(16,24,40,.04); height: 100%;}
    .ub-kpi .label {color: #6B7280; font-size: .78rem; letter-spacing: .02em; margin-bottom: 6px;}
    .ub-kpi .value {color: #0F172A; font-size: clamp(0.92rem, 2.2vw, 1.55rem);
                    font-weight: 680; line-height: 1.2; white-space: nowrap;
                    font-variant-numeric: tabular-nums;}
    .ub-kpi .hint {color: #8A94A6; font-size: .74rem; margin-top: 6px;}
    .ub-note {background: #F7F9FC; border-left: 3px solid #1F6FEB; padding: 10px 14px;
               border-radius: 6px; color: #334155; font-size: .84rem;}
    .ub-warn {background: #FFF8EC; border-left: 3px solid #F2994A; padding: 10px 14px;
               border-radius: 6px; color: #6B4B1E; font-size: .84rem;}
    div[data-testid="stMetricValue"] {font-size: 1.4rem;}
    section[data-testid="stSidebar"] {background: #FBFCFE; border-right: 1px solid #EDF0F4;}
    .stTabs [data-baseweb="tab"] {font-size: .9rem;}
    .ub-footer {color: #98A2B3; font-size: .75rem; margin-top: 2rem;}
    @media (max-width: 900px) {
        .block-container {padding-left: .8rem; padding-right: .8rem;}
        .ub-kpi {padding: 12px 12px;}
        .ub-kpi .label, .ub-kpi .hint {font-size: .7rem;}
    }
</style>
"""


def apply_theme() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    pio.templates["urbanbike"] = go.layout.Template(
        layout=go.Layout(
            colorway=PALETTE,
            font=dict(family="Segoe UI, Microsoft YaHei, sans-serif", size=12, color="#334155"),
            paper_bgcolor="white",
            plot_bgcolor="white",
            margin=dict(l=10, r=10, t=40, b=10),
            xaxis=dict(gridcolor=GRID, zeroline=False, linecolor="#E6EAF0"),
            yaxis=dict(gridcolor=GRID, zeroline=False, linecolor="#E6EAF0"),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
            hoverlabel=dict(bgcolor="white", font_size=12),
        )
    )
    pio.templates.default = "urbanbike"


def page_header(title: str, subtitle: str = "") -> None:
    st.markdown(f"### {title}")
    if subtitle:
        st.markdown(f"<div class='ub-sub'>{subtitle}</div>", unsafe_allow_html=True)


def kpi(label: str, value: str, hint: str = "") -> str:
    hint_html = f"<div class='hint'>{hint}</div>" if hint else ""
    return (
        f"<div class='ub-kpi'><div class='label'>{label}</div>"
        f"<div class='value'>{value}</div>{hint_html}</div>"
    )


def note(text: str) -> None:
    st.markdown(f"<div class='ub-note'>{text}</div>", unsafe_allow_html=True)


def warn(text: str) -> None:
    st.markdown(f"<div class='ub-warn'>{text}</div>", unsafe_allow_html=True)


def empty_state(text: str = "当前筛选条件下暂无数据") -> None:
    st.info(f"{text}。请调整筛选条件，或先运行数据流水线（`python run.py pipeline`）。")


def fmt_int(n: float | int | None) -> str:
    if n is None:
        return "—"
    return f"{int(n):,}"


def fmt_float(n: float | None, digits: int = 1) -> str:
    if n is None:
        return "—"
    return f"{n:,.{digits}f}"
