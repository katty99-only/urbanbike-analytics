"""可复用 UI 组件（纯 Streamlit 原生控件 + 受控 HTML/CSS）。

约定：
* 组件只负责“怎么显示”，数据一律由调用方传入真实值；
* 不产生任何假数据，也不接受“美化用”的虚拟数值；
* 返回 `st.radio` 的选中项等，保证交互链路还是 Streamlit 自己那套。
"""
from __future__ import annotations

import html
from datetime import datetime

import streamlit as st

from dashboard.ui import tokens as T

# ------------------------------------------------------------------ 图标
_ICONS = {
    "bike": "<circle cx='5.5' cy='17' r='3.2'/><circle cx='18.5' cy='17' r='3.2'/>"
            "<path d='M9 17h5l-2.5-6H8M13.5 11 16 17M14 6h3M8 9l2-3h3'/>",
    "calendar": "<rect x='3' y='5' width='18' height='16' rx='2'/><path d='M8 3v4M16 3v4M3 11h18'/>",
    "clock": "<circle cx='12' cy='12' r='9'/><path d='M12 7v5l3.5 2'/>",
    "pin": "<path d='M12 21s7-6.3 7-11a7 7 0 1 0-14 0c0 4.7 7 11 7 11Z'/><circle cx='12' cy='10' r='2.6'/>",
    "users": "<circle cx='9' cy='8' r='3.4'/><path d='M3 20a6 6 0 0 1 12 0M16.5 5.2a3.4 3.4 0 0 1 0 6.6M17.5 20a5.6 5.6 0 0 0-1.2-3.5'/>",
    "chart": "<path d='M4 19V9M10 19V5M16 19v-7M22 19H2'/>",
    "spark": "<path d='M3 16l5-6 4 3 5-7 4 5'/>",
}


def icon(name: str, size: int = 15) -> str:
    d = _ICONS.get(name, _ICONS["chart"])
    return (f"<svg viewBox='0 0 24 24' width='{size}' height='{size}' fill='none' "
            f"stroke='currentColor' stroke-width='1.8' stroke-linecap='round' "
            f"stroke-linejoin='round'>{d}</svg>")


# ------------------------------------------------------------------ 侧边栏
def brand() -> None:
    bike = ("<svg viewBox='0 0 24 24'><circle cx='5.5' cy='17' r='3.2'/><circle cx='18.5' cy='17' r='3.2'/>"
            "<path d='M9 17h5l-2.5-6H8M13.5 11 16 17M14 6h3M8 9l2-3h3'/></svg>")
    st.markdown(
        f"<div class='ub-brand'><div class='mark'>{bike}</div>"
        f"<div><div class='name'>{T.APP_NAME}</div><div class='sub'>{T.APP_TAGLINE}</div></div></div>",
        unsafe_allow_html=True,
    )


def nav(pages: list[str], key: str = "nav") -> str:
    st.markdown("<div class='ub-navlabel'>分析导航</div>", unsafe_allow_html=True)
    return st.radio("导航", pages, key=key, label_visibility="collapsed")


def status_panel(connected: bool, backend: str, window: str, version: str,
                 updated: str | None = None) -> None:
    dot = "ok" if connected else "bad"
    state = "已连接" if connected else "未就绪"
    rows = [
        f"<div class='row'><span class='dot {dot}'></span><div>数据库 <b>{state}</b>"
        f" · {html.escape(backend)}</div></div>",
        f"<div class='row'><span class='dot ok'></span><div>数据窗口 <b>{html.escape(window)}</b></div></div>",
    ]
    if updated:
        rows.append(
            f"<div class='row'><span class='dot ok'></span><div>更新于 <b>{html.escape(updated)}</b></div></div>")
    st.markdown(f"<div class='ub-status'>{''.join(rows)}</div>", unsafe_allow_html=True)
    st.markdown(
        f"<div class='ub-foot'>数据来源：{T.DATA_SOURCE}<br/>版本 v{version}</div>",
        unsafe_allow_html=True,
    )


# ------------------------------------------------------------------ 页面头部
def page_head(title: str, desc: str = "", crumb: str = "", chips: list[tuple[str, str]] | None = None) -> None:
    parts = ["<div class='ub-head'>"]
    if crumb:
        parts.append(f"<div class='ub-crumb'>{html.escape(crumb)}</div>")
    parts.append(f"<h1 class='page-title'>{html.escape(title)}</h1>")
    if desc:
        parts.append(f"<p class='desc'>{html.escape(desc)}</p>")
    if chips:
        chips_html = "".join(
            f"<span class='ub-chip'><span class='d'></span>{html.escape(k)} <b>{html.escape(v)}</b></span>"
            for k, v in chips
        )
        parts.append(f"<div class='ub-meta'>{chips_html}</div>")
    parts.append("</div>")
    st.markdown("".join(parts), unsafe_allow_html=True)


def section(title: str, hint: str = "") -> None:
    st.markdown(
        f"<div class='ub-section'><h3 class='sec-title'>{html.escape(title)}</h3>"
        f"<span class='hint'>{html.escape(hint)}</span></div>",
        unsafe_allow_html=True,
    )


# ------------------------------------------------------------------ KPI
def kpi_card(label: str, value: str, hint: str = "", tone: str = "blue",
             ico: str = "chart", unit: str = "", size: str = "") -> str:
    unit_html = f"<span class='unit'>{html.escape(unit)}</span>" if unit else ""
    hint_html = f"<div class='hint'>{html.escape(hint)}</div>" if hint else ""
    cls = " ".join(x for x in ["kpi", tone if tone != "blue" else "", size] if x)
    return (
        f"<div class='{cls}'>"
        f"<div class='bar'></div>"
        f"<div class='top'><span class='label'>{html.escape(label)}</span>"
        f"<span class='ico'>{icon(ico)}</span></div>"
        f"<div class='value'>{html.escape(value)}{unit_html}</div>{hint_html}</div>"
    )


def kpi_grid(cards: list[str]) -> None:
    st.markdown(f"<div class='kpi-grid'>{''.join(cards)}</div>", unsafe_allow_html=True)


# ------------------------------------------------------------------ 提示
def note(text: str) -> None:
    st.markdown(f"<div class='ub-note'>{text}</div>", unsafe_allow_html=True)


def warn(text: str) -> None:
    st.markdown(f"<div class='ub-warn'>{text}</div>", unsafe_allow_html=True)


def badge(text: str, kind: str = "info") -> str:
    return f"<span class='ub-badge {kind}'>{html.escape(text)}</span>"


def empty_state(text: str = "当前筛选条件下暂无数据") -> None:
    st.markdown(
        f"<div class='ub-note'>{html.escape(text)}。请调整筛选条件，或先运行数据流水线"
        f"（<code>python run.py pipeline</code>）。</div>",
        unsafe_allow_html=True,
    )


# ------------------------------------------------------------------ 格式化
def fmt_int(n: float | int | None) -> str:
    if n is None:
        return "—"
    return f"{int(round(n)):,}"


def fmt_float(n: float | None, digits: int = 1) -> str:
    if n is None:
        return "—"
    return f"{n:,.{digits}f}"


def fmt_compact(n: float | int | None) -> str:
    """1,234,567 → 123.5 万；保持中文可读性。"""
    if n is None:
        return "—"
    n = float(n)
    if abs(n) >= 1e8:
        return f"{n / 1e8:,.2f} 亿"
    if abs(n) >= 1e4:
        return f"{n / 1e4:,.1f} 万"
    return f"{n:,.0f}"


def fmt_month(key: str) -> str:
    key = str(key)
    return f"{key[:4]}-{key[4:]}" if len(key) == 6 and key.isdigit() else key


def fmt_ts(value: str | None) -> str:
    """把 ISO 时间串转成本地可读格式，失败则原样返回。"""
    if not value:
        return "—"
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return value
