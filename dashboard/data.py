"""页面的数据访问层：集中缓存，避免重复查询数据库。"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from src.config import project_path
from src.database.db import table_names
from src.database.query import backend, query_df


def db_ready() -> bool:
    """库是否可用且有数据。

    不能用 `SELECT COUNT(*) FROM trips`（4600 万行，冷缓存下要 2–3 分钟），
    这里只取 `monthly_statistics` 的合计（12 行）+ 明细表是否可读，毫秒级。
    """
    try:
        if "trips" not in table_names():
            return False
        if "monthly_statistics" in table_names():
            total = query_df("SELECT COALESCE(SUM(total_trips),0) AS n FROM monthly_statistics")
            if int(total["n"].iloc[0]) > 0:
                return True
        # 没有聚合表时退化为“能否取到一行明细”
        probe = query_df("SELECT 1 AS ok FROM trips LIMIT 1")
        return not probe.empty
    except Exception:  # noqa: BLE001
        return False


@st.cache_data(show_spinner=False, ttl=1800)
def months() -> list[str]:
    """数据窗口月份。

    读 `monthly_statistics`（12 行，毫秒级），而不是 `SELECT DISTINCT month_key FROM trips`
    （4600 万行扫表）；也避免把月初文件里上月末的零星骑行算成“多出来的一个月”。
    """
    if "monthly_statistics" in table_names():
        df = query_df("SELECT month_key FROM monthly_statistics ORDER BY month_key")
        if not df.empty:
            return df["month_key"].astype(str).tolist()
    df = query_df("SELECT DISTINCT month_key FROM trips ORDER BY month_key")
    return df["month_key"].tolist() if not df.empty else []


@st.cache_data(show_spinner=False, ttl=1800)
def overview() -> dict:
    from src.analysis import overview as ov

    return {
        "summary": ov.overall_summary(),
        "user_share": ov.user_type_share(),
        "bike_share": ov.bike_type_share(),
        "monthly": ov.monthly_trend(),
        "daily": ov.daily_trend(),
        "monthly_stats": ov.monthly_statistics_table(),
    }


@st.cache_data(show_spinner=False, ttl=1800)
def behavior() -> dict:
    """行为分析页数据：全部来自 `reports/analysis` 缓存。

    明细表有 4600 万行，每次开页都跑 GROUP BY 要几十秒；分析结果已由
    `python -m scripts.build_analysis_cache` 固化成小 CSV（口径与报告一致）。
    """
    from src.analysis import cache

    return {
        "temporal": {
            "hourly": cache.get("hour_profile"),
            "weekday": cache.get("weekday_profile"),
            "weekday_weekend": cache.get("weekday_weekend"),
            "hour_by_daytype": cache.get("hour_by_daytype"),
            "monthly": cache.get("monthly_profile"),
            "season": cache.get("season_profile"),
            "peaks": cache.get("peak_hours"),
            "heatmap": cache.get("heatmap"),
        },
        "users": {
            "duration": cache.get("duration_by_user"),
            "hourly": cache.get("hour_by_user"),
            "weekday": cache.get("weekday_by_user"),
            "daytype": cache.get("daytype_by_user"),
            "top_member": cache.get("top_member_stations"),
            "top_casual": cache.get("top_casual_stations"),
        },
        "duration_sample": cache.get("duration_sample").get(
            "duration_minutes", pd.Series(dtype="float64")
        ),
        "cache_stale": not cache.is_fresh(),
    }


@st.cache_data(show_spinner=False, ttl=1800)
def query_station_daily(station_id: str) -> pd.DataFrame:
    df = query_df(
        "SELECT demand_date, departures FROM daily_demand WHERE station_id = :sid ORDER BY demand_date",
        {"sid": station_id},
    )
    if not df.empty:
        df["demand_date"] = pd.to_datetime(df["demand_date"])
    return df


@st.cache_data(show_spinner=False, ttl=1800)
def spatial() -> dict:
    """空间页数据：站点表读数据库（2650 行），OD 与网格读分析缓存。"""
    from src.analysis import cache, spatial as sp

    return {
        "top_departures": cache.get("top_departure"),
        "top_arrivals": cache.get("top_arrival"),
        "stations": sp.station_table(),
        "od": cache.get("od_matrix"),
        "od_map": cache.get("od_map"),
        "grid": cache.get("grid"),
    }


@st.cache_data(show_spinner=False, ttl=1800)
def model_comparison() -> pd.DataFrame:
    p = project_path("reports", "model_comparison.csv")
    if p.exists():
        return pd.read_csv(p)
    return query_df(
        """
        SELECT model_name AS model, test_metrics FROM model_experiments
        ORDER BY id DESC
        """
    )


@st.cache_data(show_spinner=False, ttl=1800)
def model_metadata() -> dict:
    p = project_path("artifacts", "models", "metadata.json")
    if p.exists():
        return json.loads(Path(p).read_text(encoding="utf-8"))
    return {}


@st.cache_data(show_spinner=False, ttl=1800)
def prediction_stations() -> pd.DataFrame:
    return query_df(
        """
        SELECT p.station_id, MAX(s.station_name) AS station_name, COUNT(*) AS n
        FROM prediction_results p LEFT JOIN stations s ON s.station_id = p.station_id
        GROUP BY p.station_id ORDER BY n DESC
        """
    )


@st.cache_data(show_spinner=False, ttl=600)
def predictions(station_id: str, model: str, start: str, end: str) -> pd.DataFrame:
    return query_df(
        """
        SELECT target_hour, actual, predicted
        FROM prediction_results
        WHERE station_id = :sid AND model_version = :mv
          AND target_hour >= :start AND target_hour <= :end
        ORDER BY target_hour
        """,
        {"sid": station_id, "mv": model, "start": start, "end": end},
    )


@st.cache_data(show_spinner=False, ttl=600)
def prediction_index() -> pd.DataFrame:
    return query_df(
        """
        SELECT model_version, MIN(target_hour) AS start, MAX(target_hour) AS end, COUNT(*) AS n
        FROM prediction_results GROUP BY model_version ORDER BY start DESC
        """
    )


@st.cache_data(show_spinner=False, ttl=1800)
def feature_importance() -> pd.DataFrame:
    p = project_path("artifacts", "feature_importance.csv")
    if p.exists():
        return pd.read_csv(p)
    return pd.DataFrame(columns=["feature", "importance"])


@st.cache_data(show_spinner=False, ttl=900)
def station_demand_change(window_days: int = 30) -> pd.DataFrame:
    """最近 window_days 与上一周期的人均日出发量对比，用于调度优先级（需求侧）。"""
    df = query_df(
        """
        SELECT station_id, demand_date, departures
        FROM daily_demand
        """
    )
    if df.empty:
        return df
    df["demand_date"] = pd.to_datetime(df["demand_date"])
    latest = df["demand_date"].max()
    recent_start = latest - pd.Timedelta(days=window_days - 1)
    prev_start = recent_start - pd.Timedelta(days=window_days)

    recent = df[df["demand_date"] >= recent_start].groupby("station_id").agg(
        recent_daily=("departures", "mean"), recent_total=("departures", "sum"),
        recent_std=("departures", "std"), days=("demand_date", "nunique"),
    )
    prev = df[(df["demand_date"] >= prev_start) & (df["demand_date"] < recent_start)].groupby(
        "station_id"
    ).agg(prev_daily=("departures", "mean"), prev_days=("demand_date", "nunique"))
    out = recent.join(prev, how="left").reset_index()
    out["prev_daily"] = pd.to_numeric(out["prev_daily"], errors="coerce").fillna(0.0)
    out["recent_daily"] = pd.to_numeric(out["recent_daily"], errors="coerce")
    # 上一周期为 0 时环比无定义，置 NaN（不能写 pd.NA，否则整列退化为 object，无法排序）
    prev_vals = out["prev_daily"].to_numpy(dtype="float64")
    recent_vals = out["recent_daily"].to_numpy(dtype="float64")
    with np.errstate(divide="ignore", invalid="ignore"):
        pct = np.where(prev_vals > 0, (recent_vals - prev_vals) / prev_vals * 100.0, np.nan)
    out["change_pct"] = pct.astype("float64")
    st_names = query_df("SELECT station_id, station_name, lat, lng FROM stations")
    out = out.merge(st_names, on="station_id", how="left")
    return out


@st.cache_data(show_spinner=False, ttl=1800)
def home_extra() -> dict:
    """总览页新增区块的数据：热门站点、工作日/周末、高峰时段、近 30 天变化。

    全部来自既有分析缓存与 `daily_demand` 聚合，不新增任何统计口径。
    """
    from src.analysis import cache

    daily = cache.get("daily")
    recent = {}
    if not daily.empty:
        d = daily.copy()
        d["d"] = pd.to_datetime(d["d"])
        d = d.sort_values("d")
        last = d.tail(30)
        prev = d.tail(60).head(30)
        recent = {
            "last30_total": float(last["trips"].sum()),
            "prev30_total": float(prev["trips"].sum()),
            "last30_avg": float(last["trips"].mean()),
            "last_date": last["d"].max().strftime("%Y-%m-%d"),
            "series": last[["d", "trips"]].copy(),
        }
        if prev["trips"].sum() > 0:
            recent["change_pct"] = (recent["last30_total"] / recent["prev30_total"] - 1) * 100
    return {
        "top_departure": cache.get("top_departure").head(10),
        "top_arrival": cache.get("top_arrival").head(10),
        "weekday_weekend": cache.get("weekday_weekend"),
        "peak_hours": cache.get("peak_hours"),
        "recent": recent,
    }


@st.cache_data(show_spinner=False, ttl=1800)
def snapshot_meta() -> dict:
    """KPI 快照的生成时间，用于页面顶部“数据更新时间”。"""
    p = project_path("reports", "aggregate_summary.json")
    if not p.exists():
        return {}
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def export_frame(name: str) -> pd.DataFrame:
    """报告中心使用的导出数据。"""
    if name == "stations":
        return query_df(
            "SELECT station_id, station_name, lat, lng, departures, arrivals, total_trips FROM stations "
            "ORDER BY total_trips DESC"
        )
    if name == "monthly":
        return query_df("SELECT * FROM monthly_statistics ORDER BY month_key")
    if name == "hourly":
        return query_df(
            """
            SELECT station_id, demand_date, hour, departures FROM hourly_demand
            ORDER BY station_id, demand_date, hour LIMIT 200000
            """
        )
    raise ValueError(name)
