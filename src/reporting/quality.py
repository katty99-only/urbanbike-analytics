"""数据质量报告：把分月清洗统计汇总为 JSON + Markdown。"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from src.common import now_iso
from src.config import project_path

DROP_REASONS = {
    "invalid_or_missing_time": "开始/结束时间缺失或无法解析",
    "negative_duration_rows": "结束时间早于开始时间（负时长）",
    "over_max_duration_rows": "骑行时长超过 24 小时（疑似未归还）",
    "missing_ride_id_rows": "ride_id 缺失",
    "duplicate_within_month_rows": "月内 ride_id 重复",
}

FLAG_FIELDS = {
    "under_min_duration_rows": "骑行时长不足 1 分钟（保留但标记）",
    "start_missing_coord_rows": "出发站坐标缺失（保留，坐标置空）",
    "end_missing_coord_rows": "到达站坐标缺失（保留，坐标置空）",
    "start_out_of_bbox_rows": "出发站坐标越界（保留，坐标置空）",
    "end_out_of_bbox_rows": "到达站坐标越界（保留，坐标置空）",
    "missing_start_station_rows": "出发站 ID 缺失（保留）",
    "unknown_user_type_rows": "用户类型无法识别（保留为 unknown）",
    "missing_column_rows": "关键时间列缺失（字段结构异常）",
}


def load_month_stats() -> list[dict[str, Any]]:
    qdir = project_path("reports", "quality")
    if not qdir.exists():
        return []
    rows = []
    for p in sorted(qdir.glob("*.json")):
        rows.append(json.loads(p.read_text(encoding="utf-8")))
    return rows


def build_quality_reports() -> dict[str, Any]:
    stats = load_month_stats()
    if not stats:
        raise RuntimeError("没有找到清洗统计（reports/quality/*.json），请先运行清洗")

    df = pd.DataFrame(stats).sort_values("month")
    total_read = int(df["rows_read"].sum())
    total_kept = int(df["rows_kept"].sum())
    total_dropped = int(df.get("rows_dropped", pd.Series([0] * len(df))).sum())

    summary = {
        "generated_at": now_iso(),
        "months": df["month"].tolist(),
        "month_count": int(len(df)),
        "total_rows_read": total_read,
        "total_rows_kept": total_kept,
        "total_rows_dropped": total_dropped,
        "retention_rate": round(total_kept / max(total_read, 1), 6),
        "per_month": df.to_dict("records"),
        "drop_reason_totals": {
            k: int(df[k].sum()) for k in DROP_REASONS if k in df.columns
        },
        "flag_totals": {k: int(df[k].sum()) for k in FLAG_FIELDS if k in df.columns},
        "rules": {
            "time": "started_at / ended_at 必须可解析；ended_at >= started_at",
            "duration": "1 分钟 <= 时长 <= 1440 分钟（超 24 小时视为未归还异常，删除）",
            "coordinates": "纽约市 bbox 之外或缺失的坐标置空保留，不参与地图与网格统计",
            "duplicates": "月内按 ride_id 去重；跨月重复由数据库唯一主键再次拦截",
            "missing_fields": "历史文件字段不一致时按别名映射，缺失列补 NA 并计数",
        },
    }

    out_json = project_path("reports", "data_quality_summary.json")
    out_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# 数据质量报告",
        "",
        f"生成时间：{summary['generated_at']}",
        "",
        "## 总览",
        "",
        f"- 覆盖月份：{summary['months'][0]} ~ {summary['months'][-1]}（{summary['month_count']} 个月）",
        f"- 原始记录：{total_read:,} 行",
        f"- 清洗后记录：{total_kept:,} 行",
        f"- 删除记录：{total_dropped:,} 行",
        f"- 保留率：{summary['retention_rate'] * 100:.3f}%",
        "",
        "## 分月统计",
        "",
        "| 月份 | 原始行数 | 保留行数 | 删除行数 | 保留率 | CSV 数 |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for _, r in df.iterrows():
        lines.append(
            f"| {r['month']} | {int(r['rows_read']):,} | {int(r['rows_kept']):,} "
            f"| {int(r.get('rows_dropped', 0)):,} | {r['retention_rate'] * 100:.3f}% "
            f"| {int(r.get('csv_members', 0))} |"
        )

    lines += ["", "## 删除原因明细", "", "| 原因 | 规则说明 | 记录数 |", "| --- | --- | ---: |"]
    for key, label in DROP_REASONS.items():
        lines.append(f"| `{key}` | {label} | {summary['drop_reason_totals'].get(key, 0):,} |")

    lines += ["", "## 保留但标记的异常", "", "| 标记 | 说明 | 记录数 |", "| --- | --- | ---: |"]
    for key, label in FLAG_FIELDS.items():
        lines.append(f"| `{key}` | {label} | {summary['flag_totals'].get(key, 0):,} |")

    lines += [
        "",
        "## 处理规则",
        "",
        *[f"- **{k}**：{v}" for k, v in summary["rules"].items()],
        "",
        "## 说明",
        "",
        "- 所有删除均为规则驱动，逐条计数，未做静默丢弃；",
        "- 无效坐标只置空、不删除记录，避免低估需求总量；",
        "- 字段结构按实际文件自适应（legacy / current 两套命名），缺失列计数而非中断。",
    ]
    project_path("reports", "data_quality_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    s = build_quality_reports()
    print(f"质量报告完成：{s['month_count']} 个月，保留率 {s['retention_rate'] * 100:.3f}%")
