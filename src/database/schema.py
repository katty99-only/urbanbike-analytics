"""数据库表结构（SQLAlchemy Core，兼容 PostgreSQL 与 SQLite）。

PostgreSQL 为本项目首选后端；本机未安装 PostgreSQL 时自动回退 SQLite，
两者的类型差异通过 SQLAlchemy 的通用类型吸收（见 docs/architecture.md）。
"""
from __future__ import annotations

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    UniqueConstraint,
    text,
)

metadata = MetaData()

trips = Table(
    "trips",
    metadata,
    Column("ride_id", String(64), primary_key=True),
    Column("rideable_type", String(32)),
    Column("started_at", DateTime, nullable=False),
    Column("ended_at", DateTime, nullable=False),
    Column("duration_minutes", Float),
    Column("start_station_id", String(64)),
    Column("start_station_name", String(128)),
    Column("end_station_id", String(64)),
    Column("end_station_name", String(128)),
    Column("start_lat", Float),
    Column("start_lng", Float),
    Column("end_lat", Float),
    Column("end_lng", Float),
    Column("member_casual", String(16)),
    Column("start_hour", Integer),
    Column("day_of_week", Integer),
    Column("is_weekend", Boolean),
    Column("month_key", String(6)),
    Index("ix_trips_started_at", "started_at"),
    Index("ix_trips_start_station", "start_station_id"),
    Index("ix_trips_month_key", "month_key"),
)

stations = Table(
    "stations",
    metadata,
    Column("station_id", String(64), primary_key=True),
    Column("station_name", String(128)),
    Column("lat", Float),
    Column("lng", Float),
    Column("departures", BigInteger, default=0),
    Column("arrivals", BigInteger, default=0),
    Column("total_trips", BigInteger, default=0),
    Column("first_seen", DateTime),
    Column("last_seen", DateTime),
)

hourly_demand = Table(
    "hourly_demand",
    metadata,
    Column("id", BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True),
    Column("station_id", String(64), nullable=False),
    Column("demand_date", Date, nullable=False),
    Column("hour", Integer, nullable=False),
    Column("departures", Integer, nullable=False, default=0),
    Column("arrivals", Integer, nullable=False, default=0),
    UniqueConstraint("station_id", "demand_date", "hour", name="uq_hourly_station_date_hour"),
    Index("ix_hourly_date", "demand_date"),
)

daily_demand = Table(
    "daily_demand",
    metadata,
    Column("id", BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True),
    Column("station_id", String(64), nullable=False),
    Column("demand_date", Date, nullable=False),
    Column("departures", Integer, nullable=False, default=0),
    Column("arrivals", Integer, nullable=False, default=0),
    UniqueConstraint("station_id", "demand_date", name="uq_daily_station_date"),
    Index("ix_daily_date", "demand_date"),
)

monthly_statistics = Table(
    "monthly_statistics",
    metadata,
    Column("month_key", String(6), primary_key=True),
    Column("total_trips", BigInteger),
    Column("active_stations", Integer),
    Column("avg_duration_minutes", Float),
    Column("median_duration_minutes", Float),
    Column("member_trips", BigInteger),
    Column("casual_trips", BigInteger),
    Column("electric_trips", BigInteger),
    Column("classic_trips", BigInteger),
    Column("weekend_trips", BigInteger),
    Column("weekday_trips", BigInteger),
)

model_experiments = Table(
    "model_experiments",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("model_name", String(64), nullable=False),
    Column("model_version", String(64), nullable=False),
    Column("trained_at", DateTime),
    Column("train_start", DateTime),
    Column("train_end", DateTime),
    Column("valid_start", DateTime),
    Column("valid_end", DateTime),
    Column("test_start", DateTime),
    Column("test_end", DateTime),
    Column("params", JSON),
    Column("train_metrics", JSON),
    Column("valid_metrics", JSON),
    Column("test_metrics", JSON),
    Column("feature_config", JSON),
    Column("artifact_path", String(256)),
    UniqueConstraint("model_name", "model_version", name="uq_model_version"),
)

prediction_results = Table(
    "prediction_results",
    metadata,
    Column("id", BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True),
    Column("model_version", String(64), nullable=False),
    Column("station_id", String(64), nullable=False),
    Column("target_hour", DateTime, nullable=False),
    Column("predicted", Float),
    Column("actual", Float),
    Column("split", String(16)),
    Index("ix_pred_station_hour", "station_id", "target_hour"),
    Index("ix_pred_model", "model_version"),
)

data_ingestion_logs = Table(
    "data_ingestion_logs",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("month_key", String(6)),
    Column("stage", String(32)),
    Column("rows_in", BigInteger),
    Column("rows_out", BigInteger),
    Column("status", String(16)),
    Column("message", String(512)),
    Column("created_at", DateTime, server_default=text("CURRENT_TIMESTAMP")),
)


ALL_TABLES = [
    stations, monthly_statistics, hourly_demand, daily_demand,
    trips, model_experiments, prediction_results, data_ingestion_logs,
]

CORE_ANALYTICS_TABLES = ["stations", "monthly_statistics", "hourly_demand", "daily_demand"]
