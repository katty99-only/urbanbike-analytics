"""模型评价报告：把训练元信息、对比表与分群误差写成 Markdown。"""
from __future__ import annotations

import json

import pandas as pd

from src.common import now_iso
from src.config import project_path


def build_model_report() -> str:
    meta_path = project_path("artifacts", "models", "metadata.json")
    if not meta_path.exists():
        raise RuntimeError("缺少 artifacts/models/metadata.json，请先训练模型")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))

    cmp_path = project_path("reports", "model_comparison.csv")
    cmp_df = pd.read_csv(cmp_path) if cmp_path.exists() else pd.DataFrame()

    seg_path = project_path("reports", "model_error_segments.csv")
    seg_df = pd.read_csv(seg_path) if seg_path.exists() else pd.DataFrame()

    lines = [
        "# 模型评价报告",
        "",
        f"生成时间：{now_iso()}",
        "",
        "## 任务定义",
        "",
        "- 预测目标：某站点在某一小时的**出发骑行次数**（`station_id + hour`）",
        f"- 建模站点数：{meta.get('station_limit')}（按窗口内出发量排序的活跃站点）",
        "- 时间切分：按时间顺序 70% / 15% / 15%，不打乱",
        f"- 训练区间：{meta['time_bounds']['train'][0]} ~ {meta['time_bounds']['train'][1]}",
        f"- 验证区间：{meta['time_bounds']['valid'][0]} ~ {meta['time_bounds']['valid'][1]}",
        f"- 测试区间：{meta['time_bounds']['test'][0]} ~ {meta['time_bounds']['test'][1]}",
        f"- 样本量：训练 {meta['rows']['train']:,} / 验证 {meta['rows']['valid']:,} / 测试 {meta['rows']['test']:,}",
        f"- 最优模型：**{meta.get('best_model')}**",
        "",
        "## 模型对比",
        "",
        "| 模型 | 验证 MAE | 测试 MAE | 测试 RMSE | 测试 R² | 训练耗时(s) |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    if not cmp_df.empty:
        for _, r in cmp_df.iterrows():
            lines.append(
                f"| {r['model']} | {r['valid_mae']:.4f} | {r['test_mae']:.4f} "
                f"| {r['test_rmse']:.4f} | {r['test_r2']:.4f} | {r['train_seconds']:.1f} |"
            )

    lines += [
        "",
        "## 误差拆解",
        "",
        "### 工作日 / 周末",
        "",
        "| 日期类型 | 样本数 | MAE | RMSE | 实际均值 |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    if not seg_df.empty:
        for _, r in seg_df[seg_df["segment_type"] == "day_type"].iterrows():
            lines.append(
                f"| {r['segment']} | {int(r['n']):,} | {r['mae']:.4f} | {r['rmse']:.4f} | {r['actual_mean']:.3f} |"
            )
        lines += ["", "### 时段", "", "| 时段 | 样本数 | MAE | RMSE | 实际均值 |", "| --- | ---: | ---: | ---: | ---: |"]
        for _, r in seg_df[seg_df["segment_type"] == "hour_bucket"].iterrows():
            lines.append(
                f"| {r['segment']} | {int(r['n']):,} | {r['mae']:.4f} | {r['rmse']:.4f} | {r['actual_mean']:.3f} |"
            )
        station_seg = seg_df[seg_df["segment_type"] == "station"].sort_values("n", ascending=False)
        if not station_seg.empty:
            lines += [
                "", "### 站点误差（样本量最大的 10 个站点）", "",
                "| 站点 | 样本数 | MAE | RMSE | 实际均值 |", "| --- | ---: | ---: | ---: | ---: |",
            ]
            for _, r in station_seg.head(10).iterrows():
                lines.append(
                    f"| {r['segment']} | {int(r['n']):,} | {r['mae']:.4f} | {r['rmse']:.4f} | {r['actual_mean']:.3f} |"
                )

    lines += [
        "",
        "## 特征与防泄漏",
        "",
    ]
    lines += [f"- `{f}`" for f in meta.get("features", [])]
    lines += [
        "",
        "防泄漏措施：",
        "",
        "1. 滞后特征（lag_1/2/3/24/48/168）与滚动统计全部 `shift(1)`，只使用目标时刻之前的数据；",
        "2. 滚动统计按站点分组计算，避免相邻站点信息串入；",
        "3. 站点静态特征（均值/标准差/最大值）只用训练期数据计算；",
        "4. 时间顺序切分，测试集完全位于训练与验证之后。",
        "",
        "## 结论与限制",
        "",
        f"- 以测试集 MAE 为准，`{meta.get('best_model')}` 为当前最优；树模型对需求尖峰的拟合明显优于线性模型与历史均值基线。",
        "- 预测在 0 附近会向下截断（负需求无业务含义），因此低需求时段存在轻微低估。",
        "- 天气特征使用目标小时的实况数据作为“已知预报”的近似，上线时需替换为真实预报源。",
        "- 模型未使用车辆库存、桩位容量与调度记录，因此不能直接用于缺车/满桩判定。",
        "",
        f"运行总耗时：{meta.get('runtime_seconds', 0)} 秒；模型版本：`{meta.get('version')}`。",
    ]

    out = project_path("reports", "model_evaluation.md")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(out)


if __name__ == "__main__":
    print(build_model_report())
