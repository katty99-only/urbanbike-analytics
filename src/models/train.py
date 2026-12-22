"""模型训练、评估与保存。

任务：预测 `station_id + hour` 的下一个小时出发骑行量。
划分：严格按时间顺序 70% / 15% / 15%，不随机打乱。

模型：Historical Mean Baseline / Linear Regression / Random Forest / XGBoost / LightGBM
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import delete, insert

from src.common import get_logger, now_iso
from src.config import ensure_dir, get_config, project_path
from src.database.db import get_engine, init_db
from src.database.schema import model_experiments, prediction_results
from src.features.build_features import (
    build_feature_frame,
    feature_columns,
    save_feature_config,
    station_ids_for_modeling,
)

LOG = get_logger("models.train", project_path("logs", "models.log"))


# --------------------------------------------------------------------------- #
# 数据准备
# --------------------------------------------------------------------------- #
def time_split(df: pd.DataFrame, cfg: dict[str, Any]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    m = cfg["modeling"]
    df = df.sort_values("ts").reset_index(drop=True)
    n = len(df)
    n_train = int(n * m["train_ratio"])
    n_valid = int(n * m["valid_ratio"])
    train = df.iloc[:n_train]
    valid = df.iloc[n_train:n_train + n_valid]
    test = df.iloc[n_train + n_valid:]
    bounds = {
        "train": [str(train["ts"].min()), str(train["ts"].max())],
        "valid": [str(valid["ts"].min()), str(valid["ts"].max())],
        "test": [str(test["ts"].min()), str(test["ts"].max())],
    }
    return train.copy(), valid.copy(), test.copy(), bounds


def add_station_static_features(train: pd.DataFrame, *others: pd.DataFrame) -> tuple[pd.DataFrame, ...]:
    """站点静态特征只用训练期统计，避免测试期信息进入特征。"""
    stats = train.groupby("station_id")["departures"].agg(["mean", "std", "max"]).reset_index()
    stats.columns = ["station_id", "st_mean", "st_std", "st_max"]
    out = []
    for d in (train, *others):
        merged = d.merge(stats, on="station_id", how="left")
        merged["st_mean"] = merged["st_mean"].astype("float32")
        merged["st_std"] = merged["st_std"].astype("float32")
        merged["st_max"] = merged["st_max"].astype("float32")
        out.append(merged)
    return tuple(out)


def station_code(df: pd.DataFrame, mapping: dict[str, int] | None = None) -> tuple[pd.Series, dict[str, int]]:
    if mapping is None:
        mapping = {s: i for i, s in enumerate(sorted(df["station_id"].unique()))}
    return df["station_id"].map(mapping).astype("float32"), mapping


def save_lightgbm(booster, path: Path) -> None:
    """保存 LightGBM 模型。

    LightGBM 的 C++ 侧用窄字符拼接路径，遇到中文路径（本项目在 `D:\\项目制作\\...`）会报
    `Model file ... is not available for writes`。因此先写到 ASCII 临时目录，再移动到目标路径。
    """
    path = Path(path)
    if str(path).isascii():
        booster.save_model(str(path))
        return
    import os
    import shutil
    import tempfile

    tmp = Path(tempfile.gettempdir()) / f"urbanbike_lgb_{os.getpid()}.txt"
    booster.save_model(str(tmp))
    shutil.move(str(tmp), str(path))


def metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    # 需求不可能为负：先截断再做误差统计，与线上预测口径保持一致
    y_pred = np.clip(np.asarray(y_pred, dtype=float), 0, None)
    return {
        "mae": float(mean_absolute_error(y_true, y_pred)),
        "rmse": float(float(np.sqrt(mean_squared_error(y_true, y_pred)))),
        "r2": float(r2_score(y_true, y_pred)) if len(y_true) > 1 else float("nan"),
        "n": int(len(y_true)),
        "actual_mean": float(np.mean(y_true)),
    }


# --------------------------------------------------------------------------- #
# 基线
# --------------------------------------------------------------------------- #
class HistoricalMeanBaseline:
    """站点 × 星期 × 小时 的历史均值；回退到 站点均值，再回退到全局均值。"""

    def __init__(self) -> None:
        self.tables: dict[str, pd.DataFrame] = {}

    def fit(self, df: pd.DataFrame) -> "HistoricalMeanBaseline":
        self.tables["dow_hour"] = (
            df.groupby(["station_id", "dow", "hour"])["departures"].mean().rename("pred").reset_index()
        )
        self.tables["station"] = df.groupby("station_id")["departures"].mean().rename("pred_st").reset_index()
        self.tables["global"] = pd.DataFrame({"pred_g": [float(df["departures"].mean())]})
        return self

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        out = df[["station_id", "dow", "hour"]].merge(
            self.tables["dow_hour"], on=["station_id", "dow", "hour"], how="left"
        )
        out = out.merge(self.tables["station"], on="station_id", how="left")
        out["pred"] = out["pred"].fillna(out["pred_st"]).fillna(float(self.tables["global"]["pred_g"].iloc[0]))
        return out["pred"].to_numpy()


# --------------------------------------------------------------------------- #
# 训练
# --------------------------------------------------------------------------- #
def train_all(limit_rows: int | None = None, station_limit: int | None = None,
              skip_rf: bool = False, version: str | None = None) -> dict[str, Any]:
    cfg = get_config()
    init_db()
    t0 = time.time()
    version = version or datetime.now().strftime("v%Y%m%d_%H%M")

    LOG.info("构建特征表…")
    limit = station_limit or int(cfg["features"]["station_limit"])
    df = build_feature_frame(station_ids=station_ids_for_modeling(limit))
    if limit_rows:
        df = df.tail(limit_rows).reset_index(drop=True)
    feats = feature_columns(df)

    train, valid, test, bounds = time_split(df, cfg)
    train, valid, test = add_station_static_features(train, valid, test)

    # 站点编码：只在训练集上建立映射，验证/测试集未见过的站点编码为 -1
    mapping = {s: i for i, s in enumerate(sorted(train["station_id"].unique()))}
    for d in (train, valid, test):
        d["station_code"] = d["station_id"].map(mapping).fillna(-1).astype("float32")
    feats = feats + ["station_code", "st_mean", "st_std", "st_max"]

    LOG.info("样本量：train=%d valid=%d test=%d；特征 %d 个", len(train), len(valid), len(test), len(feats))

    X_train, y_train = train[feats].to_numpy(dtype="float32"), train["departures"].to_numpy(dtype="float32")
    X_valid, y_valid = valid[feats].to_numpy(dtype="float32"), valid["departures"].to_numpy(dtype="float32")
    X_test, y_test = test[feats].to_numpy(dtype="float32"), test["departures"].to_numpy(dtype="float32")

    results: dict[str, Any] = {}
    predictions: dict[str, np.ndarray] = {}
    fitted: dict[str, Any] = {}
    models_dir = ensure_dir(project_path("artifacts", "models"))

    # ---- 1. 基线 ----
    baseline = HistoricalMeanBaseline().fit(train)
    preds = {"baseline": baseline.predict(test)}
    results["baseline"] = {
        "valid": metrics(y_valid, baseline.predict(valid)),
        "test": metrics(y_test, preds["baseline"]),
        "train_seconds": 0.0,
        "params": {"type": "station x dow x hour historical mean"},
    }
    joblib.dump(baseline, models_dir / f"baseline_{version}.joblib")

    # ---- 2. 线性回归 ----
    LOG.info("训练 LinearRegression…")
    t = time.time()
    lin = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
        ("model", LinearRegression()),
    ])
    lin.fit(X_train, y_train)
    preds["linear_regression"] = lin.predict(X_test)
    results["linear_regression"] = {
        "valid": metrics(y_valid, lin.predict(X_valid)),
        "test": metrics(y_test, preds["linear_regression"]),
        "train_seconds": round(time.time() - t, 1),
        "params": {"pipeline": "median imputer + standard scaler + OLS"},
    }
    joblib.dump(lin, models_dir / f"linear_regression_{version}.joblib")
    fitted["linear_regression"] = lin

    # ---- 3. 随机森林（子采样训练，控制内存与耗时） ----
    if not skip_rf:
        LOG.info("训练 RandomForest…")
        t = time.time()
        rf_cfg = cfg["modeling"]["random_forest"]
        max_rows = min(len(train), 300_000)
        idx = np.random.default_rng(cfg["modeling"]["random_state"]).choice(len(train), max_rows, replace=False)
        rf = RandomForestRegressor(
            n_estimators=rf_cfg["n_estimators"], max_depth=rf_cfg["max_depth"],
            min_samples_leaf=rf_cfg["min_samples_leaf"], n_jobs=rf_cfg["n_jobs"],
            random_state=cfg["modeling"]["random_state"],
        )
        rf.fit(np.nan_to_num(X_train[idx], nan=-1.0), y_train[idx])
        preds["random_forest"] = rf.predict(np.nan_to_num(X_test, nan=-1.0))
        results["random_forest"] = {
            "valid": metrics(y_valid, rf.predict(np.nan_to_num(X_valid, nan=-1.0))),
            "test": metrics(y_test, preds["random_forest"]),
            "train_seconds": round(time.time() - t, 1),
            "params": {**rf_cfg, "train_rows_used": int(max_rows)},
        }
        joblib.dump({"model": rf, "nan_fill": -1.0}, models_dir / f"random_forest_{version}.joblib")
        fitted["random_forest"] = rf

    # ---- 4. XGBoost ----
    LOG.info("训练 XGBoost…")
    t = time.time()
    import xgboost as xgb

    xgb_cfg = cfg["modeling"]["xgboost"]
    xgb_model = xgb.XGBRegressor(
        n_estimators=xgb_cfg["n_estimators"], learning_rate=xgb_cfg["learning_rate"],
        max_depth=xgb_cfg["max_depth"], subsample=xgb_cfg["subsample"],
        colsample_bytree=xgb_cfg["colsample_bytree"], tree_method=xgb_cfg["tree_method"],
        random_state=cfg["modeling"]["random_state"], n_jobs=8, objective="reg:squarederror",
    )
    xgb_model.fit(X_train, y_train, eval_set=[(X_valid, y_valid)], verbose=False)
    preds["xgboost"] = xgb_model.predict(X_test)
    results["xgboost"] = {
        "valid": metrics(y_valid, xgb_model.predict(X_valid)),
        "test": metrics(y_test, preds["xgboost"]),
        "train_seconds": round(time.time() - t, 1),
        "params": xgb_cfg,
    }
    xgb_model.save_model(str(models_dir / f"xgboost_{version}.json"))
    fitted["xgboost"] = xgb_model

    # ---- 5. LightGBM ----
    LOG.info("训练 LightGBM…")
    t = time.time()
    import lightgbm as lgb

    lgb_cfg = cfg["modeling"]["lightgbm"]
    lgb_model = lgb.LGBMRegressor(
        n_estimators=lgb_cfg["n_estimators"], learning_rate=lgb_cfg["learning_rate"],
        num_leaves=lgb_cfg["num_leaves"], subsample=lgb_cfg["subsample"],
        colsample_bytree=lgb_cfg["colsample_bytree"], random_state=cfg["modeling"]["random_state"],
        n_jobs=8, verbose=-1,
    )
    lgb_model.fit(X_train, y_train, eval_set=[(X_valid, y_valid)], eval_metric="l1")
    preds["lightgbm"] = lgb_model.predict(X_test)
    results["lightgbm"] = {
        "valid": metrics(y_valid, lgb_model.predict(X_valid)),
        "test": metrics(y_test, preds["lightgbm"]),
        "train_seconds": round(time.time() - t, 1),
        "params": lgb_cfg,
    }
    save_lightgbm(lgb_model.booster_, models_dir / f"lightgbm_{version}.txt")
    fitted["lightgbm"] = lgb_model
    # ---- 模型对比表 ----
    rows = []
    for name, res in results.items():
        rows.append({
            "model": name,
            "valid_mae": res["valid"]["mae"], "valid_rmse": res["valid"]["rmse"], "valid_r2": res["valid"]["r2"],
            "test_mae": res["test"]["mae"], "test_rmse": res["test"]["rmse"], "test_r2": res["test"]["r2"],
            "train_seconds": res["train_seconds"],
        })
    comparison = pd.DataFrame(rows).sort_values("test_mae")
    comparison.to_csv(project_path("reports", "model_comparison.csv"), index=False)

    best = comparison.iloc[0]["model"]
    LOG.info("最佳模型：%s (test MAE=%.4f)", best, comparison.iloc[0]["test_mae"])

    # ---- 特征重要性 ----
    imp_all = feature_importances(feats, fitted)
    if not imp_all.empty:
        imp_all.to_csv(project_path("artifacts", "feature_importance_all.csv"), index=False)
        best_imp = (
            imp_all[imp_all["model"] == best]
            .sort_values("importance", ascending=False)
            .reset_index(drop=True)
        )
        if best_imp.empty:  # 最佳模型不提供重要性时退化为树模型中最强的一个
            best_imp = (
                imp_all.sort_values("importance", ascending=False)
                .groupby("feature", as_index=False)["importance"].max()
                .sort_values("importance", ascending=False)
                .reset_index(drop=True)
            )
        best_imp.to_csv(project_path("artifacts", "feature_importance.csv"), index=False)
        LOG.info("特征重要性已导出：%d 个特征（模型 %s）", len(best_imp), best)

    # ---- 分群误差 ----
    seg = segment_errors(test, preds, best)
    seg.to_csv(project_path("reports", "model_error_segments.csv"), index=False)

    # ---- 模型元信息 + 落库 ----
    feature_config_path = save_feature_config(df)
    meta = {
        "version": version,
        "created_at": now_iso(),
        "best_model": best,
        "target": "departures at station_id + hour",
        "features": feats,
        "feature_config_path": str(feature_config_path.relative_to(project_path())),
        "time_bounds": bounds,
        "rows": {"train": len(train), "valid": len(valid), "test": len(test)},
        "station_limit": station_limit or int(cfg["features"]["station_limit"]),
        "results": results,
        "best_comparison": comparison.to_dict("records"),
        "runtime_seconds": round(time.time() - t0, 1),
    }
    meta_path = project_path("artifacts", "models", "metadata.json")
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    _persist_experiments(meta, bounds)
    _persist_predictions(version, test, preds)

    LOG.info("训练完成，用时 %.0fs，最佳模型=%s", time.time() - t0, best)
    return meta


def segment_errors(test: pd.DataFrame, preds: dict[str, np.ndarray], best: str) -> pd.DataFrame:
    """按 站点/时段/工作日-周末 拆分的误差，避免只看整体指标。"""
    df = test[["station_id", "ts", "hour", "dow", "is_weekend", "departures"]].copy()
    df["pred"] = np.clip(preds[best], 0, None)
    df["abs_err"] = (df["pred"] - df["departures"]).abs()
    df["sq_err"] = (df["pred"] - df["departures"]) ** 2

    rows = []
    by_station = df.groupby("station_id").agg(
        n=("departures", "size"), mae=("abs_err", "mean"),
        rmse=("sq_err", lambda s: float(np.sqrt(s.mean()))),
        actual_mean=("departures", "mean"),
    ).reset_index()
    by_station["segment_type"] = "station"
    by_station["segment"] = by_station["station_id"]
    rows.append(by_station)

    df["hour_bucket"] = pd.cut(df["hour"], bins=[-1, 5, 9, 12, 16, 19, 23],
                               labels=["0-5", "6-9", "10-12", "13-16", "17-19", "20-23"])
    by_hour = df.groupby("hour_bucket", observed=True).agg(
        n=("departures", "size"), mae=("abs_err", "mean"),
        rmse=("sq_err", lambda s: float(np.sqrt(s.mean()))),
        actual_mean=("departures", "mean"),
    ).reset_index()
    by_hour["segment_type"] = "hour_bucket"
    by_hour["segment"] = by_hour["hour_bucket"].astype(str)
    rows.append(by_hour[["segment_type", "segment", "n", "mae", "rmse", "actual_mean"]])

    by_type = df.assign(day_type=np.where(df["is_weekend"], "weekend", "weekday")).groupby("day_type").agg(
        n=("departures", "size"), mae=("abs_err", "mean"),
        rmse=("sq_err", lambda s: float(np.sqrt(s.mean()))),
        actual_mean=("departures", "mean"),
    ).reset_index()
    by_type["segment_type"] = "day_type"
    by_type["segment"] = by_type["day_type"]
    rows.append(by_type[["segment_type", "segment", "n", "mae", "rmse", "actual_mean"]])

    out = pd.concat([r[["segment_type", "segment", "n", "mae", "rmse", "actual_mean"]] for r in rows],
                    ignore_index=True)
    return out


def _persist_experiments(meta: dict[str, Any], bounds: dict[str, list[str]]) -> None:
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(delete(model_experiments).where(model_experiments.c.model_version == meta["version"]))
        for name, res in meta["results"].items():
            conn.execute(insert(model_experiments).values(
                model_name=name,
                model_version=meta["version"],
                trained_at=datetime.fromisoformat(meta["created_at"]),
                train_start=pd.Timestamp(bounds["train"][0]).to_pydatetime(),
                train_end=pd.Timestamp(bounds["train"][1]).to_pydatetime(),
                valid_start=pd.Timestamp(bounds["valid"][0]).to_pydatetime(),
                valid_end=pd.Timestamp(bounds["valid"][1]).to_pydatetime(),
                test_start=pd.Timestamp(bounds["test"][0]).to_pydatetime(),
                test_end=pd.Timestamp(bounds["test"][1]).to_pydatetime(),
                params=res["params"],
                train_metrics={"seconds": res["train_seconds"]},
                valid_metrics=res["valid"],
                test_metrics=res["test"],
                feature_config={
                    "features": meta["features"],
                    "station_limit": meta["station_limit"],
                    "feature_config_path": meta["feature_config_path"],
                },
                artifact_path=f"artifacts/models/{name}_{meta['version']}.joblib",
            ))


def feature_importances(feats: list[str], fitted: dict[str, Any]) -> pd.DataFrame:
    """汇集各模型的归一化特征重要性（线性模型用标准化系数绝对值）。

    返回长表：model / feature / importance。只有特征数与特征名数量一致的模型才纳入，
    避免给出对不上号的重要性排序。
    """
    rows: list[dict[str, Any]] = []
    for name, est in fitted.items():
        model = est.get("model") if isinstance(est, dict) else est
        imp = None
        if hasattr(model, "feature_importances_"):
            imp = np.asarray(model.feature_importances_, dtype=float)
        elif hasattr(model, "coef_"):
            imp = np.abs(np.ravel(np.asarray(model.coef_, dtype=float)))
        if imp is None or imp.size != len(feats):
            continue
        total = float(imp.sum())
        norm = imp / total if total > 0 else np.zeros_like(imp)
        for f, v in zip(feats, norm):
            rows.append({"model": name, "feature": f, "importance": float(v)})
    return pd.DataFrame(rows, columns=["model", "feature", "importance"])


def _persist_predictions(version: str, test: pd.DataFrame, preds: dict[str, np.ndarray],
                         max_rows_per_model: int = 120_000) -> None:
    """把测试集预测写入 prediction_results，供网站预测页读取。

    完整预测同时落盘为 artifacts/predictions_{version}.parquet；
    数据库只保留抽样后的子集，控制 SQLite 体积。
    """
    engine = get_engine()
    full = test[["station_id", "ts", "departures"]].copy()
    for name, p in preds.items():
        full[f"pred_{name}"] = np.clip(p, 0, None)
    full.to_parquet(project_path("artifacts", f"predictions_{version}.parquet"), index=False)

    with engine.begin() as conn:
        conn.execute(delete(prediction_results).where(prediction_results.c.model_version == version))
        for name, p in preds.items():
            df = test[["station_id", "ts", "departures"]].copy()
            df["pred"] = np.clip(p, 0, None)
            if len(df) > max_rows_per_model:
                df = df.sample(max_rows_per_model, random_state=42)
            rows = [
                {
                    "model_version": version,
                    "station_id": str(sid),
                    "target_hour": pd.Timestamp(ts).to_pydatetime(),
                    "predicted": float(pr),
                    "actual": float(ac),
                    "split": "test",
                }
                for sid, ts, ac, pr in zip(df["station_id"], df["ts"], df["departures"], df["pred"])
            ]
            conn.execute(prediction_results.insert(), rows)
            LOG.info("  预测结果写入：%s %d 行", name, len(rows))


def main() -> None:
    ap = argparse.ArgumentParser(description="训练需求预测模型")
    ap.add_argument("--station-limit", type=int, default=None)
    ap.add_argument("--limit-rows", type=int, default=None, help="仅用于快速验证")
    ap.add_argument("--skip-rf", action="store_true")
    args = ap.parse_args()
    meta = train_all(limit_rows=args.limit_rows, station_limit=args.station_limit, skip_rf=args.skip_rf)
    print(json.dumps({k: meta[k] for k in ("version", "best_model", "rows", "runtime_seconds")},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
