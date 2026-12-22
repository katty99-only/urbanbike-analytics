"""原始 ZIP -> 清洗后 Parquet（分月分区）。

设计要点
--------
1. **不一次性读入内存**：逐个 ZIP、逐个 CSV、按 `chunk_size` 分块读取。
2. **字段自适应**：Citi Bike 历史上出现过两套字段命名（legacy 与 current），
   统一映射到内部规范列，缺列补 NA，不假定所有月份字段一致。
3. **不做静默删除**：每条被丢弃的记录都计入对应原因，最终写入质量报告。
4. **跨月重复**：月度内按 ride_id 去重；跨月重复由数据库唯一约束二次拦截
   （见 src/database/load.py），避免在内存中维护上千万 ID 集合。
"""
from __future__ import annotations

import argparse
import json
import zipfile
from collections import Counter
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Iterator

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from src.common import get_logger, month_bounds, now_iso
from src.config import ensure_dir, get_config, project_path

LOG = get_logger("processing.clean", project_path("logs", "processing.log"))

# 规范列 -> 可能出现的原始列名（按优先级）
COLUMN_ALIASES: dict[str, list[str]] = {
    "ride_id": ["ride_id", "ride id", "trip_id"],
    "rideable_type": ["rideable_type", "bike_type", "bike type"],
    "started_at": ["started_at", "starttime", "start_time", "start time"],
    "ended_at": ["ended_at", "stoptime", "stop_time", "stop time"],
    "start_station_name": ["start_station_name", "start station name", "start_station"],
    "start_station_id": ["start_station_id", "start station id", "start_station", "start station"],
    "end_station_name": ["end_station_name", "end station name", "end_station"],
    "end_station_id": ["end_station_id", "end station id", "end_station", "end station"],
    "start_lat": ["start_lat", "start station latitude", "start_station_latitude"],
    "start_lng": ["start_lng", "start station longitude", "start_station_longitude"],
    "end_lat": ["end_lat", "end station latitude", "end_station_latitude"],
    "end_lng": ["end_lng", "end station longitude", "end_station_longitude"],
    "member_casual": ["member_casual", "usertype", "user_type", "user type"],
}

CANONICAL_COLUMNS = list(COLUMN_ALIASES.keys())


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """把原始列名映射为规范列；缺失列补 NA。"""
    lowered = {c.strip().lower().replace("  ", " "): c for c in df.columns}
    out = pd.DataFrame(index=df.index)
    used: set[str] = set()
    for target, aliases in COLUMN_ALIASES.items():
        src = None
        for alias in aliases:
            key = alias.strip().lower()
            if key in lowered and lowered[key] not in used:
                src = lowered[key]
                break
        if src is None:
            out[target] = pd.NA
        else:
            out[target] = df[src]
            used.add(src)
    return out


def _normalize_member(x: Any) -> Any:
    if pd.isna(x):
        return pd.NA
    s = str(x).strip().lower()
    if s in ("member", "subscriber", "annual", "member "):
        return "member"
    if s in ("casual", "customer", "single", "day pass", "casual "):
        return "casual"
    return pd.NA


def _to_num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce")


def clean_chunk(df: pd.DataFrame, cfg: dict[str, Any], stats: Counter) -> pd.DataFrame:
    """清洗单个分块，返回规范结构；所有丢弃原因计入 stats。"""
    stats["rows_read"] += len(df)
    if df.empty:
        return pd.DataFrame()

    df = _normalize_columns(df)
    stats["missing_column_rows"] += int(df[["started_at", "ended_at"]].isna().any(axis=1).sum())

    # --- 时间解析 ---
    for col in ("started_at", "ended_at"):
        df[col] = pd.to_datetime(df[col], format="ISO8601", errors="coerce")
    bad_time = df["started_at"].isna() | df["ended_at"].isna()
    stats["invalid_or_missing_time"] += int(bad_time.sum())
    stats["invalid_time_rows"] += int((df["started_at"].isna() != df["ended_at"].isna()).sum())
    # 先剔除时间不可解析的行，保证后续布尔掩码与索引对齐
    df = df[~bad_time].reset_index(drop=True)

    # --- 时长 ---
    dur = (df["ended_at"] - df["started_at"]).dt.total_seconds() / 60.0
    df["duration_minutes"] = dur

    neg = df["duration_minutes"] < 0
    stats["negative_duration_rows"] += int(neg.sum())
    df = df[~neg].reset_index(drop=True)

    too_long = df["duration_minutes"] > cfg["cleaning"]["max_duration_minutes"]
    stats["over_max_duration_rows"] += int(too_long.sum())
    df = df[~too_long].reset_index(drop=True)

    too_short = df["duration_minutes"] < cfg["cleaning"]["min_duration_minutes"]
    stats["under_min_duration_rows"] += int(too_short.sum())

    # --- 坐标 ---
    for c in ("start_lat", "start_lng", "end_lat", "end_lng"):
        df[c] = _to_num(df[c])
    bbox = cfg["cleaning"]["bbox"]
    for side in ("start", "end"):
        lat, lng = f"{side}_lat", f"{side}_lng"
        missing = df[lat].isna() | df[lng].isna()
        stats[f"{side}_missing_coord_rows"] += int(missing.sum())
        outside = (
            (df[lat] < bbox["lat_min"]) | (df[lat] > bbox["lat_max"])
            | (df[lng] < bbox["lng_min"]) | (df[lng] > bbox["lng_max"])
        ) & ~missing
        stats[f"{side}_out_of_bbox_rows"] += int(outside.sum())
        df.loc[missing | outside, [lat, lng]] = pd.NA  # 保留记录，但坐标置空，避免被误画到地图

    # --- 站点标识 ---
    df["start_station_id"] = df["start_station_id"].astype("string").str.strip()
    df["end_station_id"] = df["end_station_id"].astype("string").str.strip()
    df["start_station_name"] = df["start_station_name"].astype("string").str.strip()
    df["end_station_name"] = df["end_station_name"].astype("string").str.strip()
    stats["missing_start_station_rows"] += int(df["start_station_id"].isna().sum())

    # --- 用户类型 ---
    raw_member = df["member_casual"]
    df["member_casual"] = raw_member.map(_normalize_member).astype("string")
    stats["unknown_user_type_rows"] += int(df["member_casual"].isna().sum())

    # --- 骑行类型 ---
    df["rideable_type"] = df["rideable_type"].astype("string").str.strip().str.lower()

    # --- ride_id ---
    df["ride_id"] = df["ride_id"].astype("string").str.strip()
    no_id = df["ride_id"].isna() | (df["ride_id"] == "")
    stats["missing_ride_id_rows"] += int(no_id.sum())
    df = df[~no_id]

    # --- 月内去重 ---
    before = len(df)
    df = df.drop_duplicates(subset="ride_id", keep="first")
    stats["duplicate_within_month_rows"] += before - len(df)

    # --- 派生特征 ---
    df["start_date"] = df["started_at"].dt.date
    df["start_hour"] = df["started_at"].dt.hour.astype("int8")
    df["day_of_week"] = df["started_at"].dt.day_of_week.astype("int8")
    df["is_weekend"] = df["day_of_week"] >= 5
    df["month_key"] = df["started_at"].dt.strftime("%Y%m")
    df["duration_minutes"] = df["duration_minutes"].astype("float32")

    stats["rows_kept"] += len(df)
    cols = CANONICAL_COLUMNS + [
        "duration_minutes", "start_date", "start_hour", "day_of_week", "is_weekend", "month_key",
    ]
    return df[cols].reset_index(drop=True)


def _iter_csv_members(zip_path: Path) -> Iterator[tuple[str, Any]]:
    zf = zipfile.ZipFile(zip_path)
    for name in zf.namelist():
        if name.lower().endswith(".csv"):
            with zf.open(name) as fh:
                yield name, fh
    zf.close()


def clean_month(month: str, force: bool = False) -> dict[str, Any]:
    """清洗单个月份，输出 data/processed/trips/month=YYYYMM/trips.parquet。"""
    cfg = get_config()
    raw = Path(cfg["data"]["raw_dir"]) / f"{month}-citibike-tripdata.zip"
    if not raw.exists():
        raise FileNotFoundError(f"原始文件不存在：{raw}")

    out_dir = ensure_dir(Path(cfg["data"]["processed_dir"]) / "trips" / f"month={month}")
    out_file = out_dir / "trips.parquet"
    stats_file = project_path("reports", "quality", f"{month}.json")
    if out_file.exists() and not force and stats_file.exists():
        LOG.info("[%s] 已存在清洗结果，跳过", month)
        return json.loads(stats_file.read_text(encoding="utf-8"))

    stats: Counter = Counter()
    stats["month"] = month  # type: ignore[assignment]
    writer: pq.ParquetWriter | None = None
    schema: pa.Schema | None = None
    tmp = out_file.with_suffix(".parquet.tmp")

    for member, fh in _iter_csv_members(raw):
        LOG.info("[%s] 读取成员 %s", month, member)
        stats["csv_members"] += 1
        reader = pd.read_csv(
            fh,
            dtype=str,
            chunksize=cfg["cleaning"]["chunk_size"],
            low_memory=False,
            encoding="utf-8",
            on_bad_lines="skip",
        )
        for i, chunk in enumerate(reader):
            cleaned = clean_chunk(chunk, cfg, stats)
            if cleaned.empty:
                continue
            table = pa.Table.from_pandas(cleaned, preserve_index=False)
            if writer is None:
                schema = table.schema
                writer = pq.ParquetWriter(tmp, schema, compression="snappy", use_dictionary=True)
            else:
                table = table.cast(schema)
            writer.write_table(table)
            if i % 5 == 0:
                LOG.info("  [%s] 已处理 %d 块，累计保留 %d 行", month, i + 1, stats["rows_kept"])

    if writer is not None:
        writer.close()
        tmp.replace(out_file)
    else:
        raise RuntimeError(f"[{month}] 未读到任何有效数据")

    result = {
        "month": month,
        "generated_at": now_iso(),
        "source_zip": raw.name,
        "output_file": str(out_file.relative_to(project_path())),
        "output_size_bytes": out_file.stat().st_size,
        **{k: v for k, v in stats.items() if k not in ("month",)},
    }
    result["rows_dropped"] = (
        result.get("invalid_or_missing_time", 0)
        + result.get("negative_duration_rows", 0)
        + result.get("over_max_duration_rows", 0)
        + result.get("missing_ride_id_rows", 0)
        + result.get("duplicate_within_month_rows", 0)
    )
    result["retention_rate"] = round(result["rows_kept"] / max(result["rows_read"], 1), 6)
    result["raw_row_count"] = result["rows_read"]
    ensure_dir(stats_file.parent)
    stats_file.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    LOG.info(
        "[%s] 完成：读入 %d，保留 %d（%.2f%%），耗时文件 %.1f MB",
        month, result["rows_read"], result["rows_kept"], 100 * result["retention_rate"],
        out_file.stat().st_size / 2**20,
    )
    return result


def clean_window(months: list[str] | None = None, force: bool = False) -> list[dict[str, Any]]:
    cfg = get_config()
    if months is None:
        window = json.loads(project_path("data", "source_window.json").read_text(encoding="utf-8"))
        months = window["months"]
    results = []
    for m in months:
        results.append(clean_month(m, force=force))
    # 回填原始记录数到数据来源清单
    from src.ingestion.download import load_manifest, save_manifest

    manifest = load_manifest()
    by_month = {r["month"]: r for r in results}
    for rec in manifest["files"]:
        if rec["month"] in by_month:
            rec["raw_row_count"] = by_month[rec["month"]]["rows_read"]
            rec["cleaned_row_count"] = by_month[rec["month"]]["rows_kept"]
    save_manifest(manifest)
    return results


def main() -> None:
    ap = argparse.ArgumentParser(description="清洗 Citi Bike 原始数据为 Parquet")
    ap.add_argument("--month", action="append", help="指定月份，可重复")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    results = clean_window(args.month, force=args.force)
    total_in = sum(r["rows_read"] for r in results)
    total_out = sum(r["rows_kept"] for r in results)
    print(f"完成 {len(results)} 个月：读入 {total_in:,} 行，保留 {total_out:,} 行"
          f"（{100*total_out/max(total_in,1):.2f}%）")


if __name__ == "__main__":
    main()
