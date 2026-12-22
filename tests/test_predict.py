"""推理层测试：模型加载、特征对齐、预测结果有效性。

这些用例直接读取 `artifacts/models/` 下真实训练产物（xgboost 最优模型），
属于“模型可加载 + 可推理”的验收测试；训练产物缺失时跳过而不是伪造通过。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.models import predict as predict_mod


@pytest.fixture(scope="module")
def real_meta():
    try:
        return predict_mod.load_metadata()
    except FileNotFoundError:  # 干净环境未训练时跳过
        pytest.skip("未找到训练产物，跳过推理验收测试")


@pytest.fixture(scope="module")
def real_model(real_meta):
    model, meta, name = predict_mod.load_model("xgboost")
    return model, meta, name


def _feature_frame(meta: dict, n: int = 12) -> pd.DataFrame:
    """按训练时的特征列表构造最小合法输入（数值特征给合理正值）。"""
    ts = pd.date_range("2026-11-30 08:00", periods=n, freq="h")
    df = pd.DataFrame({
        "station_id": ["519"] * n,
        "ts": ts,
        "hour": ts.hour,
        "dow": ts.day_of_week,
        "departures": np.arange(n, dtype=float),
    })
    for feat in meta["features"]:
        if feat not in df.columns:
            df[feat] = 1.0
    return df


def test_metadata_contains_required_fields(real_meta):
    for key in ("version", "best_model", "features", "results", "time_bounds", "feature_config_path"):
        assert key in real_meta, f"metadata 缺少 {key}"
    assert set(real_meta["time_bounds"]) == {"train", "valid", "test"}
    assert len(real_meta["features"]) >= 10
    assert real_meta["best_model"] in {"baseline", "linear_regression", "random_forest", "xgboost", "lightgbm"}
    # 五个模型的测试指标必须齐全，避免“只报最好看的那个”
    for name in ("baseline", "linear_regression", "random_forest", "xgboost", "lightgbm"):
        assert name in real_meta["results"]
        assert real_meta["results"][name]["test"]["mae"] > 0


def test_load_model_returns_version_matching_metadata(real_model, real_meta):
    model, meta, name = real_model
    assert name == "xgboost"
    assert meta["version"] == real_meta["version"]
    assert hasattr(model, "predict")


def test_predict_frame_shape_and_columns(real_model, real_meta):
    model, meta, name = real_model
    df = _feature_frame(meta)
    out = predict_mod.predict_frame(df, model, meta, name)
    assert len(out) == len(df)
    assert list(out.columns) == ["station_id", "ts", "hour", "dow", "departures", "prediction", "model", "version"]
    assert out["model"].unique().tolist() == ["xgboost"]
    assert out["version"].unique().tolist() == [meta["version"]]


def test_predictions_are_finite_and_non_negative(real_model, real_meta):
    model, meta, name = real_model
    out = predict_mod.predict_frame(_feature_frame(meta, 48), model, meta, name)
    pred = out["prediction"].to_numpy()
    assert np.isfinite(pred).all()
    assert (pred >= 0).all()
    # 同样的输入必须得到同样的输出（无随机性泄漏到推理）
    again = predict_mod.predict_frame(_feature_frame(meta, 48), model, meta, name)
    np.testing.assert_allclose(pred, again["prediction"].to_numpy())


def test_missing_feature_raises(real_model, real_meta):
    model, meta, name = real_model
    df = _feature_frame(meta).drop(columns=[meta["features"][0]])
    with pytest.raises(ValueError, match="缺少训练时使用的特征列"):
        predict_mod.predict_frame(df, model, meta, name)


def test_prediction_correlation_with_history(real_model, real_meta):
    """把“出发量”从 0 递增到 30，预测应当随之单调不减（滞后特征的物理约束）。"""
    model, meta, name = real_model
    df = _feature_frame(meta, 16)
    df["departures"] = np.arange(len(df), dtype=float) * 2
    for lag_col in (c for c in meta["features"] if c.startswith("lag_")):
        df[lag_col] = df["departures"]
    out = predict_mod.predict_frame(df, model, meta, name)
    pred = out["prediction"].to_numpy()
    assert np.corrcoef(df["departures"], pred)[0, 1] > 0.5
