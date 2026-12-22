"""页面的数据访问层：集中缓存，避免重复查询数据库。"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from src.config import project_path
from src.database.db import row_count, table_names
from src.database.query import backend, query_df


def db_ready() -> bool:
    try:
        return "trips" in table_names() and row_count("trips") > 0
    except Exception:  # noqa: BLE001
        return False


@st.cache_data(show_spinner=False, ttl=1800)
def months() -> list[str]:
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
    out["prev_daily"] = out["prev_daily"].fillna(0)
    out["change_pct"] = (out["recent_daily"] - out["prev_daily"]) / out["prev_daily"].replace(0, pd.NA) * 100
    st_names = query_df("SELECT station_id, station_name, lat, lng FROM stations")
    out = out.merge(st_names, on="station_id", how="left")
    return out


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
