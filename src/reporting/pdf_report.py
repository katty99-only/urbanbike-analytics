"""PDF 报告生成：基于真实数据库与模型指标，使用 ReportLab 排版。

中文字体使用 ReportLab 内置 CID 字体 STSong-Light，无需额外字体文件。
"""
from __future__ import annotations

import json
from datetime import datetime

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from src.config import ensure_dir, project_path

FONT = "STSong-Light"
pdfmetrics.registerFont(UnicodeCIDFont(FONT))

PRIMARY = colors.HexColor("#1F6FEB")
LIGHT = colors.HexColor("#F5F8FD")
GRID = colors.HexColor("#DFE5EE")


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=base["Title"], fontName=FONT, fontSize=20,
                                leading=28, textColor=colors.HexColor("#0F172A")),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], fontName=FONT, fontSize=13,
                             leading=20, spaceBefore=10, spaceAfter=6, textColor=PRIMARY),
        "body": ParagraphStyle("b", parent=base["BodyText"], fontName=FONT, fontSize=9.5,
                               leading=15, textColor=colors.HexColor("#334155")),
        "small": ParagraphStyle("s", parent=base["BodyText"], fontName=FONT, fontSize=8,
                                leading=12, textColor=colors.HexColor("#6B7280")),
        "center": ParagraphStyle("c", parent=base["BodyText"], fontName=FONT, fontSize=9,
                                 leading=13, alignment=TA_CENTER),
    }


def _table(data: list[list[str]], widths: list[float], header: bool = True) -> Table:
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [
        ("FONTNAME", (0, 0), (-1, -1), FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 8.2),
        ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#334155")),
        ("GRID", (0, 0), (-1, -1), 0.4, GRID),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    if header:
        style += [
            ("BACKGROUND", (0, 0), (-1, 0), PRIMARY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ]
    t.setStyle(TableStyle(style))
    return t


def build_pdf_report(out_name: str | None = None) -> str:
    from src.analysis import overview as ov
    from src.analysis import spatial as sp
    from src.database.query import backend

    st = _styles()
    out = project_path("reports", out_name or "urbanbike_report.pdf")
    ensure_dir(out.parent)

    doc = SimpleDocTemplate(
        str(out), pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
        title="UrbanBike Analytics 分析报告", author="UrbanBike Analytics",
    )

    summary = ov.overall_summary()
    monthly = ov.monthly_trend()
    users = ov.user_type_share()
    stations = sp.top_departure_stations(10)
    od = sp.od_matrix(10)

    meta = {}
    meta_path = project_path("artifacts", "models", "metadata.json")
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    cmp_path = project_path("reports", "model_comparison.csv")
    cmp_df = pd.read_csv(cmp_path) if cmp_path.exists() else pd.DataFrame()

    story: list = [
        Paragraph("UrbanBike Analytics", st["title"]),
        Paragraph("城市共享单车出行需求分析与预测系统 · 分析报告", st["center"]),
        Spacer(1, 6),
        Paragraph(f"生成时间：{datetime.now():%Y-%m-%d %H:%M}　|　数据库后端：{backend()}", st["small"]),
        Spacer(1, 10),
        Paragraph("一、总体概况", st["h2"]),
    ]

    kpi_rows = [
        ["指标", "数值"],
        ["总骑行量", f"{summary['total_trips']:,}"],
        ["日均骑行量", f"{summary['avg_daily_trips']:,.0f}"],
        ["平均骑行时长", f"{summary['avg_duration_minutes']:.2f} 分钟"],
        ["骑行时长中位数", f"{summary['median_duration_minutes']:.2f} 分钟"],
        ["活跃站点数", f"{summary['active_stations']:,}"],
        ["有效天数", f"{summary['active_days']:,}"],
    ]
    story.append(_table(kpi_rows, [60 * mm, 100 * mm]))
    story.append(Spacer(1, 6))
    if not users.empty and users["trips"].sum():
        share = users.copy()
        share["占比"] = (share["trips"] / share["trips"].sum() * 100).round(1)
        story.append(Paragraph(
            "用户结构：" + "；".join(
                f"{r['user_type']} {r['占比']}%" for _, r in share.iterrows()
            ), st["body"]
        ))

    story += [Spacer(1, 4), Paragraph("二、月度趋势", st["h2"])]
    if not monthly.empty:
        rows = [["月份", "骑行量", "日均", "平均时长(分)"]]
        for _, r in monthly.iterrows():
            rows.append([r["month"], f"{int(r['trips']):,}", f"{r['avg_daily']:,.0f}",
                         f"{r['avg_duration']:.1f}"])
        story.append(_table(rows, [40 * mm, 50 * mm, 40 * mm, 40 * mm]))

    story += [Spacer(1, 8), Paragraph("三、热门出发站点 Top 10", st["h2"])]
    if not stations.empty:
        rows = [["排名", "站点", "出发量"]]
        for i, (_, r) in enumerate(stations.iterrows(), 1):
            rows.append([str(i), str(r["station_name"])[:26], f"{int(r['departures']):,}"])
        story.append(_table(rows, [16 * mm, 110 * mm, 40 * mm]))

    story.append(PageBreak())
    story += [Paragraph("四、主要 OD 流向 Top 10", st["h2"])]
    if not od.empty:
        rows = [["出发站", "到达站", "骑行次数"]]
        for _, r in od.iterrows():
            rows.append([str(r["origin_id"]), str(r["dest_id"]), f"{int(r['trips']):,}"])
        story.append(_table(rows, [55 * mm, 55 * mm, 45 * mm]))
    else:
        story.append(Paragraph("暂无满足阈值的 OD 流向。", st["body"]))

    story += [Spacer(1, 8), Paragraph("五、需求预测模型", st["h2"])]
    if meta:
        story.append(Paragraph(
            f"最优模型：{meta.get('best_model', '—')}　|　版本：{meta.get('version', '—')}　|　"
            f"建模站点数：{meta.get('station_limit', '—')}", st["body"]))
        story.append(Paragraph(
            f"训练区间 {meta['time_bounds']['train'][0]} ~ {meta['time_bounds']['train'][1]}；"
            f"测试区间 {meta['time_bounds']['test'][0]} ~ {meta['time_bounds']['test'][1]}", st["small"]))
        if not cmp_df.empty:
            rows = [["模型", "测试 MAE", "测试 RMSE", "测试 R²"]]
            for _, r in cmp_df.iterrows():
                rows.append([r["model"], f"{r['test_mae']:.4f}", f"{r['test_rmse']:.4f}",
                             f"{r['test_r2']:.4f}"])
            story.append(Spacer(1, 4))
            story.append(_table(rows, [60 * mm, 40 * mm, 40 * mm, 40 * mm]))
    else:
        story.append(Paragraph("尚未训练模型，缺少模型指标。", st["body"]))

    story += [
        Spacer(1, 10),
        Paragraph("六、数据与使用说明", st["h2"]),
        Paragraph(
            "数据来源：Citi Bike 官方公开骑行数据（Lyft / NYC DOT），仅使用纽约市（NYC）数据，"
            "不含 Jersey City（JC-）文件。字段按官方实际文件解析，时间统一为本地时间。", st["body"]),
        Spacer(1, 4),
        Paragraph(
            "使用边界：本项目不含车辆库存与桩位占用数据，报告中所有“优先级”仅为需求侧参考，"
            "不代表实际缺车、满桩或调度需求。预测结果为模型输出，存在误差，应以测试集指标为准。", st["body"]),
        Spacer(1, 10),
        Paragraph("本报告由系统根据当前数据库实时生成，未手工修饰任何统计数值。", st["small"]),
    ]

    doc.build(story)
    return str(out)


if __name__ == "__main__":
    print(build_pdf_report())
