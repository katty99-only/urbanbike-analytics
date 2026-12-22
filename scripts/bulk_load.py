"""大批量装载：先摘掉二级索引，装载完成后再重建并 ANALYZE。

为什么需要它
------------
`trips` 上有 1 个主键 + 3 个二级索引。千万级数据逐行插入时，每插一行都要随机
更新 4 棵 B 树，随表体积增长，插入会从每秒几万行退化到每秒几千行。
批量装载时先把二级索引 DROP 掉、只保留主键（去重必须靠它），装载完成后一次性
CREATE INDEX 重建——索引构建是有序批量操作，比逐行维护快一个量级。

用法
----
    python -m scripts.bulk_load --month 202607 202608
    python -m scripts.bulk_load            # 装载当前全部已清洗月份
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import text  # noqa: E402

from src.common import get_logger  # noqa: E402
from src.config import project_path  # noqa: E402
from src.database.db import get_engine, init_db  # noqa: E402
from src.database.load import available_months, load_trips  # noqa: E402
from src.database.schema import trips  # noqa: E402

LOG = get_logger("database.bulk_load", project_path("logs", "database.log"))

SECONDARY_INDEXES = [
    "ix_trips_started_at",
    "ix_trips_start_station",
    "ix_trips_month_key",
]


def _index_exists(engine, name: str) -> bool:
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='index' AND name=:n"), {"n": name}
        ).first()
    return row is not None


def drop_secondary(engine) -> list[str]:
    dropped = []
    with engine.begin() as conn:
        for name in SECONDARY_INDEXES:
            if _index_exists(engine, name):
                conn.execute(text(f"DROP INDEX {name}"))
                dropped.append(name)
    return dropped


def create_secondary(engine) -> None:
    for idx in trips.indexes:
        if idx.name in SECONDARY_INDEXES:
            t0 = time.time()
            idx.create(bind=engine, checkfirst=True)
            LOG.info("重建索引 %s 用时 %.1fs", idx.name, time.time() - t0)
    with engine.begin() as conn:
        conn.execute(text("ANALYZE"))


def main() -> None:
    ap = argparse.ArgumentParser(description="大批量装载 trips（索引延后重建）")
    ap.add_argument("--month", nargs="*", default=None)
    ap.add_argument("--no-drop", action="store_true", help="不摘索引（小批量时用）")
    ap.add_argument("--keep-dropped", action="store_true",
                    help="装载后不重建索引（连续多次装载时用，最后再手动重建）")
    args = ap.parse_args()

    engine = init_db()
    months = args.month or available_months()
    LOG.info("批量装载月份：%s", months)

    dropped: list[str] = []
    if not args.no_drop:
        dropped = drop_secondary(engine)
        LOG.info("已摘除二级索引：%s", dropped)

    t0 = time.time()
    try:
        result = load_trips(months)
    finally:
        if not args.keep_dropped and (dropped or not args.no_drop):
            create_secondary(engine)

    out = {
        "months": months,
        "seconds": round(time.time() - t0, 1),
        "dropped_indexes": dropped,
        "per_month": result,
        "total_rows_inserted": sum(v["rows_inserted"] for v in result.values()),
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
