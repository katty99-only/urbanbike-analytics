"""特征工程：站点 × 小时 的出发需求序列 + 滞后/滚动/日历/天气特征。

防泄漏原则
----------
1. 所有滞后与滚动特征都先 `shift(1)`，只使用目标小时**之前**已观测到的需求；
2. 站点静态特征（历史总量分档）只用训练期数据计算；
3. 天气特征使用目标小时的天气（业务上对应“已知预报”），并在文档中说明该假设。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.common import get_logger, now_iso
from src.config import get_config, project_path
from src.database.query import query_df

LOG = get_logger("features.build", project_path("logs", "features.log"))

US_HOLIDAYS = {
    # 2025-2026 美国联邦法定假日（与 Citi Bike 需求相关的固定/浮动假日）
    "2025-12-25", "2026-01-01", "2026-01-19", "2026-02-16", "2026-05-25",
    "2026-06-19", "2026-07-03", "2026-07-04", "2026-09-07", "2026-10-12",
    "2026-11-11", "2026-11-26", "2026-11-27", "2026-12-25",
}


def station_ids_for_modeling(limit: int | None = None) -> list[str]:
    cfg = get_config()
    limit = limit or int(cfg["features"]["station_limit"])
    df = query_df(
        "SELECT station_id FROM stations ORDER BY departures DESC LIMIT :lim", {"lim": limit}
    )
    return df["station_id"].tolist()


def load_hourly_series(station_ids: list[str] | None = None,
                       start: str | None = None, end: str | None = None) -> pd.DataFrame:
    """读取站点小时需求，并补齐为完整小时网格（缺失小时=0 次出发）。"""
    station_ids = station_ids or station_ids_for_modeling()
    params = {"start": start, "end": end}
    where = ""
    if start:
        where += " AND demand_date >= :start"
    if end:
        where += " AND demand_date <= :end"
    df = query_df(
        f"""
        SELECT station_id, demand_date, hour, departures
        FROM hourly_demand
        WHERE station_id IN ({",".join(f"'{s}'" for s in station_ids)}) {where}
        """,
        params,
    )
    if df.empty:
        raise RuntimeError("hourly_demand 为空，请先构建聚合表")

    df["ts"] = pd.to_datetime(df["demand_date"].astype(str)) + pd.to_timedelta(df["hour"], unit="h")
    df = df[["station_id", "ts", "departures"]]

    full_index = pd.date_range(df["ts"].min(), df["ts"].max(), freq="h")
    wide = (
        df.pivot_table(index="ts", columns="station_id", values="departures", aggfunc="sum")
        .reindex(full_index)
        .fillna(0.0)
        .astype("float32")
    )
    long = wide.stack().rename("departures").reset_index()
    long.columns = ["ts", "station_id", "departures"]
    long = long.sort_values(["station_id", "ts"]).reset_index(drop=True)
    return long


def add_calendar_features(df: pd.DataFrame, holidays: set[str] | None = None) -> pd.DataFrame:
    holidays = holidays or US_HOLIDAYS
    ts = df["ts"]
    df = df.copy()
    df["hour"] = ts.dt.hour.astype("int8")
    df["dow"] = ts.dt.day_of_week.astype("int8")
    df["month"] = ts.dt.month.astype("int8")
    df["day"] = ts.dt.day.astype("int8")
    df["is_weekend"] = (df["dow"] >= 5).astype("int8")
    df["is_holiday"] = ts.dt.strftime("%Y-%m-%d").isin(holidays).astype("int8")
    df["hour_sin"] = np.sin(2 * np.pi * df["hour"] / 24).astype("float32")
    df["hour_cos"] = np.cos(2 * np.pi * df["hour"] / 24).astype("float32")
    df["dow_sin"] = np.sin(2 * np.pi * df["dow"] / 7).astype("float32")
    df["dow_cos"] = np.cos(2 * np.pi * df["dow"] / 7).astype("float32")
    return df


def add_lag_features(df: pd.DataFrame, lags: list[int], windows: list[int]) -> pd.DataFrame:
    """按站点分组生成滞后与滚动均值特征；全部 shift(1) 以避免使用目标时刻信息。

    注意：滚动统计必须在**站点内**进行，否则会把相邻站点数据混进来（既是泄漏也是错误）。
    """
    df = df.sort_values(["station_id", "ts"]).copy()
    g = df.groupby("station_id", sort=False)["departures"]

    for lag in lags:
        df[f"lag_{lag}"] = g.shift(lag).astype("float32")

    for w in windows:
        minp = max(2, w // 4)
        df[f"roll_mean_{w}"] = g.transform(
            lambda s, w=w, minp=minp: s.shift(1).rolling(w, min_periods=minp).mean()
        ).astype("float32")
        df[f"roll_max_{w}"] = g.transform(
            lambda s, w=w, minp=minp: s.shift(1).rolling(w, min_periods=minp).max()
        ).astype("float32")

    # 同站点同星期同小时的历史均值（组内扩展均值，仍然只用过去数据）
    df["dow_hour_mean"] = (
        df.groupby(["station_id", "dow", "hour"])["departures"]
        .transform(lambda s: s.shift(1).expanding().mean())
        .astype("float32")
    )
    return df


def add_weather_features(df: pd.DataFrame, weather: pd.DataFrame | None) -> pd.DataFrame:
    if weather is None or weather.empty:
        df["temperature_c"] = np.nan
        df["precipitation_mm"] = np.nan
        return df
    w = weather.copy()
    w["ts"] = pd.to_datetime(w["time"]).dt.floor("h")
    cols = [c for c in ("temperature_c", "precipitation_mm", "windspeed_kmh", "humidity_pct") if c in w.columns]
    w = w[["ts"] + cols].drop_duplicates("ts")
    df = df.merge(w, on="ts", how="left")
    return df


def build_feature_frame(station_ids: list[str] | None = None,
                        start: str | None = None, end: str | None = None,
                        with_weather: bool = True) -> pd.DataFrame:
    cfg = get_config()
    df = load_hourly_series(station_ids, start, end)
    df = add_calendar_features(df)
    df = add_lag_features(df, cfg["features"]["lags"], cfg["features"]["rolling_windows"])

    if with_weather:
        try:
            from src.analysis.weather import fetch_weather

            weather = fetch_weather(
                (df["ts"].min()).strftime("%Y-%m-%d"), (df["ts"].max()).strftime("%Y-%m-%d")
            )
            df = add_weather_features(df, weather)
        except Exception as exc:  # noqa: BLE001
            LOG.warning("天气特征不可用，将跳过天气列：%s", exc)
            df = add_weather_features(df, None)
    else:
        df = add_weather_features(df, None)

    # 站点静态特征：仅在训练段计算（由调用方在切分后覆盖），这里先放置占位
    df["station_id"] = df["station_id"].astype("string")
    return df


def feature_columns(df: pd.DataFrame) -> list[str]:
    base = [
        "hour", "dow", "month", "day", "is_weekend", "is_holiday",
        "hour_sin", "hour_cos", "dow_sin", "dow_cos",
    ]
    lags = [c for c in df.columns if c.startswith("lag_")]
    rolls = [c for c in df.columns if c.startswith("roll_")]
    extra = [c for c in ("dow_hour_mean", "temperature_c", "precipitation_mm",
                         "windspeed_kmh", "humidity_pct") if c in df.columns]
    return base + sorted(lags) + sorted(rolls) + extra


def save_feature_config(df: pd.DataFrame, out: Path | None = None) -> Path:
    cfg = get_config()
    payload: dict[str, Any] = {
        "generated_at": now_iso(),
        "target": "departures (station_id + hour)",
        "feature_columns": feature_columns(df),
        "lags": cfg["features"]["lags"],
        "rolling_windows": cfg["features"]["rolling_windows"],
        "station_limit": cfg["features"]["station_limit"],
        "dense_grid": cfg["features"]["dense_grid"],
        "leakage_control": "all lag/rolling features are shift(1); station static features computed on train split only",
        "weather_assumption": "weather at target hour treated as known forecast",
        "row_count": int(len(df)),
        "time_range": [str(df["ts"].min()), str(df["ts"].max())],
    }
    out = out or project_path("artifacts", "feature_config.json")
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def main() -> None:
    df = build_feature_frame()
    path = project_path("data", "processed", "features.parquet")
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    save_feature_config(df)
    print(f"特征表：{len(df):,} 行，{df.shape[1]} 列 -> {path}")
    print(df[["ts", "station_id", "departures", "hour", "lag_1", "lag_24", "roll_mean_24"]].tail())


if __name__ == "__main__":
    main()
