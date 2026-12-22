"""查询辅助：统一 SQLite / PostgreSQL 的方言差异，返回 DataFrame。

所有分析模块只通过本模块访问数据库，避免在业务代码里散落 `strftime` / `to_char` 分支。
"""
from __future__ import annotations

from typing import Any

import pandas as pd
from sqlalchemy import text

from src.config import get_database_backend
from src.database.db import get_engine


def backend() -> str:
    return get_database_backend()


def query_df(sql: str, params: dict[str, Any] | None = None) -> pd.DataFrame:
    with get_engine().connect() as conn:
        return pd.read_sql(text(sql), conn, params=params or {})


def scalar(sql: str, params: dict[str, Any] | None = None) -> Any:
    with get_engine().connect() as conn:
        return conn.execute(text(sql), params or {}).scalar()


# --------------------------------------------------------------------------- #
# 方言表达式
# --------------------------------------------------------------------------- #
def month_expr(col: str = "started_at") -> str:
    """YYYY-MM"""
    if backend() == "sqlite":
        return f"strftime('%Y-%m', {col})"
    return f"to_char({col}, 'YYYY-MM')"


def date_expr(col: str = "started_at") -> str:
    if backend() == "sqlite":
        return f"date({col})"
    return f"CAST({col} AS DATE)"


def hour_expr(col: str = "started_at") -> str:
    if backend() == "sqlite":
        return f"CAST(strftime('%H', {col}) AS INTEGER)"
    return f"CAST(EXTRACT(HOUR FROM {col}) AS INTEGER)"


def dow_expr(col: str = "started_at") -> str:
    """周一=0 ... 周日=6"""
    if backend() == "sqlite":
        return f"((CAST(strftime('%w', {col}) AS INTEGER) + 6) % 7)"
    return f"CAST((EXTRACT(DOW FROM {col}) + 6) % 7 AS INTEGER)"


def is_weekend_expr(col: str = "started_at") -> str:
    return f"CASE WHEN {dow_expr(col)} >= 5 THEN 1 ELSE 0 END"


DOW_NAMES = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
SEASON_MAP = {
    "12": "冬季", "01": "冬季", "02": "冬季",
    "03": "春季", "04": "春季", "05": "春季",
    "06": "夏季", "07": "夏季", "08": "夏季",
    "09": "秋季", "10": "秋季", "11": "秋季",
}


def data_months() -> list[str]:
    from src.database.load import available_months

    return available_months()


def trips_count() -> int:
    try:
        return int(scalar("SELECT COUNT(*) FROM trips") or 0)
    except Exception:  # noqa: BLE001
        return 0
