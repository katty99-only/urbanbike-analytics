"""分析结果缓存：把全表扫描型分析固定成小 CSV，供网站与报告共用。

为什么需要
----------
`trips` 有 4600 万行，`GROUP BY hour` 这类查询单次要 60–90 秒。网站每打开一页都跑一遍
是不可接受的，而且报告与网站还可能因为查询时机不同而出现数字不一致。

做法
----
把每个分析的输出（都是几十行到几十万行以内的小表）落到 `reports/analysis/<name>.csv`，
并写一份 `meta.json` 记录生成时间、数据窗口、明细行数。网站与报告都读缓存；
缓存与当前数据库不一致（行数或月份数变了）时自动回退到实时计算，并标记 `stale`。

重新生成：

    python -m scripts.build_analysis_cache
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

import pandas as pd

from src.common import get_logger, now_iso
from src.config import project_path
from src.database.query import query_df, scalar

LOG = get_logger("analysis.cache", project_path("logs", "analysis.log"))

CACHE_DIR = project_path("reports", "analysis")
META_PATH = CACHE_DIR / "meta.json"

DATE_COLUMNS = {"d", "demand_date", "target_hour", "ts"}


def _specs() -> dict[str, Callable[[], pd.DataFrame]]:
    """延迟导入，避免 import 时就建立数据库连接。"""
    from src.analysis import overview, spatial, temporal, user_behavior, weather

    return {
        # --- 总体（读聚合表，本身很快，但一起缓存可以保证与报告一致） ---
        "user_share": overview.user_type_share,
        "bike_share": overview.bike_type_share,
        "monthly": overview.monthly_trend,
        "daily": overview.daily_trend,
        # --- 时间维度（扫明细，慢） ---
        "hour_profile": temporal.hour_profile,
        "weekday_profile": temporal.weekday_profile,
        "weekday_weekend": temporal.weekday_weekend_profile,
        "hour_by_daytype": temporal.hour_by_daytype,
        "peak_hours": temporal.peak_hours,
        "monthly_profile": temporal.monthly_profile,
        "season_profile": temporal.season_profile,
        "heatmap": temporal.weekday_hour_heatmap,
        # --- 用户行为（扫明细，慢） ---
        "duration_by_user": user_behavior.duration_by_user,
        "duration_histogram": user_behavior.duration_histogram,
        "hour_by_user": user_behavior.hour_by_user,
        "weekday_by_user": user_behavior.weekday_by_user,
        "daytype_by_user": user_behavior.daytype_by_user,
        "top_member_stations": lambda: user_behavior.top_stations_by_user("member", 10),
        "top_casual_stations": lambda: user_behavior.top_stations_by_user("casual", 10),
        "duration_sample": _duration_sample,
        # --- 空间（读 stations/od 聚合，较快） ---
        "top_departure": lambda: spatial.top_departure_stations(20),
        "top_arrival": lambda: spatial.top_arrival_stations(20),
        "od_matrix": spatial.od_matrix,
        "od_map": lambda: spatial.od_with_coords(200),
        "grid": spatial.borough_proxy_demand,
        # --- 天气 ---
        "weather": lambda: pd.DataFrame(),  # 占位，见下方 weather_payload()
    }


def _duration_sample(limit: int = 40_000) -> pd.DataFrame:
    """骑行时长样本，用于分布直方图。

    `ORDER BY ride_id LIMIT n` 而不是 `ORDER BY random()`：ride_id 是随机十六进制串，
    按主键前缀取 n 行等价于在全表上均匀抽样，但只走主键索引读 n 行，而不是扫 4600 万行再排序。
    """
    return query_df(
        "SELECT duration_minutes FROM trips WHERE duration_minutes <= 90 "
        "ORDER BY ride_id LIMIT :lim",
        {"lim": limit},
    )


def _db_signature() -> dict:
    """数据指纹：月份数 + 总行数。

    早期实现用 `COUNT(*) FROM trips`，在 4600 万行 SQLite 上单次约 60–120 秒；
    由于 `is_fresh()` 会在每次读缓存时调用，页面会被拖慢数分钟。
    改为读 `monthly_statistics` 的聚合值（12 行，毫秒级），对“数据是否变了”同样敏感。
    """
    row = query_df(
        "SELECT COUNT(*) AS months, COALESCE(SUM(total_trips),0) AS trips FROM monthly_statistics"
    )
    return {
        "months": int(row["months"].iloc[0]),
        "trips": int(row["trips"].iloc[0]),
    }


def load_meta() -> dict:
    if META_PATH.exists():
        try:
            return json.loads(META_PATH.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return {}
    return {}


def is_fresh(meta: dict | None = None) -> bool:
    meta = meta if meta is not None else load_meta()
    if not meta:
        return False
    try:
        now = _db_signature()
    except Exception:  # noqa: BLE001
        return False
    return meta.get("months") == now["months"] and meta.get("trips") == now["trips"]


def path_of(name: str) -> Path:
    return CACHE_DIR / f"{name}.csv"


def get(name: str, force: bool = False) -> pd.DataFrame:
    """读缓存；缓存缺失或过期时实时计算并回写。"""
    p = path_of(name)
    meta = load_meta()
    if p.exists() and not force and is_fresh(meta):
        df = pd.read_csv(p)
        for c in df.columns:
            if c in DATE_COLUMNS:
                df[c] = pd.to_datetime(df[c], errors="coerce")
        return df

    fn = _specs().get(name)
    if fn is None:
        raise KeyError(f"未注册的分析项：{name}")
    LOG.info("实时计算分析项 %s（缓存缺失或已过期）", name)
    df = fn()
    save(name, df, update_meta=False)
    return df


def _to_jsonable(obj):
    """把 date / numpy / pandas 标量递归转成可 JSON 序列化的原生类型。

    天气结果里 `date` 列是 `datetime.date`，`by_temperature` 里混有 numpy 标量，
    直接 `json.dumps` 会抛 `Object of type date is not JSON serializable`。
    """
    import datetime as _dt

    if isinstance(obj, dict):
        return {str(k): _to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_to_jsonable(v) for v in obj]
    if isinstance(obj, (pd.Timestamp, _dt.datetime, _dt.date)):
        return obj.isoformat()
    if hasattr(obj, "item") and not isinstance(obj, (str, bytes)):
        try:
            return _to_jsonable(obj.item())
        except (ValueError, AttributeError):
            return str(obj)
    return obj


def save(name: str, df: pd.DataFrame, update_meta: bool = True) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    p = path_of(name)
    df.to_csv(p, index=False, encoding="utf-8")
    if update_meta:
        meta = load_meta()
        meta.setdefault("items", {})[name] = {"rows": int(len(df)), "saved_at": now_iso()}
        META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def weather_payload(force: bool = False) -> dict | None:
    """天气与需求的关联结果（含相关系数与分箱表），缓存为 JSON。"""
    p = CACHE_DIR / "weather.json"
    meta = load_meta()
    if p.exists() and not force and is_fresh(meta):
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass
    from src.analysis import weather as weather_mod

    try:
        res = weather_mod.weather_demand_correlation()
    except Exception as exc:  # noqa: BLE001
        LOG.warning("天气分析不可用：%s", exc)
        return None
    if not res or not res.get("available"):
        LOG.warning("天气数据不可用，跳过缓存")
        return None

    payload = {
        "generated_at": now_iso(),
        "correlations": res["correlations"],
        "by_temperature": res["by_temperature"].to_dict("records"),
        "by_rain": res["by_rain"].to_dict("records"),
        "series": res["series"][
            [c for c in ("date", "trips", "temperature_c", "precipitation_mm") if c in res["series"].columns]
        ].to_dict("records"),
    }
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(_to_jsonable(payload), ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def build_all(force: bool = False) -> dict:
    """生成全部缓存。返回每项的耗时与行数。"""
    import time

    sig = _db_signature()
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    report: dict[str, dict] = {}

    for name in _specs():
        if name == "weather":
            continue
        t0 = time.time()
        p = path_of(name)
        if p.exists() and not force:
            df = pd.read_csv(p)
            report[name] = {"rows": int(len(df)), "seconds": 0.0, "status": "cached"}
            continue
        df = _specs()[name]()
        save(name, df, update_meta=False)
        report[name] = {"rows": int(len(df)), "seconds": round(time.time() - t0, 1), "status": "computed"}

    t0 = time.time()
    w = weather_payload(force=force)
    report["weather"] = {"status": "computed" if w else "unavailable", "seconds": round(time.time() - t0, 1)}

    meta = {
        "generated_at": now_iso(),
        **sig,
        "items": report,
    }
    META_PATH.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser(description="生成分析缓存")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    rep = build_all(force=args.force)
    total_rows = sum(v.get("rows", 0) for v in rep.values())
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    print(f"\n共 {len(rep)} 项，{total_rows:,} 行 -> {CACHE_DIR}")


if __name__ == "__main__":
    main()
