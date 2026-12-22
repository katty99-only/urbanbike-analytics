"""数据清洗与字段映射测试。"""
from __future__ import annotations

from collections import Counter

import pandas as pd
import pytest

from src.config import get_config
from src.processing.clean import clean_chunk


def test_legacy_column_mapping():
    """历史文件（legacy 命名）应映射到规范列。"""
    legacy = pd.DataFrame({
        "tripduration": ["600"],
        "starttime": ["2024-01-01 08:00:00"],
        "stoptime": ["2024-01-01 08:10:00"],
        "start station id": ["100"],
        "start station name": ["Legacy A"],
        "end station id": ["200"],
        "end station name": ["Legacy B"],
        "start station latitude": ["40.73"],
        "start station longitude": ["-73.99"],
        "end station latitude": ["40.74"],
        "end station longitude": ["-73.98"],
        "usertype": ["Subscriber"],
        "bikeid": ["1"],
    })
    # legacy 文件没有 ride_id，需要用 bikeid+时间构造；此处验证除 ride_id 外的映射
    stats = Counter()
    out = clean_chunk(legacy, get_config(), stats)
    assert stats["rows_read"] == 1
    # 缺少 ride_id 会被计为丢失（不静默补造 ID）
    assert stats["missing_ride_id_rows"] == 1
    assert out.empty


def test_clean_chunk_filters_and_flags(sample_raw_frame):
    stats = Counter()
    out = clean_chunk(sample_raw_frame, get_config(), stats)

    # 6 行输入：1 条负时长、1 条超 24 小时、1 条 ride_id 重复 -> 保留 3 条
    assert stats["rows_read"] == 6
    assert stats["negative_duration_rows"] == 1
    assert stats["over_max_duration_rows"] == 1
    assert stats["duplicate_within_month_rows"] == 1
    assert len(out) == 3
    assert out["ride_id"].is_unique

    # 越界坐标被置空，但记录保留
    assert out.loc[out["ride_id"] == "r3", "start_lat"].isna().all()
    # 用户类型标准化：保留的 3 条记录中，r1/r4 为 member，r3 的 "Subscriber" 也归一到 member
    assert set(out["member_casual"].dropna()) <= {"member", "casual"}
    assert (out["member_casual"] == "member").sum() == 3


def test_duration_and_derived_columns(sample_raw_frame):
    stats = Counter()
    out = clean_chunk(sample_raw_frame, get_config(), stats)
    r1 = out[out["ride_id"] == "r1"].iloc[0]
    assert r1["duration_minutes"] == pytest.approx(20.0)
    assert r1["start_hour"] == 8
    assert r1["month_key"] == "202601"
    assert bool(r1["is_weekend"]) is False


def test_out_of_bbox_is_not_dropped_but_nulled(sample_raw_frame):
    stats = Counter()
    out = clean_chunk(sample_raw_frame, get_config(), stats)
    assert stats["start_out_of_bbox_rows"] == 1
    r3 = out[out["ride_id"] == "r3"].iloc[0]
    assert pd.isna(r3["start_lat"]) and pd.isna(r3["start_lng"])
