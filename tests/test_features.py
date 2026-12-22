"""特征工程测试：网格补全、滞后正确性、无未来信息泄漏。"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.features.build_features import (
    add_calendar_features,
    add_lag_features,
    feature_columns,
    load_hourly_series,
)


def test_dense_hourly_grid(seeded_db):
    df = load_hourly_series(["s1", "s2"])
    assert set(df["station_id"].unique()) == {"s1", "s2"}
    hours = df["ts"].nunique()
    # 每个站点都补齐到同一套完整小时网格
    assert len(df) == hours * 2
    assert df.groupby("station_id")["ts"].nunique().nunique() == 1
    assert (df["departures"] == 0).any()  # 缺失小时被补 0


def test_calendar_features():
    df = pd.DataFrame({"ts": pd.to_datetime(["2026-01-03 08:00", "2026-01-05 08:00"])})
    out = add_calendar_features(df)
    # 2026-01-03 为周六（dow=5, weekend），2026-01-05 为周一（dow=0, 工作日）
    assert out.loc[0, "dow"] == 5
    assert out.loc[0, "is_weekend"] == 1
    assert out.loc[1, "dow"] == 0
    assert out.loc[1, "is_weekend"] == 0


def test_lag_features_use_only_past():
    ts = pd.date_range("2026-01-01", periods=200, freq="h")
    df = pd.DataFrame({"station_id": "s1", "ts": ts, "departures": np.arange(200, dtype="float32")})
    df = add_calendar_features(df)
    out = add_lag_features(df, lags=[1, 24], windows=[3])

    # lag_1[t] 必须等于 departures[t-1]
    valid = out.iloc[1:]
    assert np.allclose(valid["lag_1"].to_numpy(), valid["departures"].to_numpy() - 1)
    # 第一行没有历史，滞后为空
    assert pd.isna(out.iloc[0]["lag_1"])

    # 泄漏检查：只改最后一行目标值，之前的特征不得变化
    before = out.iloc[:-1][["lag_1", "lag_24", "roll_mean_3"]].copy()
    mutated = df.copy()
    mutated.loc[mutated.index[-1], "departures"] = 9999
    after = add_lag_features(mutated, lags=[1, 24], windows=[3]).iloc[:-1][["lag_1", "lag_24", "roll_mean_3"]]
    pd.testing.assert_frame_equal(before.reset_index(drop=True), after.reset_index(drop=True))


def test_feature_columns_include_calendar_and_lags():
    ts = pd.date_range("2026-01-01", periods=48, freq="h")
    df = pd.DataFrame({"station_id": "s1", "ts": ts, "departures": 1.0})
    out = add_calendar_features(df)
    out = add_lag_features(out, lags=[1], windows=[3])
    cols = feature_columns(out)
    assert "hour" in cols and "is_weekend" in cols and "lag_1" in cols
