"""天气关联分析（扩展模块，基于 Open-Meteo 公开历史天气）。

失败隔离：本模块任何异常都不影响基础系统；未取到天气数据时，
下游页面显示“天气数据不可用”，而不是伪造数值。
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import requests

from src.common import get_logger, now_iso
from src.config import ensure_dir, get_config, project_path
from src.database.query import month_expr, query_df

LOG = get_logger("analysis.weather", project_path("logs", "weather.log"))

VARS_MAP = {
    "temperature_2m": "temperature_c",
    "precipitation": "precipitation_mm",
    "rain": "rain_mm",
    "snowfall": "snowfall_cm",
    "windspeed_10m": "windspeed_kmh",
    "relativehumidity_2m": "humidity_pct",
    "weathercode": "weather_code",
}


def weather_cache_path() -> Path:
    return Path(get_config()["data"]["external_dir"]) / "weather_nyc_hourly.parquet"


def fetch_weather(start: str, end: str, force: bool = False) -> pd.DataFrame:
    """从 Open-Meteo Archive API 拉取 NYC 逐小时天气，落盘为 Parquet。"""
    cache = weather_cache_path()
    if cache.exists() and not force:
        df = pd.read_parquet(cache)
        if df["time"].min().date().isoformat() <= start and df["time"].max().date().isoformat() >= end:
            return df

    cfg = get_config()["weather"]
    params = {
        "latitude": cfg["latitude"],
        "longitude": cfg["longitude"],
        "start_date": start,
        "end_date": end,
        "hourly": ",".join(cfg["hourly_vars"]),
        "timezone": cfg["timezone"],
    }
    LOG.info("请求 Open-Meteo：%s ~ %s", start, end)
    resp = requests.get(cfg["archive_url"], params=params, timeout=90)
    resp.raise_for_status()
    payload = resp.json()
    hourly = payload.get("hourly")
    if not hourly:
        raise RuntimeError(f"Open-Meteo 返回缺少 hourly 字段：{str(payload)[:200]}")

    df = pd.DataFrame({"time": pd.to_datetime(hourly["time"])})
    for src, dst in VARS_MAP.items():
        if src in hourly:
            df[dst] = hourly[src]

    df["source"] = "Open-Meteo Archive API"
    df["latitude"] = payload.get("latitude")
    df["longitude"] = payload.get("longitude")
    df["timezone"] = payload.get("timezone")
    df["fetched_at"] = now_iso()

    ensure_dir(cache.parent)
    df.to_parquet(cache, index=False)
    meta = {
        "provider": "Open-Meteo",
        "endpoint": cfg["archive_url"],
        "latitude": payload.get("latitude"),
        "longitude": payload.get("longitude"),
        "timezone": payload.get("timezone"),
        "start": start,
        "end": end,
        "variables": list(VARS_MAP.values()),
        "units": {
            "temperature_c": "°C", "precipitation_mm": "mm", "rain_mm": "mm",
            "snowfall_cm": "cm", "windspeed_kmh": "km/h", "humidity_pct": "%",
            "weather_code": "WMO code",
        },
        "rows": int(len(df)),
        "fetched_at": now_iso(),
        "license": "Open-Meteo data is free for non-commercial use (CC BY 4.0 attribution)",
    }
    (project_path("reports", "weather_source.json")).write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return df


def daily_weather(weather: pd.DataFrame) -> pd.DataFrame:
    w = weather.copy()
    w["date"] = pd.to_datetime(w["time"]).dt.date
    agg = {
        "temperature_c": "mean", "precipitation_mm": "sum", "rain_mm": "sum",
        "snowfall_cm": "sum", "windspeed_kmh": "mean", "humidity_pct": "mean",
    }
    agg = {k: v for k, v in agg.items() if k in w.columns}
    return w.groupby("date", as_index=False).agg(agg)


def daily_demand() -> pd.DataFrame:
    return query_df(
        f"""
        SELECT date(started_at) AS date, COUNT(*) AS trips
        FROM trips GROUP BY 1 ORDER BY 1
        """
    )


def weather_demand_correlation(weather: pd.DataFrame | None = None) -> dict:
    """日需求与天气因子的相关性与分箱统计。"""
    if weather is None:
        weather = fetch_weather("2025-12-01", "2026-11-30")
    w = daily_weather(weather)
    d = daily_demand()
    d["date"] = pd.to_datetime(d["date"]).dt.date
    merged = d.merge(w, on="date", how="inner")
    if merged.empty:
        return {"available": False}

    corr = {}
    for col in ("temperature_c", "precipitation_mm", "windspeed_kmh", "humidity_pct"):
        if col in merged.columns:
            corr[col] = float(merged["trips"].corr(merged[col]))

    merged["temp_bin"] = pd.cut(merged["temperature_c"], bins=[-30, 0, 5, 10, 15, 20, 25, 30, 45])
    by_temp = merged.groupby("temp_bin", observed=True).agg(
        days=("trips", "size"), avg_trips=("trips", "mean")
    ).reset_index()
    by_temp["temp_bin"] = by_temp["temp_bin"].astype(str)

    merged["rain_bin"] = pd.cut(merged["precipitation_mm"], bins=[-0.01, 0, 1, 5, 15, 1000],
                                labels=["无降水", "0-1mm", "1-5mm", "5-15mm", ">15mm"])
    by_rain = merged.groupby("rain_bin", observed=True).agg(
        days=("trips", "size"), avg_trips=("trips", "mean")
    ).reset_index()
    by_rain["rain_bin"] = by_rain["rain_bin"].astype(str)

    return {
        "available": True,
        "series": merged,
        "correlations": corr,
        "by_temperature": by_temp,
        "by_rain": by_rain,
    }
