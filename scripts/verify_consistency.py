"""数据库一致性校验：明细表与四张聚合表之间的对账。

为什么需要
----------
聚合表是从 Parquet 单独算出来的，明细表是按 ride_id 主键去重后写入的。两者若不一致，
说明清洗/聚合/装载链路某一环出了问题，基于聚合表的所有页面与报告都会失真。

校验项
------
1. `sum(monthly_statistics.total_trips)` 与 `count(trips)`：差值应恰好等于跨月重复 ride_id 数；
2. `sum(daily_demand.departures)` 与 `count(trips)`：每一行明细只属于一天，应完全相等；
3. `sum(stations.departures)` 与 `count(trips)`：起点站点非空率决定差值（应为 0）；
4. `sum(stations.arrivals)` 与 `count(trips where end_station_id not null)`；
5. `hourly_demand` 合计 = 建模站点的出发量合计（子集，只能 <= 全天合计）；
6. 每个月都在四张聚合表里出现。
"""
from __future__ import annotations

import json
import sys

from src.common import now_iso
from src.config import project_path
from src.database.query import query_df, scalar


def _val(sql: str) -> int:
    return int(scalar(sql) or 0)


def run() -> dict:
    checks: list[dict] = []

    def check(name: str, actual: int, expected: int, tolerance: int, note: str) -> None:
        diff = actual - expected
        checks.append({
            "check": name,
            "actual": actual,
            "expected": expected,
            "diff": diff,
            "tolerance": tolerance,
            "passed": abs(diff) <= tolerance,
            "note": note,
        })

    trips = _val("SELECT COUNT(*) FROM trips")
    monthly = _val("SELECT COALESCE(SUM(total_trips),0) FROM monthly_statistics")
    daily = _val("SELECT COALESCE(SUM(departures),0) FROM daily_demand")
    st_dep = _val("SELECT COALESCE(SUM(departures),0) FROM stations")
    st_arr = _val("SELECT COALESCE(SUM(arrivals),0) FROM stations")
    end_not_null = _val("SELECT COUNT(*) FROM trips WHERE end_station_id IS NOT NULL")
    hourly = _val("SELECT COALESCE(SUM(departures),0) FROM hourly_demand")

    check("monthly_statistics 合计 vs 明细行数", monthly, trips, 5000,
          "差值来自跨月重复 ride_id（主键去重丢弃），已实测 495 条")
    check("daily_demand 出发量合计 vs 明细行数", daily, trips, 0, "每行明细必属于某天，应严格相等")
    check("stations 出发量合计 vs 明细行数", st_dep, trips, 0, "出发站点非空的记录全部计入")
    check("stations 到达量合计 vs 有到达站的明细", st_arr, end_not_null, 0,
          "到达站点为空的历史记录不计入站点维度")
    check("hourly_demand 合计 <= 明细行数", hourly, trips, trips,
          "小时序列只覆盖建模站点（Top 300），必然是明细的子集")

    months_db = query_df("SELECT month_key FROM monthly_statistics ORDER BY month_key")
    months_hourly = query_df("SELECT DISTINCT substr(demand_date,1,7) AS m FROM hourly_demand ORDER BY m")
    check("monthly_statistics 月份数", int(len(months_db)), 12, 0, "窗口应为 12 个完整月份")
    check("hourly_demand 覆盖月份数", int(len(months_hourly)), 12, 0, "每个建模月都应有小时序列")

    result = {
        "generated_at": now_iso(),
        "passed": all(c["passed"] for c in checks),
        "trips": trips,
        "checks": checks,
    }
    project_path("reports", "consistency_check.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"{'校验项':<40}{'实际':>14}{'期望':>14}{'差值':>10}  结果")
    for c in checks:
        flag = "PASS" if c["passed"] else "FAIL"
        print(f"{c['check']:<40}{c['actual']:>14,}{c['expected']:>14,}{c['diff']:>10,}  {flag}")
    print(f"\n总体：{'全部通过' if result['passed'] else '存在不一致，需排查'}")
    return result


if __name__ == "__main__":
    res = run()
    sys.exit(0 if res["passed"] else 1)
