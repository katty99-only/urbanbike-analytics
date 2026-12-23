"""页面四：需求预测（真实模型预测结果，非随机生成）。"""
from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from dashboard import data
from dashboard.components import charts
from dashboard.theme import fmt_float, fmt_int
from dashboard.ui import components as ui


def render() -> None:
    idx = data.prediction_index()
    if idx.empty:
        ui.page_head("需求预测", "尚未生成预测结果")
        ui.warn("尚未生成预测结果。请先运行 <code>python run.py train</code> 训练模型并写入测试集预测。")
        return

    meta = data.model_metadata()
    cmp_df = data.model_comparison()
    version = idx.iloc[0]["model_version"]
    best = meta.get("best_model", "—")
    rows = meta.get("rows", {})

    ui.page_head(
        "需求预测",
        "站点 × 小时的出发需求预测：模型对比、逐时曲线与误差拆解",
        crumb="UrbanBike Analytics · 机器学习",
        chips=[
            ("模型版本", str(version)),
            ("最优模型", str(best)),
            ("样本量", f"训练 {fmt_int(rows.get('train'))} / 测试 {fmt_int(rows.get('test'))}"),
        ],
    )

    # ---------------------------------------------------------------- 模型对比
    if not cmp_df.empty and "test_mae" in cmp_df.columns:
        ui.section("模型对比", "同一时间切分、同一测试集，MAE 越低越好")
        c4, c5 = st.columns([1.05, 1], gap="medium")
        with c4:
            st.plotly_chart(charts.model_compare(cmp_df), use_container_width=True)
        with c5:
            show = cmp_df[["model", "valid_mae", "test_mae", "test_rmse", "test_r2", "train_seconds"]].copy()
            show.columns = ["模型", "验证 MAE", "测试 MAE", "测试 RMSE", "测试 R²", "训练耗时(s)"]
            st.dataframe(
                show.style.format({
                    "验证 MAE": "{:.3f}", "测试 MAE": "{:.3f}", "测试 RMSE": "{:.3f}",
                    "测试 R²": "{:.3f}", "训练耗时(s)": "{:.0f}",
                }),
                use_container_width=True, hide_index=True, height=320,
            )
        best_row = cmp_df.sort_values("test_mae").iloc[0]
        ui.note(
            f"以测试集 MAE 为准，<b>{best_row['model']}</b> 表现最好"
            f"（MAE={best_row['test_mae']:.3f}，RMSE={best_row['test_rmse']:.3f}，"
            f"R²={best_row['test_r2']:.3f}）。基线为“站点 × 星期 × 小时历史均值”，"
            "全部模型使用同一时间切分，未随机打乱。"
        )

    # ---------------------------------------------------------------- 站点明细
    stations = data.prediction_stations()
    if stations.empty:
        ui.empty_state("暂无预测明细")
        return

    ui.section("站点级预测明细", "选择站点与模型版本，查看逐小时预测与实际对比")
    c6, c7, c8 = st.columns([1.4, 1, 1], gap="medium")
    with c6:
        options = stations["station_id"].tolist()
        labels = {r["station_id"]: f"{r['station_name'] or r['station_id']}（{r['station_id']}）"
                  for _, r in stations.iterrows()}
        sid = st.selectbox("选择站点", options, format_func=lambda s: labels.get(s, s))
    models = idx["model_version"].tolist()
    with c7:
        mv = st.selectbox("选择模型版本", models)
    with c8:
        model_names = cmp_df["model"].tolist() if not cmp_df.empty else []
        chosen_model = st.selectbox("对比模型", model_names) if model_names else None

    row = idx[idx["model_version"] == mv].iloc[0]
    start, end = str(row["start"])[:10], str(row["end"])[:10]
    pred = data.predictions(sid, mv, start, end)
    if pred.empty:
        ui.empty_state("该站点在该时间范围内没有预测记录")
        return

    pred["target_hour"] = pd.to_datetime(pred["target_hour"])
    cwin, _ = st.columns([1, 1.75], gap="medium")
    with cwin:
        n_days = st.slider("显示最近 N 天", 3, 30, 7)
    cutoff = pred["target_hour"].max() - pd.Timedelta(days=n_days)
    view = pred[pred["target_hour"] >= cutoff]

    mae = float(np.mean(np.abs(view["predicted"] - view["actual"])))
    rmse = float(np.sqrt(np.mean((view["predicted"] - view["actual"]) ** 2)))
    bias = float(np.mean(view["predicted"] - view["actual"]))
    ui.kpi_grid([
        ui.kpi_card("窗口内 MAE", f"{mae:.3f}", f"{labels.get(sid, sid)}", tone="navy", ico="chart",
                    unit="次"),
        ui.kpi_card("窗口内 RMSE", f"{rmse:.3f}", f"样本 {fmt_int(len(view))} 条", ico="chart", unit="次"),
        ui.kpi_card("平均偏差（预测-实际）", f"{bias:+.3f}", "接近 0 表示无系统性高估/低估",
                    tone="teal", ico="spark", unit="次"),
    ])

    st.plotly_chart(charts.actual_vs_pred(view), use_container_width=True)

    imp = data.feature_importance()
    if not imp.empty:
        ui.section("特征重要性", "滞后与滚动特征占主导，天气为辅助信号")
        c9, c10 = st.columns([1.15, 1], gap="medium")
        with c9:
            st.plotly_chart(charts.feature_importance(imp, height=420), use_container_width=True)
        with c10:
            top = imp.head(8).copy()
            top["占比"] = (top["importance"] / imp["importance"].sum() * 100).round(1)
            top = top.rename(columns={"feature": "特征", "importance": "重要性"})
            st.dataframe(
                top[["特征", "重要性", "占比"]].style.format({"重要性": "{:.4f}", "占比": "{:.1f}%"}),
                use_container_width=True, hide_index=True, height=420,
            )

    with st.expander("查看预测明细数据"):
        st.dataframe(
            view.rename(columns={"target_hour": "目标小时", "actual": "实际", "predicted": "预测"})
            .style.format({"实际": "{:.0f}", "预测": "{:.2f}"}),
            use_container_width=True, hide_index=True, height=320,
        )

    ui.note(
        "预测目标为“某站点某小时的出发骑行次数”。特征仅使用目标时刻之前可观测的历史需求、"
        "日历特征与目标小时天气（视为已知预报），所有滞后与滚动特征均 shift(1) 以避免数据泄漏。"
        "本页展示的是已训练模型的真实测试集预测值，没有任何随机或占位数据。"
    )
