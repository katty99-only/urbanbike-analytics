"""总体出行分析：总量、均值、用户结构、车型结构、趋势。

性能约定
--------
`trips` 存储 12 个月共 4600 万行明细。任何一页仪表盘都不应对明细做全表扫描或全表排序，
否则单次查询要几十秒。因此本模块：

* 计数、均值、用户/车型结构 → 读 `monthly_statistics`（装载时按月的精确统计）；
* 日序列、活跃天数 → 读 `daily_demand`（全站点日聚合，81 万行）；
* 站点数 → 读 `stations`；
* 只有在需要“整体中位数”这种无法由月度聚合拼出的统计量时，才访问 `trips`，
  并且依赖 `ix_trips_duration` 索引（`src/database/schema.py` 中声明）。

口径校验见 `scripts/verify_consistency.py`：聚合表合计与明细行数的差异只允许来自
跨月重复 `ride_id`（装载时按主键去重）。
"""
from __future__ import annotations

import pandas as pd

from src.database.query import (
    date_expr,
    month_expr,
    query_df,
    scalar,
    trips_count,
)
from src.common import now_iso
from src.config import project_path


def _agg_available() -> bool:
    """聚合表是否已就绪（未装载时退回明细查询）。"""
    try:
        return int(scalar("SELECT COUNT(*) FROM monthly_statistics") or 0) > 0
    except Exception:  # noqa: BLE001
        return False


SNAPSHOT_PATH = project_path("reports", "aggregate_summary.json")


def _agg_totals() -> tuple[int, int]:
    """(月份数, 聚合表骑行总量)——用极小代价拿到，用于校验 KPI 快照是否过期。"""
    row = query_df(
        "SELECT COUNT(*) AS months, COALESCE(SUM(total_trips),0) AS total FROM monthly_statistics"
    ).iloc[0]
    return int(row["months"] or 0), int(row["total"] or 0)


def compute_live_summary() -> dict:
    """直接算全部 KPI（含整体中位数，需要对 4600 万行做一次排序，耗时数十秒）。

    只在构建 KPI 快照时调用；页面渲染走 `overall_summary()` 的快照路径。
    """
    months, total = _agg_totals()
    if months == 0:
        row = query_df(
            f"""
            SELECT COUNT(*) AS total_trips,
                   AVG(duration_minutes) AS avg_duration,
                   COUNT(DISTINCT {date_expr('started_at')}) AS active_days,
                   COUNT(DISTINCT start_station_id) AS active_stations
            FROM trips
            """
        ).iloc[0]
        total = int(row["total_trips"] or 0)
        days = int(row["active_days"] or 0)
        stations = int(row["active_stations"] or 0)
        avg_duration = float(row["avg_duration"] or 0)
        months = len(monthly_trend())
    else:
        row = query_df(
            """
            SELECT COALESCE(SUM(avg_duration_minutes * total_trips), 0) AS dur_weight,
                   COALESCE(SUM(total_trips), 0) AS dur_base
            FROM monthly_statistics
            """
        ).iloc[0]
        avg_duration = float(row["dur_weight"] or 0) / max(float(row["dur_base"] or 1), 1)
        days = int(scalar("SELECT COUNT(DISTINCT demand_date) FROM daily_demand") or 0)
        stations = int(scalar("SELECT COUNT(*) FROM stations WHERE departures > 0") or 0)

    median = scalar(
        "SELECT AVG(duration_minutes) FROM (SELECT duration_minutes FROM trips "
        "ORDER BY duration_minutes LIMIT 1 OFFSET (SELECT COUNT(*)/2 FROM trips))"
    )
    return {
        "total_trips": total,
        "avg_daily_trips": total / max(days, 1),
        "avg_monthly_trips": total / max(months, 1),
        "avg_duration_minutes": avg_duration,
        "median_duration_minutes": float(median or 0),
        "active_days": days,
        "active_stations": stations,
        "months": months,
    }


def write_snapshot() -> dict:
    """计算并落盘 KPI 快照（reports/aggregate_summary.json）。"""
    import json

    months, total = _agg_totals()
    kpi = compute_live_summary()
    payload = {
        "generated_at": now_iso(),
        "months_count": months,
        "total_trips_agg": total,
        "kpi": kpi,
        "note": "整体中位数需要全表排序，装载后一次性算出并快照；"
                "若月中重跑装载导致合计变化，overall_summary 会自动退回实时计算。",
    }
    SNAPSHOT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def overall_summary() -> dict:
    """核心 KPI。优先读 KPI 快照（校验通过时），否则实时计算。"""
    import json

    if SNAPSHOT_PATH.exists():
        try:
            snap = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
            months, total = _agg_totals()
            if snap.get("months_count") == months and snap.get("total_trips_agg") == total:
                kpi = dict(snap["kpi"])
                kpi["snapshot_at"] = snap.get("generated_at")
                return kpi
        except Exception:  # noqa: BLE001 - 快照损坏时退回实时计算
            pass
    return compute_live_summary()


def user_type_share() -> pd.DataFrame:
    if _agg_available():
        return query_df(
            """
            SELECT 'member' AS user_type, COALESCE(SUM(member_trips), 0) AS trips FROM monthly_statistics
            UNION ALL
            SELECT 'casual' AS user_type, COALESCE(SUM(casual_trips), 0) AS trips FROM monthly_statistics
            ORDER BY trips DESC
            """
        )
    return query_df(
        """
        SELECT COALESCE(member_casual, 'unknown') AS user_type,
               COUNT(*) AS trips
        FROM trips GROUP BY 1 ORDER BY trips DESC
        """
    )


def bike_type_share() -> pd.DataFrame:
    if _agg_available():
        row = query_df(
            """
            SELECT COALESCE(SUM(total_trips), 0) AS total,
                   COALESCE(SUM(electric_trips), 0) AS electric,
                   COALESCE(SUM(classic_trips), 0) AS classic
            FROM monthly_statistics
            """
        ).iloc[0]
        rows = [
            {"bike_type": "electric_bike", "trips": int(row["electric"])},
            {"bike_type": "classic_bike", "trips": int(row["classic"])},
        ]
        other = int(row["total"]) - int(row["electric"]) - int(row["classic"])
        if other > 0:
            rows.append({"bike_type": "unknown", "trips": other})
        return pd.DataFrame(rows).sort_values("trips", ascending=False).reset_index(drop=True)
    return query_df(
        """
        SELECT COALESCE(NULLIF(rideable_type, ''), 'unknown') AS bike_type,
               COUNT(*) AS trips
        FROM trips GROUP BY 1 ORDER BY trips DESC
        """
    )


def monthly_trend() -> pd.DataFrame:
    """按月趋势：骑行量、日均、平均时长。来自 monthly_statistics + daily_demand。"""
    if not _agg_available():
        return query_df(
            f"""
            SELECT {month_expr('started_at')} AS month,
                   COUNT(*) AS trips,
                   COUNT(*) * 1.0 / COUNT(DISTINCT {date_expr('started_at')}) AS avg_daily,
                   AVG(duration_minutes) AS avg_duration
            FROM trips GROUP BY 1 ORDER BY 1
            """
        )
    ms = query_df(
        """
        SELECT month_key AS month, total_trips AS trips, avg_duration_minutes AS avg_duration
        FROM monthly_statistics ORDER BY month_key
        """
    )
    days = query_df(
        f"""
        SELECT {month_expr('demand_date')} AS month, COUNT(DISTINCT demand_date) AS days
        FROM daily_demand GROUP BY 1 ORDER BY 1
        """
    )
    df = ms.merge(days, on="month", how="left")
    df["days"] = df["days"].fillna(1).astype(int)
    df["avg_daily"] = df["trips"] / df["days"]
    return df[["month", "trips", "avg_daily", "avg_duration"]]


def daily_trend(start: str | None = None, end: str | None = None) -> pd.DataFrame:
    """日序列：优先读 daily_demand（日出行为量），避免扫明细。"""
    if not _agg_available():
        where = ""
        params: dict = {}
        if start:
            where += " AND started_at >= :start"
            params["start"] = start
        if end:
            where += " AND started_at <= :end"
            params["end"] = end
        return query_df(
            f"""
            SELECT {date_expr('started_at')} AS d, COUNT(*) AS trips
            FROM trips WHERE 1=1 {where}
            GROUP BY 1 ORDER BY 1
            """,
            params,
        )
    where = ""
    params = {}
    if start:
        where += " AND demand_date >= :start"
        params["start"] = start
    if end:
        where += " AND demand_date <= :end"
        params["end"] = end
    df = query_df(
        f"""
        SELECT demand_date AS d, SUM(departures) AS trips
        FROM daily_demand WHERE 1=1 {where}
        GROUP BY 1 ORDER BY 1
        """,
        params,
    )
    df["trips"] = df["trips"].astype("int64")
    return df


def monthly_statistics_table() -> pd.DataFrame:
    return query_df("SELECT * FROM monthly_statistics ORDER BY month_key")


def kpi_bundle() -> dict:
    """仪表盘数据总览页所需的全部指标。"""
    return {
        "summary": overall_summary(),
        "user_share": user_type_share(),
        "bike_share": bike_type_share(),
        "monthly": monthly_trend(),
        "daily": daily_trend(),
        "monthly_stats": monthly_statistics_table(),
        "trips_in_db": trips_count(),
    }
