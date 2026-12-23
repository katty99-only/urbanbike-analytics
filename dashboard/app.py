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
from dashboard.theme import apply_theme  # noqa: E402
from dashboard.ui import components as ui  # noqa: E402
from dashboard.ui import tokens as T  # noqa: E402
from dashboard.views import behavior, forecast, operations, overview, reports, spatial  # noqa: E402
from src.database.query import backend  # noqa: E402

PAGES = {
    "数据总览": overview.render,
    "出行行为分析": behavior.render,
    "空间分析": spatial.render,
    "需求预测": forecast.render,
    "运营辅助分析": operations.render,
    "报告中心": reports.render,
}


def _sidebar_state() -> dict:
    """侧边栏状态卡需要的最小信息（每项都来自真实连接与快照）。"""
    try:
        ready = data.db_ready()
    except Exception:  # noqa: BLE001
        ready = False
    months = []
    if ready:
        try:
            months = data.months()
        except Exception:  # noqa: BLE001
            months = []
    window = f"{months[0]} ~ {months[-1]}（{len(months)} 个月）" if months else "—"
    snap = data.snapshot_meta() if ready else {}
    return {
        "ready": ready,
        "backend": backend(),
        "window": window,
        "updated": ui.fmt_ts(snap.get("generated_at") or snap.get("snapshot_at")),
    }


def main() -> None:
    st.set_page_config(
        page_title="UrbanBike Analytics · 城市共享单车出行分析与预测",
        page_icon="🚲",
        layout="wide",
        initial_sidebar_state="auto",
    )
    apply_theme()
    state = _sidebar_state()

    with st.sidebar:
        ui.brand()
        choice = ui.nav(list(PAGES.keys()))
        st.markdown("<div class='ub-side-sep'></div>", unsafe_allow_html=True)
        ui.status_panel(
            connected=state["ready"],
            backend=state["backend"],
            window=state["window"],
            version=T.APP_VERSION,
            updated=state["updated"] if state["updated"] != "—" else None,
        )

    try:
        PAGES[choice]()
    except Exception as exc:  # noqa: BLE001 - 页面级兜底，避免白屏
        st.error(f"页面加载失败：{exc}")
        st.exception(exc)


if __name__ == "__main__":
    main()
