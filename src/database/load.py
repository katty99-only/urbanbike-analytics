"""Parquet -> 数据库装载与聚合表构建。

装载策略
--------
* `trips`：按月分批 executemany 写入，`INSERT OR IGNORE` 处理跨月重复 ride_id。
* `stations` / `monthly_statistics` / `daily_demand` / `hourly_demand`：由 Parquet 直接聚合后覆盖写入，
  避免在数据库里对大表做全表 GROUP BY。
* `hourly_demand` 仅保存建模站点集合（configs/features.station_limit）的逐小时序列，
  全网小时画像通过 trips 聚合查询实时计算，理由见 docs/architecture.md。
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

import pandas as pd
import pyarrow.dataset as ds
from sqlalchemy import delete, insert, text

from src.common import get_logger, now_iso
from src.config import get_config, get_database_backend, project_path
from src.database.db import get_engine, init_db, reset_analytics_tables
from src.database.schema import (
    daily_demand,
    data_ingestion_logs,
    hourly_demand,
    monthly_statistics,
    stations,
    trips,
)

LOG = get_logger("database.load", project_path("logs", "database.log"))

TRIP_COLUMNS = [
    "ride_id", "rideable_type", "started_at", "ended_at", "duration_minutes",
    "start_station_id", "start_station_name", "end_station_id", "end_station_name",
    "start_lat", "start_lng", "end_lat", "end_lng", "member_casual",
    "start_hour", "day_of_week", "is_weekend", "month_key",
]


# --------------------------------------------------------------------------- #
# 工具
# --------------------------------------------------------------------------- #
def available_months() -> list[str]:
    root = Path(get_config()["data"]["processed_dir"]) / "trips"
    if not root.exists():
        return []
    months = sorted(p.name.split("=")[1] for p in root.glob("month=*") if (p / "trips.parquet").exists())
    return months


def load_parquet(months: list[str] | None = None, columns: list[str] | None = None) -> pd.DataFrame:
    """读取若干月份 Parquet 为 DataFrame（内存内使用，调用方注意规模）。"""
    months = months or available_months()
    frames = []
    for m in months:
        p = Path(get_config()["data"]["processed_dir"]) / "trips" / f"month={m}" / "trips.parquet"
        if not p.exists():
            continue
        frames.append(pd.read_parquet(p, columns=columns))
    if not frames:
        return pd.DataFrame(columns=columns or TRIP_COLUMNS)
    return pd.concat(frames, ignore_index=True)


def iter_parquet_batches(month: str, batch_size: int = 200_000) -> Iterable[pd.DataFrame]:
    p = Path(get_config()["data"]["processed_dir"]) / "trips" / f"month={month}" / "trips.parquet"
    if not p.exists():
        return
    dataset = ds.dataset(str(p), format="parquet")
    for batch in dataset.to_batches(batch_size=batch_size):
        df = batch.to_pandas()
        yield df


# --------------------------------------------------------------------------- #
# trips 装载
# --------------------------------------------------------------------------- #
def _insert_sql(table_name: str, cols: list[str]) -> str:
    backend = get_database_backend()
    placeholders = ", ".join(["?"] * len(cols))
    collist = ", ".join(cols)
    if backend == "sqlite":
        return f"INSERT OR IGNORE INTO {table_name} ({collist}) VALUES ({placeholders})"
    return f"INSERT INTO {table_name} ({collist}) VALUES ({placeholders}) ON CONFLICT DO NOTHING"


def _sqlite_safe(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """把 pandas 缺失值（NaN / NaT / pd.NA）统一转成 Python None。

    pandas 的 `string`/`boolean` 扩展类型缺失值不是 NaN 而是 `pd.NA`，
    `DataFrame.where` 不会把 `pd.NA` 换成 None，直接绑参会在 sqlite3 抛
    `type 'NAType' is not supported`；NaT 同样无法绑定。这里逐列统一处理：
    时间列转 Python datetime，其余列转 object 后替换缺失值。
    """
    out = pd.DataFrame(index=df.index)
    for c in cols:
        col = df[c]
        if pd.api.types.is_datetime64_any_dtype(col):
            vals = [None if v is None or v is pd.NaT or pd.isna(v) else v.to_pydatetime()
                    if hasattr(v, "to_pydatetime") else v for v in col]
        else:
            vals = [None if pd.isna(v) else v for v in col.astype(object)]
        # 关键：必须显式指定 dtype=object。用普通列表赋值时 pandas 会重新推断类型，
        # 含 Timestamp + None 的列表会被重新推断成 datetime64，None 又被还原为 NaT，
        # 绑定参数时 sqlite 方言抛 "cannot convert float NaN to integer"。
        out[c] = pd.Series(vals, index=df.index, dtype="object")
    return out


def _prepare_rows(df: pd.DataFrame) -> list[tuple]:
    df = df.copy()
    for c in ("started_at", "ended_at"):
        df[c] = pd.to_datetime(df[c]).dt.to_pydatetime()
    df["is_weekend"] = df["is_weekend"].astype(bool)
    df = _sqlite_safe(df, TRIP_COLUMNS)
    return [tuple(r) for r in df[TRIP_COLUMNS].itertuples(index=False, name=None)]


def load_trips(months: list[str] | None = None, batch_size: int = 200_000,
               replace_month: bool = False) -> dict[str, Any]:
    """把 Parquet 装载进 trips 表，返回每月的装载统计。"""
    months = months or available_months()
    engine = get_engine()
    sql = _insert_sql("trips", TRIP_COLUMNS)
    results: dict[str, Any] = {}

    for m in months:
        t0 = time.time()
        with engine.begin() as conn:
            if replace_month:
                conn.execute(delete(trips).where(trips.c.month_key == m))
            before = conn.execute(text("SELECT COUNT(*) FROM trips")).scalar_one()

        inserted = 0
        read = 0
        with engine.connect() as conn:
            raw = conn.connection.dbapi_connection
            cursor = raw.cursor()
            for df in iter_parquet_batches(m, batch_size=batch_size):
                read += len(df)
                # 按主键排序后再写入：主键 B 树的插入变为近似顺序追加，
                # 显著减少随机页写入（千万行级装载时是数量级的差别）。
                df = df.sort_values("ride_id", kind="stable")
                rows = _prepare_rows(df)
                cursor.executemany(sql, rows)
                raw.commit()
                inserted += len(rows)
        with engine.connect() as conn:
            after = conn.execute(text("SELECT COUNT(*) FROM trips")).scalar_one()

        real_inserted = after - before
        dup = inserted - real_inserted
        results[m] = {
            "rows_read": read,
            "rows_attempted": inserted,
            "rows_inserted": real_inserted,
            "duplicates_skipped": dup,
            "seconds": round(time.time() - t0, 2),
        }
        LOG.info("[%s] trips 装载 %d 行，实际新增 %d，重复跳过 %d，用时 %.0fs",
                 m, read, real_inserted, dup, time.time() - t0)
        with engine.begin() as conn:
            conn.execute(insert(data_ingestion_logs).values(
                month_key=m, stage="load_trips", rows_in=read, rows_out=real_inserted,
                status="success", message=f"duplicates_skipped={dup}", created_at=datetime.now(),
            ))
    return results


# --------------------------------------------------------------------------- #
# 聚合表
# --------------------------------------------------------------------------- #
def _mode_or_first(s: pd.Series):
    s = s.dropna()
    if s.empty:
        return None
    m = s.mode()
    return m.iloc[0] if len(m) else s.iloc[0]


def _top_stations(months: list[str], limit: int) -> set[str]:
    """轻量第一遍扫描：只读出发站点列，统计全年出发量最高的 limit 个站点。

    小时序列只对这些建模站点落库；先算出站点集合，才能在主循环里即时过滤，
    避免把全网 2000+ 站点 × 365 天 × 24 小时的中间结果全部堆在内存里。
    """
    totals: dict[str, int] = {}
    for m in months:
        p = Path(get_config()["data"]["processed_dir"]) / "trips" / f"month={m}" / "trips.parquet"
        if not p.exists():
            continue
        col = pd.read_parquet(p, columns=["start_station_id"])["start_station_id"]
        for sid, cnt in col.value_counts().items():
            if sid is None:
                continue
            totals[str(sid)] = totals.get(str(sid), 0) + int(cnt)
    ranked = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)[:limit]
    return {k for k, _ in ranked}


def build_aggregates(months: list[str] | None = None, summary_path: str | Path | None = None) -> dict[str, Any]:
    """从清洗后的 Parquet 重建聚合表（stations/daily/hourly/monthly）。

    `summary_path` 可指定聚合摘要的落盘位置；测试必须传入临时路径，
    否则会用小样本覆盖真实的 `reports/aggregate_summary.json`（曾发生，导致
    KPI 快照被污染、首屏退回 156 秒的全表排序）。
    """
    months = months or available_months()
    if not months:
        raise RuntimeError("没有可用的清洗后数据，请先运行清洗")

    cfg = get_config()
    station_limit = int(cfg["features"]["station_limit"])
    engine = get_engine()
    reset_analytics_tables()
    top_ids = _top_stations(months, station_limit)
    LOG.info("建模站点集合：%d 个（按全年出发量取前 %d）", len(top_ids), station_limit)

    daily_parts = []
    hourly_parts = []
    monthly_rows = []
    station_frames = []

    for m in months:
        df = load_parquet([m], columns=[
            "started_at", "ended_at", "duration_minutes", "start_station_id", "start_station_name",
            "end_station_id", "end_station_name", "start_lat", "start_lng", "end_lat", "end_lng",
            "member_casual", "rideable_type", "start_hour", "day_of_week", "is_weekend", "month_key",
        ])
        if df.empty:
            continue
        df["demand_date"] = pd.to_datetime(df["started_at"]).dt.date

        # --- 站点维度 ---
        # 计数用开始时间（该装载列必然非空且已在列选择中），不需要额外读取 ride_id 列
        dep = df.groupby("start_station_id", dropna=True).agg(
            departures=("started_at", "size"),
            station_name=("start_station_name", _mode_or_first),
            lat=("start_lat", "median"),
            lng=("start_lng", "median"),
            first_seen=("started_at", "min"),
            last_seen=("started_at", "max"),
        ).reset_index().rename(columns={"start_station_id": "station_id"})
        arr = df.groupby("end_station_id", dropna=True).agg(
            arrivals=("ended_at", "size"),
            station_name_end=("end_station_name", _mode_or_first),
            lat_end=("end_lat", "median"),
            lng_end=("end_lng", "median"),
        ).reset_index().rename(columns={"end_station_id": "station_id"})
        st = dep.merge(arr, on="station_id", how="outer")
        st["station_name"] = st["station_name"].fillna(st["station_name_end"])
        st["lat"] = st["lat"].fillna(st["lat_end"])
        st["lng"] = st["lng"].fillna(st["lng_end"])
        station_frames.append(st[[
            "station_id", "station_name", "lat", "lng", "departures", "arrivals",
            "first_seen", "last_seen",
        ]])

        # --- 日需求（全部站点） ---
        d = df.groupby(["start_station_id", "demand_date"], dropna=True).size().rename("departures")
        a = df.groupby(["end_station_id", "demand_date"], dropna=True).size().rename("arrivals")
        daily = pd.concat([d, a], axis=1).fillna(0).reset_index()
        daily.columns = ["station_id", "demand_date", "departures", "arrivals"]
        daily_parts.append(daily)

        # --- 月统计 ---
        monthly_rows.append({
            "month_key": m,
            "total_trips": int(len(df)),
            "active_stations": int(df["start_station_id"].nunique()),
            "avg_duration_minutes": float(df["duration_minutes"].mean()),
            "median_duration_minutes": float(df["duration_minutes"].median()),
            "member_trips": int((df["member_casual"] == "member").sum()),
            "casual_trips": int((df["member_casual"] == "casual").sum()),
            "electric_trips": int(df["rideable_type"].fillna("").str.contains("electric").sum()),
            "classic_trips": int(df["rideable_type"].fillna("").str.contains("classic").sum()),
            "weekend_trips": int(df["is_weekend"].sum()),
            "weekday_trips": int((~df["is_weekend"].astype(bool)).sum()),
        })

        # --- 站点小时序列（仅建模站点，边算边过滤，控制内存） ---
        h = (
            df[df["start_station_id"].isin(top_ids)]
            .groupby(["start_station_id", "demand_date", "start_hour"], dropna=True)
            .size().rename("departures").reset_index()
            .rename(columns={"start_station_id": "station_id", "start_hour": "hour"})
        )
        hourly_parts.append(h)
        LOG.info("[%s] 聚合完成：日 %d 行，小时 %d 行", m, len(daily), len(h))

    # ---- stations ----
    st_all = pd.concat(station_frames, ignore_index=True)
    st_all["total_trips"] = st_all["departures"].fillna(0) + st_all["arrivals"].fillna(0)
    stations_df = st_all.groupby("station_id").agg(
        station_name=("station_name", _mode_or_first),
        lat=("lat", "median"),
        lng=("lng", "median"),
        departures=("departures", "sum"),
        arrivals=("arrivals", "sum"),
        total_trips=("total_trips", "sum"),
        first_seen=("first_seen", "min"),
        last_seen=("last_seen", "max"),
    ).reset_index()
    stations_df["departures"] = stations_df["departures"].fillna(0).astype("int64")
    stations_df["arrivals"] = stations_df["arrivals"].fillna(0).astype("int64")
    stations_df["total_trips"] = stations_df["total_trips"].astype("int64")

    # 站点坐标：只保留落在 NYC bbox 内的坐标，避免无效坐标污染地图
    bbox = cfg["cleaning"]["bbox"]
    bad_coord = (
        stations_df["lat"].isna() | stations_df["lng"].isna()
        | (stations_df["lat"] < bbox["lat_min"]) | (stations_df["lat"] > bbox["lat_max"])
        | (stations_df["lng"] < bbox["lng_min"]) | (stations_df["lng"] > bbox["lng_max"])
    )
    stations_df.loc[bad_coord, ["lat", "lng"]] = None
    stations_df["first_seen"] = pd.to_datetime(stations_df["first_seen"])
    stations_df["last_seen"] = pd.to_datetime(stations_df["last_seen"])

    # ---- 写 stations / monthly ----
    LOG.info("stations 聚合 dtype：%s", stations_df.dtypes.to_dict())
    for c in ("departures", "arrivals", "total_trips"):
        n_nan = int(stations_df[c].isna().sum())
        if n_nan:
            LOG.warning("stations.%s 中存在 %d 个缺失值，将按 0 处理", c, n_nan)
            stations_df[c] = stations_df[c].fillna(0)
        # 计数列必须是整数：经 object 化后逐值转成 Python int，避免 numpy 浮点进入绑定参数
        stations_df[c] = [int(v) for v in stations_df[c]]

    st_out = _sqlite_safe(
        stations_df, ["station_id", "station_name", "lat", "lng", "departures",
                      "arrivals", "total_trips", "first_seen", "last_seen"]
    )
    mon_out = _sqlite_safe(pd.DataFrame(monthly_rows), [c.name for c in monthly_statistics.columns])
    with engine.begin() as conn:
        conn.execute(stations.insert(), st_out.to_dict("records"))
        conn.execute(monthly_statistics.insert(), mon_out.to_dict("records"))

    # ---- daily ----
    daily_all = pd.concat(daily_parts, ignore_index=True)
    daily_all = daily_all.groupby(["station_id", "demand_date"], as_index=False).sum()
    daily_all["demand_date"] = pd.to_datetime(daily_all["demand_date"]).dt.date
    _bulk_insert("daily_demand", daily_all, ["station_id", "demand_date", "departures", "arrivals"],
                  chunk=100_000)

    # ---- hourly（已在主循环内过滤为建模站点） ----
    hourly_all = pd.concat(hourly_parts, ignore_index=True)
    hourly_all = hourly_all.groupby(["station_id", "demand_date", "hour"], as_index=False)["departures"].sum()
    hourly_all["demand_date"] = pd.to_datetime(hourly_all["demand_date"]).dt.date
    hourly_all["arrivals"] = 0
    _bulk_insert("hourly_demand", hourly_all,
                 ["station_id", "demand_date", "hour", "departures", "arrivals"], chunk=100_000)

    summary = {
        "generated_at": now_iso(),
        "months": months,
        "stations": int(len(stations_df)),
        "stations_with_coords": int(stations_df["lat"].notna().sum()),
        "daily_rows": int(len(daily_all)),
        "hourly_rows": int(len(hourly_all)),
        "hourly_station_limit": station_limit,
        "monthly_rows": len(monthly_rows),
    }
    out = Path(summary_path) if summary_path else project_path("reports", "aggregate_summary.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    LOG.info("聚合完成：%s", summary)
    return summary


def _bulk_insert(table_name: str, df: pd.DataFrame, cols: list[str], chunk: int = 100_000) -> int:
    engine = get_engine()
    sql = _insert_sql(table_name, cols)
    total = 0
    with engine.connect() as conn:
        raw = conn.connection.dbapi_connection
        cursor = raw.cursor()
        for start in range(0, len(df), chunk):
            part = _sqlite_safe(df.iloc[start:start + chunk], cols)
            rows = [tuple(r) for r in part.itertuples(index=False, name=None)]
            cursor.executemany(sql, rows)
            raw.commit()
            total += len(rows)
    LOG.info("  %s 写入 %d 行", table_name, total)
    return total


def load_all(months: list[str] | None = None, skip_trips: bool = False) -> dict[str, Any]:
    months = months or available_months()
    init_db()
    result: dict[str, Any] = {"months": months, "backend": get_database_backend()}
    if not skip_trips:
        result["trips"] = load_trips(months)
    result["aggregates"] = build_aggregates(months)
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description="装载 Parquet 到数据库并构建聚合表")
    ap.add_argument("--months", nargs="*", default=None)
    ap.add_argument("--skip-trips", action="store_true")
    ap.add_argument("--replace", action="store_true", help="先删除该月已导入的 trips 再导入")
    args = ap.parse_args()
    init_db()
    months = args.months or available_months()
    res: dict[str, Any] = {"backend": get_database_backend(), "months": months}
    if not args.skip_trips:
        res["trips"] = load_trips(months, replace_month=args.replace)
    res["aggregates"] = build_aggregates(months)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
