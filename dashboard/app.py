"""UrbanBike Analytics —— Streamlit 应用入口。

运行：streamlit run dashboard/app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

# 允许 `streamlit run dashboard/app.py` 时导入项目包
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dashboard import data  # noqa: E402
from dashboard.views import behavior, forecast, operations, overview, reports, spatial  # noqa: E402
from dashboard.theme import apply_theme  # noqa: E402
from src.database.query import backend  # noqa: E402

PAGES = {
    "数据总览": overview.render,
    "出行行为分析": behavior.render,
    "空间分析": spatial.render,
    "需求预测": forecast.render,
    "运营辅助分析": operations.render,
    "报告中心": reports.render,
}


def main() -> None:
    st.set_page_config(
        page_title="UrbanBike Analytics · 城市共享单车出行分析与预测",
        page_icon="🚲",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    apply_theme()

    with st.sidebar:
        st.markdown("## 🚲 UrbanBike Analytics")
        st.caption("Citi Bike NYC · 出行需求分析与预测")
        choice = st.radio("导航", list(PAGES.keys()), label_visibility="collapsed")
        st.divider()
        try:
            ready = data.db_ready()
        except Exception:  # noqa: BLE001
            ready = False
        st.caption(f"数据库：{'已连接' if ready else '未就绪'} · {backend()}")
        ms = data.months() if ready else []
        if ms:
            st.caption(f"数据窗口：{ms[0]} ~ {ms[-1]}（{len(ms)} 个月）")
        st.divider()
        st.caption("数据来源：Citi Bike 官方公开数据（Lyft / NYC DOT）")

    try:
        PAGES[choice]()
    except Exception as exc:  # noqa: BLE001 - 页面级兜底，避免白屏
        st.error(f"页面加载失败：{exc}")
        st.exception(exc)


if __name__ == "__main__":
    main()
