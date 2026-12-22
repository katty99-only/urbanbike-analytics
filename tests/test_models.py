"""模型层测试：基线、指标、时间切分、站点静态特征。"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.config import get_config
from src.models.train import (
    HistoricalMeanBaseline,
    add_station_static_features,
    metrics,
    time_split,
)


def _frame(n_hours: int = 240) -> pd.DataFrame:
    ts = pd.date_range("2026-01-01", periods=n_hours, freq="h")
    rows = []
    for sid, base in (("s1", 3), ("s2", 7)):
        for t in ts:
            rows.append({"station_id": sid, "ts": t, "departures": float(base + (t.hour == 8))})
    df = pd.DataFrame(rows)
    df["dow"] = df["ts"].dt.day_of_week
    df["hour"] = df["ts"].dt.hour
    df["is_weekend"] = (df["dow"] >= 5).astype(int)
    return df


def test_time_split_is_chronological():
    df = _frame()
    train, valid, test, bounds = time_split(df, get_config())
    assert train["ts"].max() < valid["ts"].min()
    assert valid["ts"].max() < test["ts"].min()
    assert len(train) + len(valid) + len(test) == len(df)
    # 切分比例接近配置
    assert 0.65 < len(train) / len(df) < 0.75


def test_baseline_learns_station_level_mean():
    df = _frame()
    baseline = HistoricalMeanBaseline().fit(df)
    preds = baseline.predict(df)
    s1 = preds[df["station_id"].to_numpy() == "s1"]
    s2 = preds[df["station_id"].to_numpy() == "s2"]
    assert s1.mean() == np.float32(3.0) or abs(s1.mean() - 3.0) < 0.1
    assert abs(s2.mean() - 7.0) < 0.1


def test_metrics_values():
    y = np.array([0.0, 1.0, 2.0, 3.0])
    p = np.array([0.5, 1.0, 1.5, 4.0])
    m = metrics(y, p)
    assert m["mae"] > 0
    assert m["n"] == 4
    # 负预测会被截断到 0
    m2 = metrics(np.array([0.0]), np.array([-3.0]))
    assert m2["mae"] == 0.0


def test_station_static_features_from_train_only():
    df = _frame()
    train, valid, _test, _ = time_split(df, get_config())
    tr, va = add_station_static_features(train, valid)
    # 静态特征来自训练集：验证集里的 st_mean 必须与训练集一致
    st = tr.groupby("station_id")["st_mean"].first()
    va_means = va.groupby("station_id")["st_mean"].first()
    for sid in va_means.index:
        assert abs(float(va_means[sid]) - float(st[sid])) < 1e-6
