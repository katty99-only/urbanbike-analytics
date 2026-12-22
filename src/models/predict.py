"""模型加载与重新预测。

`train.py` 负责训练与落盘，本模块负责把落盘的模型重新加载，并对指定站点/时段做预测，
用于：

* 网站“需求预测”页读取真实模型（不再依赖预存结果）；
* 复现实验（同一版本模型 + 同一特征配置 → 同一结果）；
* 新增时段的批量预测（例如运营方想知道明天各站点的小时需求）。

模型产物约定（`artifacts/models/`）
----------------------------------
* `metadata.json`   版本、特征列表、时间划分、指标；
* `feature_config.json`（在 `artifacts/` 下）滞后与滚动窗口配置；
* `<model>_<version>.joblib` / `.json` / `.txt`  各算法原生格式。

用法
----
    python -m src.models.predict --station 519 --date 2026-11-30
    python -m src.models.predict --model lightgbm --rows 48
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from src.common import get_logger, now_iso
from src.config import get_config, project_path
from src.features.build_features import build_feature_frame

LOG = get_logger("models.predict", project_path("logs", "models.log"))

MODELS_DIR = project_path("artifacts", "models")
META_PATH = MODELS_DIR / "metadata.json"


def _ascii_side_path(path: Path) -> str:
    """LightGBM 的 C++ 接口不支持非 ASCII 路径：先复制到临时目录再加载。"""
    path = Path(path)
    if str(path).isascii():
        return str(path)
    import shutil
    import tempfile

    tmp = Path(tempfile.gettempdir()) / f"urbanbike_load_{path.name}"
    shutil.copyfile(path, tmp)
    return str(tmp)


def load_metadata() -> dict[str, Any]:
    if not META_PATH.exists():
        raise FileNotFoundError("未找到 artifacts/models/metadata.json，请先运行 python run.py train")
    return json.loads(META_PATH.read_text(encoding="utf-8"))


def resolve_version() -> str:
    return load_metadata()["version"]


def load_model(model_name: str | None = None, version: str | None = None):
    """加载指定模型，返回 (model, meta, model_name)。

    树模型的原始文件（xgb json / lgb txt）也支持加载，但 joblib 是默认路径：
    它保存的是完整 sklearn 流水线（含缺失值填补与标准化），推理时不必重复实现。
    """
    meta = load_metadata()
    version = version or meta["version"]
    model_name = model_name or meta["best_model"]

    path = MODELS_DIR / f"{model_name}_{version}.joblib"
    if path.exists():
        obj = joblib.load(path)
        # 随机森林保存时带了一个 nan_fill 包装：训练时缺失值被填成 -1，推理必须保持一致
        if isinstance(obj, dict) and "model" in obj:
            model = obj["model"]
            model._nan_fill_value = float(obj.get("nan_fill", -1.0))
            return model, meta, model_name
        return obj, meta, model_name

    if model_name == "xgboost":
        import xgboost as xgb

        booster = xgb.XGBRegressor()
        booster.load_model(str(MODELS_DIR / f"xgboost_{version}.json"))
        return booster, meta, model_name
    if model_name == "lightgbm":
        import lightgbm as lgb

        return lgb.Booster(model_file=_ascii_side_path(MODELS_DIR / f"lightgbm_{version}.txt")), meta, model_name
    raise FileNotFoundError(f"找不到模型文件：{path}")


def predict_frame(df: pd.DataFrame, model=None, meta: dict | None = None,
                  model_name: str | None = None) -> pd.DataFrame:
    """对已构建好特征的 DataFrame 做预测，返回带 `prediction` 列的结果。

    特征列与顺序严格取训练时记录的 `features`，缺列直接报错（避免静默错位）。
    """
    meta = meta or load_metadata()
    if model is None:
        model, meta, model_name = load_model(model_name)
    feats = meta["features"]
    missing = [c for c in feats if c not in df.columns]
    if missing:
        raise ValueError(f"缺少训练时使用的特征列：{missing}")

    X = df[feats].to_numpy(dtype="float32")
    fill = getattr(model, "_nan_fill_value", None)
    if fill is not None:  # 随机森林不接受 NaN，训练时用固定值填充，推理保持一致
        X = np.nan_to_num(X, nan=fill)
    pred = model.predict(X)

    out = df[["station_id", "ts", "hour", "dow", "departures"]].copy() if "departures" in df.columns \
        else df[["station_id", "ts", "hour", "dow"]].copy()
    out["prediction"] = np.clip(np.asarray(pred, dtype=float), 0, None)
    out["model"] = model_name or meta["best_model"]
    out["version"] = meta["version"]
    return out


def predict_range(stations: list[str] | None = None, start: str | None = None,
                  end: str | None = None, model_name: str | None = None) -> pd.DataFrame:
    """按站点与时间范围重建特征并预测（用于“未来一小时”类运营场景）。"""
    df = build_feature_frame(station_ids=stations, start=start, end=end)
    model, meta, name = load_model(model_name)
    out = predict_frame(df, model, meta, name)
    LOG.info("预测完成：%d 行，模型 %s，版本 %s", len(out), name, meta["version"])
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="加载已保存模型并重新预测")
    ap.add_argument("--model", default=None, help="模型名，默认取 metadata 中的最佳模型")
    ap.add_argument("--station", nargs="*", default=None, help="站点 ID，默认全部建模站点")
    ap.add_argument("--start", default=None, help="起始日期 YYYY-MM-DD")
    ap.add_argument("--end", default=None, help="结束日期 YYYY-MM-DD")
    ap.add_argument("--rows", type=int, default=20, help="打印前 N 行")
    ap.add_argument("--out", default=None, help="保存 CSV 的路径")
    args = ap.parse_args()

    cfg = get_config()
    res = predict_range(args.station, args.start, args.end, args.model)
    print(f"生成时间 {now_iso()}｜模型 {res['model'].iloc[0]}｜版本 {res['version'].iloc[0]}")
    print(res.head(args.rows).to_string(index=False))

    if args.out:
        path = Path(args.out)
        res.to_csv(path, index=False, encoding="utf-8-sig")
        print(f"已保存：{path}")
    else:
        # 默认落到 artifacts，便于与报告一起归档
        out = project_path("artifacts", f"prediction_{cfg['modeling'].get('version', 'latest')}.csv")
        res.to_csv(out, index=False, encoding="utf-8-sig")
        print(f"已保存：{out}")


if __name__ == "__main__":
    main()
