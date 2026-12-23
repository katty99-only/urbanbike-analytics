"""主题入口（兼容层）。

历史代码从 `dashboard.theme` 导入颜色与格式化函数；现在真正的定义都在 `dashboard.ui`。
本模块只做转发，保证旧调用不破，新代码应直接 `from dashboard.ui import ...`。
"""
from __future__ import annotations

import streamlit as st

from dashboard.ui import chart_theme, components, styles, tokens
from dashboard.ui.components import (  # noqa: F401 - 兼容旧导入
    empty_state,
    fmt_float,
    fmt_int,
    page_head,
    section,
)
from dashboard.ui.components import kpi_card, note, warn

# 颜色别名（旧名字 → 新令牌）
PRIMARY = tokens.BLUE
PRIMARY_LIGHT = tokens.TINT_BLUE
ACCENT = tokens.TEAL
SUCCESS = tokens.SUCCESS
DANGER = tokens.DANGER
NEUTRAL = tokens.TEXT_2
GRID = "#EFF3F8"
NAVY = tokens.NAVY
PALETTE = tokens.PALETTE
CSS = styles.CSS


def apply_theme() -> None:
    """注入全站样式并注册 Plotly 模板。"""
    st.markdown(styles.CSS, unsafe_allow_html=True)
    chart_theme.register()


def page_header(title: str, subtitle: str = "") -> None:
    """旧版页面标题（新页面请用 components.page_head 以获得更完整的信息条）。"""
    components.page_head(title, subtitle)


def kpi(label: str, value: str, hint: str = "") -> str:
    """旧版 KPI 卡片（返回 HTML 片段）。"""
    return components.kpi_card(label, value, hint)
