"""数据库层测试：建表、写入、唯一约束、聚合查询。"""
from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import insert, text
from sqlalchemy.exc import IntegrityError

import pandas as pd

from src.database.schema import trips


def _row(ride_id: str) -> dict:
    return {
        "ride_id": ride_id, "rideable_type": "classic_bike",
        "started_at": datetime(2026, 1, 1, 8, 0), "ended_at": datetime(2026, 1, 1, 8, 20),
        "duration_minutes": 20.0, "start_station_id": "s1", "start_station_name": "A",
        "end_station_id": "s2", "end_station_name": "B",
        "start_lat": 40.73, "start_lng": -73.99, "end_lat": 40.74, "end_lng": -73.98,
        "member_casual": "member", "start_hour": 8, "day_of_week": 3,
        "is_weekend": False, "month_key": "202601",
    }


def test_tables_created(temp_db):
    with temp_db.connect() as conn:
        names = {r[0] for r in conn.execute(text(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ))}
    for expected in ("trips", "stations", "hourly_demand", "daily_demand",
                     "monthly_statistics", "model_experiments", "prediction_results",
                     "data_ingestion_logs"):
        assert expected in names


def test_insert_and_query(temp_db):
    with temp_db.begin() as conn:
        conn.execute(insert(trips), [_row("a"), _row("b")])
        count = conn.execute(text("SELECT COUNT(*) FROM trips")).scalar_one()
        avg = conn.execute(text("SELECT AVG(duration_minutes) FROM trips")).scalar_one()
    assert count == 2
    assert avg == pytest.approx(20.0)


def test_primary_key_prevents_duplicate(temp_db):
    with temp_db.begin() as conn:
        conn.execute(insert(trips), [_row("dup")])
    with pytest.raises(IntegrityError):
        with temp_db.begin() as conn:
            conn.execute(insert(trips), [_row("dup")])


def test_seeded_aggregates(seeded_db):
    with seeded_db.connect() as conn:
        total = conn.execute(text("SELECT SUM(total_trips) FROM stations")).scalar_one()
        months = conn.execute(text("SELECT COUNT(*) FROM monthly_statistics")).scalar_one()
        hourly = conn.execute(text("SELECT COUNT(*) FROM hourly_demand")).scalar_one()
    assert total == 96
    assert months == 1
    assert hourly == 48


def _write_month_parquet(root, month: str, n_days: int = 3) -> None:
    """在临时 processed 目录写入一个最小可用的清洗后 Parquet 分区。"""
    import pyarrow as pa
    import pyarrow.parquet as pq

    rows = []
    base = pd.Timestamp(f"{month[:4]}-{month[4:]}-01")
    for d in range(n_days):
        ts = base + pd.Timedelta(days=d, hours=8)
        for k in range(3):
            rows.append({
                "ride_id": f"{month}-{d}-{k}",
                "rideable_type": "classic_bike" if k % 2 == 0 else "electric_bike",
                "started_at": ts + pd.Timedelta(minutes=5 * k),
                "ended_at": ts + pd.Timedelta(minutes=5 * k + 12),
                "duration_minutes": 12.0,
                "start_station_id": "s1" if k < 2 else "s2",
                "start_station_name": "一号站" if k < 2 else "二号站",
                "end_station_id": "s2",
                "end_station_name": "二号站",
                "start_lat": 40.73, "start_lng": -73.99,
                "end_lat": 40.74, "end_lng": -73.98,
                "member_casual": "member" if k != 1 else "casual",
                "start_date": (ts + pd.Timedelta(minutes=5 * k)).date(),
                "start_hour": 8, "day_of_week": base.day_of_week + d,
                "is_weekend": False, "month_key": month,
            })
    out = root / "trips" / f"month={month}"
    out.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pandas(pd.DataFrame(rows), preserve_index=False), out / "trips.parquet")


def test_build_aggregates_from_parquet(temp_db, tmp_path, monkeypatch):
    """端到端：清洗后的 Parquet -> 聚合表，直接调用 build_aggregates。

    这条用例是为了覆盖「真实 Parquet 列集合」这条路径：此前聚合用到了未在
    列选择中的 `ride_id`，用种子数据直插的测试无法发现该缺陷。
    """
    from src.config import get_config
    from src.database.load import build_aggregates

    processed = tmp_path / "processed"
    _write_month_parquet(processed, "202601")
    monkeypatch.setitem(get_config()["data"], "processed_dir", str(processed))

    summary = build_aggregates(["202601"], summary_path=tmp_path / "aggregate_summary.json")
    assert summary["monthly_rows"] == 1
    assert summary["daily_rows"] >= 2
    assert summary["hourly_rows"] >= 2

    with temp_db.connect() as conn:
        total = conn.execute(text("SELECT SUM(total_trips) FROM stations")).scalar_one()
        trips_cnt = conn.execute(text("SELECT COUNT(*) FROM monthly_statistics")).scalar_one()
        # 3 天 × 3 次 = 9 次骑行，出发 6 + 到达 9 计入 total_trips
        assert trips_cnt == 1
        assert total == 9 + 9
        m = conn.execute(text("SELECT total_trips FROM monthly_statistics")).scalar_one()
        assert m == 9
        # 出发站点 2 个，到达站点 1 个
        st = conn.execute(text("SELECT COUNT(*) FROM stations")).scalar_one()
        assert st == 2
