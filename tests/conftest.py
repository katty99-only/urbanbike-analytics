"""pytest 公共夹具：使用临时 SQLite，避免污染真实数据库。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture()
def temp_db(tmp_path, monkeypatch):
    """把数据库切到临时文件，并重建所有表。"""
    db_file = tmp_path / "test.db"
    monkeypatch.setenv("URBANBIKE_DB_URL", f"sqlite:///{db_file}")

    import src.config as config
    import src.database.db as db

    config._cache = None
    db._engine = None
    engine = db.init_db(drop=True)
    yield engine

    db._engine = None
    config._cache = None
    monkeypatch.delenv("URBANBIKE_DB_URL", raising=False)


@pytest.fixture()
def sample_raw_frame() -> pd.DataFrame:
    """模拟官方原始文件（current 命名）的若干行，包含各类异常。"""
    return pd.DataFrame({
        "ride_id": ["r1", "r2", "r3", "r4", "r5", "r1"],
        "rideable_type": ["electric_bike", "classic_bike", "electric_bike", "classic_bike", "classic_bike", "electric_bike"],
        "started_at": [
            "2026-01-05 08:00:00", "2026-01-05 09:10:00", "2026-01-05 10:00:00",
            "2026-01-05 11:00:00", "2026-01-05 12:00:00", "2026-01-05 08:00:00",
        ],
        "ended_at": [
            "2026-01-05 08:20:00", "2026-01-05 09:05:00", "2026-01-05 12:30:00",
            "2026-01-05 11:10:00", "2026-01-07 12:00:00", "2026-01-05 08:20:00",
        ],
        "start_station_name": ["A", "B", "C", "D", "E", "A"],
        "start_station_id": ["s1", "s2", "s3", "s4", "s5", "s1"],
        "end_station_name": ["B", "C", "D", "E", "A", "B"],
        "end_station_id": ["s2", "s3", "s4", "s5", "s1", "s2"],
        "start_lat": [40.73, 40.74, 41.90, 40.75, 40.76, 40.73],
        "start_lng": [-73.99, -73.98, -73.97, -73.96, -73.95, -73.99],
        "end_lat": [40.74, 40.75, 40.76, 40.77, 40.78, 40.74],
        "end_lng": [-73.98, -73.97, -73.96, -73.95, -73.94, -73.98],
        "member_casual": ["member", "casual", "Subscriber", "member", "casual", "member"],
    })


@pytest.fixture()
def seeded_db(temp_db):
    """插入少量 trips 与站点聚合，供分析与报告测试使用。"""
    from sqlalchemy import insert
    from src.database.schema import daily_demand, hourly_demand, monthly_statistics, stations, trips
    from datetime import date, datetime

    rows = []
    base = datetime(2026, 1, 1, 8, 0, 0)
    for i in range(48):
        rows.append({
            "ride_id": f"r{i}", "rideable_type": "classic_bike",
            "started_at": base.replace(hour=(8 + i) % 24, day=1 + i // 24),
            "ended_at": base.replace(hour=(8 + i) % 24, day=1 + i // 24, minute=15),
            "duration_minutes": 15.0,
            "start_station_id": "s1" if i % 2 == 0 else "s2",
            "start_station_name": "站点一" if i % 2 == 0 else "站点二",
            "end_station_id": "s2" if i % 2 == 0 else "s1",
            "end_station_name": "站点二" if i % 2 == 0 else "站点一",
            "start_lat": 40.73, "start_lng": -73.99, "end_lat": 40.74, "end_lng": -73.98,
            "member_casual": "member" if i % 3 else "casual",
            "start_hour": (8 + i) % 24, "day_of_week": 0, "is_weekend": False,
            "month_key": "202601",
        })
    with temp_db.begin() as conn:
        conn.execute(insert(trips), rows)
        conn.execute(insert(stations), [
            {"station_id": "s1", "station_name": "站点一", "lat": 40.73, "lng": -73.99,
             "departures": 24, "arrivals": 24, "total_trips": 48},
            {"station_id": "s2", "station_name": "站点二", "lat": 40.74, "lng": -73.98,
             "departures": 24, "arrivals": 24, "total_trips": 48},
        ])
        conn.execute(insert(monthly_statistics), [{
            "month_key": "202601", "total_trips": 48, "active_stations": 2,
            "avg_duration_minutes": 15.0, "median_duration_minutes": 15.0,
            "member_trips": 32, "casual_trips": 16, "electric_trips": 0,
            "classic_trips": 48, "weekend_trips": 0, "weekday_trips": 48,
        }])
        hourly = []
        for i in range(48):
            hourly.append({"station_id": "s1" if i % 2 == 0 else "s2",
                           "demand_date": date(2026, 1, 1 + i // 24), "hour": (8 + i) % 24,
                           "departures": 1, "arrivals": 0})
        conn.execute(insert(hourly_demand), hourly)
        conn.execute(insert(daily_demand), [
            {"station_id": "s1", "demand_date": date(2026, 1, 1), "departures": 24, "arrivals": 24},
            {"station_id": "s2", "demand_date": date(2026, 1, 1), "departures": 24, "arrivals": 24},
        ])
    return temp_db
