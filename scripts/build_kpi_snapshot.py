"""生成 KPI 快照：reports/aggregate_summary.json。

整体中位骑行时长需要对 4600 万行排序（分钟级），不适合放在页面请求里。装载完成后跑一次
本脚本，把 KPI 固化成快照；`src/analysis/overview.overall_summary()` 会校验快照里的
月份数与骑行总量是否仍与数据库一致，一致才使用，否则自动退回实时计算。

    python -m scripts.build_kpi_snapshot
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.analysis import overview  # noqa: E402


def main() -> None:
    t0 = time.time()
    payload = overview.write_snapshot()
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    print(f"\n耗时 {time.time() - t0:.1f}s -> {overview.SNAPSHOT_PATH}")


if __name__ == "__main__":
    main()
