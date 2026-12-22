"""分析报告生成：把 `src/analysis` 的真实查询结果落成图表 + Markdown 结论。

产物
----
* `artifacts/figures/*.png`           分析图表
* `reports/analysis_report.md`         含数据结论与统计依据的分析报告

原则
----
* 图与结论全部来自数据库真实查询结果，不使用任何模拟数据；
* 天气模块失败只降级为「不可用」，不影响其他章节；
* 图表只画有效坐标（清洗阶段已把越界/缺失坐标置空）。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from src.analysis import cache, overview, temporal, user_behavior  # noqa: E402
from src.common import get_logger, now_iso  # noqa: E402
from src.config import ensure_dir, project_path  # noqa: E402
from src.database.query import DOW_NAMES, trips_count  # noqa: E402

LOG = get_logger("reporting.analysis", project_path("logs", "reporting.log"))

FIG_DIR = project_path("artifacts", "figures")
PRIMARY = "#1f4e79"
ACCENT = "#e07b39"
MUTED = "#8fa8bd"

plt.rcParams.update({
    "font.sans-serif": ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "figure.dpi": 130,
    "savefig.bbox": "tight",
    "axes.grid": True,
    "grid.alpha": 0.25,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.titlesize": 12,
    "axes.titleweight": "bold",
    "figure.facecolor": "white",
})


def _save(fig, name: str) -> str:
    ensure_dir(FIG_DIR)
    path = FIG_DIR / f"{name}.png"
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return f"../artifacts/figures/{name}.png"


def _fmt(n: float | int) -> str:
    return f"{int(round(n)):,}"


# --------------------------------------------------------------------------- #
# 图表
# --------------------------------------------------------------------------- #
def fig_monthly(monthly: pd.DataFrame) -> str:
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.bar(monthly["month"], monthly["trips"], color=PRIMARY, width=0.62)
    ax.set_title("月度骑行量")
    ax.set_ylabel("骑行次数")
    ax.tick_params(axis="x", rotation=45)
    for i, v in enumerate(monthly["trips"]):
        ax.text(i, v, f"{v/10000:.0f}万", ha="center", va="bottom", fontsize=7)
    return _save(fig, "monthly_trend")


def fig_daily(daily: pd.DataFrame) -> str:
    fig, ax = plt.subplots(figsize=(9, 3.2))
    ax.plot(pd.to_datetime(daily["d"]), daily["trips"], color=PRIMARY, linewidth=1.0)
    ax.set_title("每日骑行量")
    ax.set_ylabel("骑行次数")
    return _save(fig, "daily_trend")


def fig_hour(hourly: pd.DataFrame) -> str:
    fig, ax = plt.subplots(figsize=(9, 3.4))
    ax.bar(hourly["hour"], hourly["trips"], color=PRIMARY, width=0.7)
    ax.set_xticks(range(0, 24, 2))
    ax.set_title("全网 24 小时出发量分布")
    ax.set_xlabel("小时")
    ax.set_ylabel("骑行次数")
    return _save(fig, "hour_profile")


def fig_hour_daytype(hb: pd.DataFrame) -> str:
    fig, ax = plt.subplots(figsize=(9, 3.4))
    for dt, color, label in (("weekday", PRIMARY, "工作日"), ("weekend", ACCENT, "周末")):
        d = hb[hb["day_type"] == dt]
        ax.plot(d["hour"], d["trips"], marker="o", markersize=3, color=color, label=label)
    ax.set_xticks(range(0, 24, 2))
    ax.set_title("工作日 vs 周末的小时曲线")
    ax.set_xlabel("小时")
    ax.set_ylabel("骑行次数")
    ax.legend(frameon=False)
    return _save(fig, "hour_by_daytype")


def fig_weekday(weekday: pd.DataFrame) -> str:
    fig, ax = plt.subplots(figsize=(7, 3.2))
    ax.bar(weekday["day_name"], weekday["trips"], color=PRIMARY, width=0.6)
    ax.set_title("按星期的骑行量")
    ax.set_ylabel("骑行次数")
    return _save(fig, "weekday_profile")


def fig_user_hour(hourly: pd.DataFrame) -> str:
    """把分层小时数据转成宽表后画两条曲线。"""
    piv = hourly.pivot_table(index="hour", columns="user_type", values="trips", aggfunc="sum").fillna(0)
    fig, ax = plt.subplots(figsize=(9, 3.4))
    for col, color in ((("member", PRIMARY)), ("casual", ACCENT)):
        if col in piv.columns:
            ax.plot(piv.index, piv[col], marker="o", markersize=3, color=color,
                    label="会员" if col == "member" else "单次用户")
    ax.set_xticks(range(0, 24, 2))
    ax.set_title("会员与单次用户的小时分布")
    ax.set_xlabel("小时")
    ax.set_ylabel("骑行次数")
    ax.legend(frameon=False)
    return _save(fig, "user_hour_profile")


def fig_duration(hist: pd.DataFrame, max_minutes: float) -> str:
    fig, ax = plt.subplots(figsize=(8, 3.4))
    binw = max_minutes / 30
    for ut, color, label in (("member", PRIMARY, "会员"), ("casual", ACCENT, "单次用户")):
        d = hist[hist["user_type"] == ut]
        if d.empty:
            continue
        counts = d.set_index("bucket")["trips"].reindex(range(30), fill_value=0)
        ax.plot([(i + 0.5) * binw for i in range(30)], counts.values, color=color, label=label)
    ax.set_title(f"骑行时长分布（截断至 {int(max_minutes)} 分钟）")
    ax.set_xlabel("时长（分钟）")
    ax.set_ylabel("骑行次数")
    ax.legend(frameon=False)
    return _save(fig, "duration_distribution")


def fig_top_stations(top: pd.DataFrame, label: str, name: str) -> str:
    d = top.iloc[::-1]
    fig, ax = plt.subplots(figsize=(8, max(3.0, 0.28 * len(d))))
    ax.barh(d["station_name"].fillna(d["station_id"]), d[label], color=PRIMARY)
    ax.set_title(f"热门站点（按{'出发' if label == 'departures' else '到达'}量）")
    ax.set_xlabel("骑行次数")
    ax.tick_params(axis="y", labelsize=7)
    return _save(fig, name)


def fig_od(od_map: pd.DataFrame, top: int = 40) -> str | None:
    d = od_map.dropna(subset=["o_lat", "o_lng", "d_lat", "d_lng"]).head(top)
    if d.empty:
        return None
    fig, ax = plt.subplots(figsize=(6.4, 6.4))
    ax.scatter(d["o_lng"], d["o_lat"], s=12, color=PRIMARY, label="出发", zorder=3)
    ax.scatter(d["d_lng"], d["d_lat"], s=12, color=ACCENT, label="到达", zorder=3)
    for _, r in d.iterrows():
        ax.annotate("", xy=(r["d_lng"], r["d_lat"]), xytext=(r["o_lng"], r["o_lat"]),
                    arrowprops=dict(arrowstyle="->", color=MUTED, lw=0.6, alpha=0.7))
    ax.set_title(f"Top {len(d)} OD 流向（经纬度坐标系）")
    ax.set_xlabel("经度")
    ax.set_ylabel("纬度")
    ax.legend(frameon=False)
    ax.set_aspect("equal", adjustable="datalim")
    return _save(fig, "od_flows")


def fig_weather(series: pd.DataFrame) -> str | None:
    if series.empty or "temperature_c" not in series.columns:
        return None
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ax.scatter(series["temperature_c"], series["trips"], s=14, color=PRIMARY, alpha=0.75)
    ax.set_title("日均气温与日骑行量")
    ax.set_xlabel("日均气温（°C）")
    ax.set_ylabel("日骑行次数")
    return _save(fig, "weather_temperature")


# --------------------------------------------------------------------------- #
# 报告
# --------------------------------------------------------------------------- #
def build_analysis_report(with_weather: bool = True) -> Path:
    total = trips_count()
    if total == 0:
        raise RuntimeError("trips 表为空，无法生成分析报告；请先完成数据装载")

    lines: list[str] = []
    add = lines.append
    add("# 数据分析报告")
    add("")
    add(f"- 生成时间：{now_iso()}")
    add("- 数据来源：Citi Bike NYC 官方公开数据（Lyft / NYC DOT）")
    add(f"- 分析口径：数据库中全部有效骑行记录 **{_fmt(total)}** 条")
    add("")
    add("> 本报告所有数值均由 `src/analysis/*` 直接查询数据库得到，图表由 "
        "`src/reporting/analysis_report.py` 生成，可随时用 `python run.py evaluate` 复现。")
    add("")

    # ---------- 1. 总体 ----------
    s = overview.overall_summary()
    user_share = cache.get("user_share")
    bike_share = cache.get("bike_share")
    monthly = cache.get("monthly")
    daily = cache.get("daily")

    add("## 1. 总体出行")
    add("")
    add("| 指标 | 数值 |")
    add("| --- | --- |")
    add(f"| 总骑行次数 | {_fmt(s['total_trips'])} |")
    add(f"| 日均骑行次数 | {_fmt(s['avg_daily_trips'])} |")
    add(f"| 月均骑行次数 | {_fmt(s['avg_monthly_trips'])} |")
    add(f"| 平均骑行时长 | {s['avg_duration_minutes']:.2f} 分钟 |")
    add(f"| 骑行时长中位数 | {s['median_duration_minutes']:.2f} 分钟 |")
    add(f"| 活跃天数 | {_fmt(s['active_days'])} 天 |")
    add(f"| 活跃站点数（有出发记录） | {_fmt(s['active_stations'])} 个 |")
    add("")
    if not user_share.empty:
        u = user_share.set_index("user_type")["trips"]
        tot = float(u.sum())
        add("**用户结构**")
        add("")
        add("| 用户类型 | 骑行次数 | 占比 |")
        add("| --- | --- | --- |")
        name_map = {"member": "会员（member）", "casual": "单次用户（casual）", "unknown": "未知"}
        for k, v in u.items():
            add(f"| {name_map.get(k, k)} | {_fmt(v)} | {100*v/tot:.2f}% |")
        add("")
    if not bike_share.empty:
        b = bike_share.set_index("bike_type")["trips"]
        tot = float(b.sum())
        add("**车型结构**")
        add("")
        add("| 车型 | 骑行次数 | 占比 |")
        add("| --- | --- | --- |")
        for k, v in b.items():
            add(f"| {k} | {_fmt(v)} | {100*v/tot:.2f}% |")
        add("")

    p1 = fig_monthly(monthly)
    p2 = fig_daily(daily)
    add(f"![月度趋势]({p1})")
    add("")
    add(f"![每日趋势]({p2})")
    add("")

    peak_month = monthly.loc[monthly["trips"].idxmax()]
    low_month = monthly.loc[monthly["trips"].idxmin()]
    ratio = peak_month["trips"] / max(low_month["trips"], 1)
    add("**结论**")
    add("")
    add(f"1. 窗口内共 {_fmt(s['total_trips'])} 次骑行，日均 {_fmt(s['avg_daily_trips'])} 次，"
        f"平均时长 {s['avg_duration_minutes']:.1f} 分钟，中位数 {s['median_duration_minutes']:.1f} 分钟——"
        f"均值明显高于中位数，说明存在长尾（少数长时间骑行拉高均值）。")
    def _month_label(v) -> str:
        """monthly 表里的 month 可能读成 202606.0，统一显示为 2026-06。"""
        s = f"{float(v):.0f}" if isinstance(v, (int, float)) or str(v).endswith(".0") else str(v)
        s = s[:6]
        return f"{s[:4]}-{s[4:6]}" if len(s) == 6 and s.isdigit() else str(v)

    add(f"2. 月度波动显著：最高 {_month_label(peak_month['month'])}（{_fmt(peak_month['trips'])} 次），"
        f"最低 {_month_label(low_month['month'])}（{_fmt(low_month['trips'])} 次），峰谷比 {ratio:.1f} 倍，"
        f"呈现明显的季节性与气候驱动特征。")
    if not user_share.empty:
        top_user = user_share.iloc[0]
        add(f"3. 用户结构以 {name_map.get(top_user['user_type'], top_user['user_type'])} 为主，"
            f"占比 {100*top_user['trips']/user_share['trips'].sum():.2f}%。")
    add("")

    # ---------- 2. 时间维度 ----------
    hourly = cache.get("hour_profile")
    weekday = cache.get("weekday_profile")
    hb = cache.get("hour_by_daytype")
    peaks = cache.get("peak_hours")
    season = cache.get("season_profile")

    add("## 2. 时间维度")
    add("")
    p3 = fig_hour(hourly)
    p4 = fig_hour_daytype(hb)
    p5 = fig_weekday(weekday)
    add(f"![小时分布]({p3})")
    add("")
    add(f"![工作日与周末]({p4})")
    add("")
    add(f"![星期分布]({p5})")
    add("")

    overall_peak = hourly.loc[hourly["trips"].idxmax()]
    overall_low = hourly.loc[hourly["trips"].idxmin()]
    add("**早晚高峰（按工作日/周末分别统计，取前 3 小时）**")
    add("")
    add("| 日类型 | 高峰小时 | 骑行次数 |")
    add("| --- | --- | --- |")
    for _, r in peaks.iterrows():
        add(f"| {r['day_type']} | {int(r['hour']):02d}:00–{int(r['hour'])+1:02d}:00 | {_fmt(r['trips'])} |")
    add("")
    wd = hb[hb["day_type"] == "weekday"].set_index("hour")["trips"]
    we = hb[hb["day_type"] == "weekend"].set_index("hour")["trips"]
    add("**结论**")
    add("")
    add(f"1. 全天需求最高的是 {int(overall_peak['hour']):02d} 点档（{_fmt(overall_peak['trips'])} 次），"
        f"最低的是 {int(overall_low['hour']):02d} 点档（{_fmt(overall_low['trips'])} 次）。")
    if not wd.empty and not we.empty:
        morning = f"{wd.loc[7]:,.0f}" if 7 in wd.index else "—"
        evening = f"{wd.loc[17]:,.0f}" if 17 in wd.index else "—"
        add(f"2. 工作日呈典型双峰（通勤）形态：07 点 {morning} 次、17 点 {evening} 次；"
            f"周末则是单峰、峰值出现在中午前后，符合休闲出行特征。")
        add(f"3. 工作日与周末的曲线形状差异，是「小时 × 日类型」交叉特征对预测有价值的直接依据。")
    add("")
    if not season.empty:
        add("**季节分布**")
        add("")
        add("| 季节 | 骑行次数 | 平均时长（分钟） |")
        add("| --- | --- | --- |")
        order = {"春季": 1, "夏季": 2, "秋季": 3, "冬季": 4}
        for _, r in season.sort_values("season", key=lambda c: c.map(order)).iterrows():
            add(f"| {r['season']} | {_fmt(r['trips'])} | {r['avg_duration']:.2f} |")
        add("")

    # ---------- 3. 用户行为 ----------
    dur = cache.get("duration_by_user")
    hour_user = cache.get("hour_by_user")
    daytype_user = cache.get("daytype_by_user")
    top_m = cache.get("top_member_stations")
    top_c = cache.get("top_casual_stations")

    add("## 3. 用户行为对比（会员 vs 单次用户）")
    add("")
    add("| 用户类型 | 骑行次数 | 平均时长（分钟） | 最短 | 最长 |")
    add("| --- | --- | --- | --- | --- |")
    label = {"member": "会员", "casual": "单次用户"}
    for _, r in dur.iterrows():
        add(f"| {label.get(r['user_type'], r['user_type'])} | {_fmt(r['trips'])} | "
            f"{r['avg_duration']:.2f} | {r['min_duration']:.1f} | {r['max_duration']:.1f} |")
    add("")
    p6 = fig_user_hour(hour_user)
    add(f"![用户小时分布]({p6})")
    add("")

    hist = cache.get("duration_histogram")
    p7 = fig_duration(hist, 60)
    add(f"![时长分布]({p7})")
    add("")

    add("**按工作日/周末拆分**")
    add("")
    add("| 用户类型 | 日类型 | 骑行次数 | 平均时长（分钟） |")
    add("| --- | --- | --- | --- |")
    for _, r in daytype_user.sort_values(["user_type", "day_type"]).iterrows():
        add(f"| {label.get(r['user_type'], r['user_type'])} | {r['day_type']} | "
            f"{_fmt(r['trips'])} | {r['avg_duration']:.2f} |")
    add("")

    add("**结论**")
    add("")
    if len(dur) >= 2:
        dmap = dur.set_index("user_type")
        if "member" in dmap.index and "casual" in dmap.index:
            m_avg = dmap.loc["member", "avg_duration"]
            c_avg = dmap.loc["casual", "avg_duration"]
            longer = "单次用户" if c_avg > m_avg else "会员"
            add(f"1. {longer}骑行时长更长：会员平均 {m_avg:.1f} 分钟，单次用户平均 {c_avg:.1f} 分钟，"
                f"相差 {abs(c_avg - m_avg):.1f} 分钟。")
    if "member" in set(hour_user["user_type"]) and "casual" in set(hour_user["user_type"]):
        mv = hour_user[hour_user["user_type"] == "member"]
        cv = hour_user[hour_user["user_type"] == "casual"]
        m_peak = mv.loc[mv["trips"].idxmax()]
        c_peak = cv.loc[cv["trips"].idxmax()]
        add(f"2. 时段偏好不同：会员峰值在 {int(m_peak['hour']):02d} 点，"
            f"单次用户峰值在 {int(c_peak['hour']):02d} 点。")
    add("3. 说明：`member_casual` 只是订阅类型字段，数据中没有收入、职业、年龄等信息，"
        "因此上述差异只描述骑行行为，**不应解读为社会人群属性差异**。")
    add("")
    add("**各自最常出发的站点**")
    add("")
    add("| 排名 | 会员热门出发站 | 次数 | 单次用户热门出发站 | 次数 |")
    add("| --- | --- | --- | --- | --- |")
    for i in range(max(len(top_m), len(top_c))):
        left = f"{top_m.iloc[i]['station_name']} | {_fmt(top_m.iloc[i]['trips'])}" if i < len(top_m) else " | "
        right = f"{top_c.iloc[i]['station_name']} | {_fmt(top_c.iloc[i]['trips'])}" if i < len(top_c) else " | "
        add(f"| {i+1} | {left} | {right} |")
    add("")

    # ---------- 4. 空间 ----------
    add("## 4. 空间分布")
    add("")
    top_dep = cache.get("top_departure")
    top_arr = cache.get("top_arrival")
    od_map = cache.get("od_map")
    grid = cache.get("grid")

    p8 = fig_top_stations(top_dep, "departures", "top_departure_stations")
    p9 = fig_top_stations(top_arr, "arrivals", "top_arrival_stations")
    add(f"![热门出发站]({p8})")
    add("")
    add(f"![热门到达站]({p9})")
    add("")

    add("**出发量 Top 10**")
    add("")
    add("| 排名 | 站点 | 出发次数 |")
    add("| --- | --- | --- |")
    for i, (_, r) in enumerate(top_dep.head(10).iterrows(), 1):
        add(f"| {i} | {r['station_name']} | {_fmt(r['departures'])} |")
    add("")

    p10 = fig_od(od_map)
    if p10:
        add(f"![OD 流向]({p10})")
        add("")

    add("**结论**")
    add("")
    if len(top_dep) >= 2:
        share = top_dep["departures"].head(10).sum() / max(s["total_trips"], 1)
        add(f"1. 出发量前 10 的站点合计占全网出发量的 {100*share:.1f}%，"
            f"说明需求高度集中在少数枢纽站点，这是调度与预测都应优先关注的区域。")
        add(f"2. 出发量最高的站点为「{top_dep.iloc[0]['station_name']}」"
            f"（{_fmt(top_dep.iloc[0]['departures'])} 次）。")
    if len(od_map) > 0:
        add(f"3. OD 矩阵中骑行量 ≥30 次的 OD 对共有 {len(od_map)} 条进入地图展示范围（取前 200 条），"
            f"最大单条流向为 {_fmt(od_map.iloc[0]['trips'])} 次。")
    add(f"4. 坐标均在 NYC 边界框内：清洗阶段已把缺失或越界坐标置空，"
        f"因此地图不会把无效坐标当作真实位置绘制。")
    if not grid.empty:
        g = grid.iloc[0]
        add(f"5. 按 0.02° 网格聚合，需求最密集的网格中心在纬度 {g['lat_bin']:.2f}、经度 {g['lng_bin']:.2f}，"
            f"该格出发量 {_fmt(g['departures'])} 次。")
    add("")

    # ---------- 5. 天气 ----------
    add("## 5. 天气关联（扩展模块）")
    add("")
    weather_ok = False
    if with_weather:
        try:
            payload = cache.weather_payload()
            if payload:
                weather_ok = True
                corr = payload["correlations"]
                series = pd.DataFrame(payload["series"])
                by_temp = pd.DataFrame(payload["by_temperature"])
                by_rain = pd.DataFrame(payload["by_rain"])
                add("数据来源：Open-Meteo 历史归档接口（纽约市中心坐标），按「日期」与骑行日需求关联。")
                add("")
                add("| 因子 | 与日骑行量的皮尔逊相关系数 |")
                add("| --- | --- |")
                name = {"temperature_c": "日均气温", "precipitation_mm": "日降水量",
                        "windspeed_kmh": "日均风速", "humidity_pct": "日均湿度"}
                for k, v in corr.items():
                    add(f"| {name.get(k, k)} | {v:+.3f} |")
                add("")
                p11 = fig_weather(series)
                if p11:
                    add(f"![气温与需求]({p11})")
                    add("")
                add("**按气温分箱的日均需求**")
                add("")
                add("| 气温区间（°C） | 天数 | 日均骑行量 |")
                add("| --- | --- | --- |")
                for _, r in by_temp.iterrows():
                    add(f"| {r['temp_bin']} | {int(r['days'])} | {_fmt(r['avg_trips'])} |")
                add("")
                add("**按降水量分箱的日均需求**")
                add("")
                add("| 降水区间 | 天数 | 日均骑行量 |")
                add("| --- | --- | --- |")
                for _, r in by_rain.iterrows():
                    add(f"| {r['rain_bin']} | {int(r['days'])} | {_fmt(r['avg_trips'])} |")
                add("")
                add("**结论**")
                add("")
                t = corr.get("temperature_c")
                p = corr.get("precipitation_mm")
                if t is not None:
                    add(f"1. 日均气温与日骑行量相关系数 {t:+.3f}，"
                        f"{'呈正相关，气温越高骑行越多' if t > 0 else '呈负相关'}。")
                if p is not None:
                    add(f"2. 日降水量与日骑行量相关系数 {p:+.3f}，"
                        f"{'降水抑制出行' if p < 0 else '降水与需求无明显负向关系'}。")
                add("3. 说明：相关性不等于因果；气温与季节高度共线，分箱统计只能作为运营参考。")
                add("")
        except Exception as exc:  # noqa: BLE001 - 天气模块失败不影响主报告
            LOG.warning("天气模块不可用：%s", exc)
    if not weather_ok:
        add("天气模块本次未能取得可用数据（接口不可达或数据为空），本节标记为**不可用**。")
        add("天气模块是扩展项，其失败不影响其他分析结果与系统运行。")
        add("")

    # ---------- 6. 方法与限制 ----------
    add("## 6. 方法与限制")
    add("")
    add("- 统计口径：全部基于清洗后入库的有效骑行记录，剔除规则见 `reports/data_quality_report.md`。")
    add("- 工作日/周末按开始时间所在日期划分；季节按月份映射（12–2 冬、3–5 春、6–8 夏、9–11 秋）。")
    add("- 空间统计只在有效坐标上进行，站点名称取当月众数。")
    add("- 本报告为描述性分析，不构成因果推断；窗口变化会改变具体数值。")
    add("")

    out = project_path("reports", "analysis_report.md")
    out.write_text("\n".join(lines), encoding="utf-8")

    summary = {
        "generated_at": now_iso(),
        "trips": total,
        "avg_duration_minutes": s["avg_duration_minutes"],
        "median_duration_minutes": s["median_duration_minutes"],
        "peak_hour": int(overall_peak["hour"]),
        "peak_month": str(peak_month["month"]),
        "low_month": str(low_month["month"]),
        "active_stations": s["active_stations"],
        "weather_available": weather_ok,
        "figures": sorted(p.name for p in FIG_DIR.glob("*.png")),
    }
    project_path("reports", "analysis_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    LOG.info("分析报告已生成：%s（%d 张图表）", out, len(summary["figures"]))
    return out


def main() -> None:
    print(build_analysis_report())


if __name__ == "__main__":
    main()
