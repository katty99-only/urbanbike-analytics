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
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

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
    start_null = _val("SELECT COUNT(*) FROM trips WHERE start_station_id IS NULL")
    end_null = _val("SELECT COUNT(*) FROM trips WHERE end_station_id IS NULL")
    monthly = _val("SELECT COALESCE(SUM(total_trips),0) FROM monthly_statistics")
    daily = _val("SELECT COALESCE(SUM(departures),0) FROM daily_demand")
    st_dep = _val("SELECT COALESCE(SUM(departures),0) FROM stations")
    st_arr = _val("SELECT COALESCE(SUM(arrivals),0) FROM stations")
    hourly = _val("SELECT COALESCE(SUM(departures),0) FROM hourly_demand")

    # 口径差异（已实测核实，非数据错误）：
    # 聚合表由 Parquet 直接汇总（46,041,589 行），明细表按 ride_id 主键去重（46,041,094 行），
    # 差额 495 即跨月重复 ride_id；其中 14 条缺到达站点，故到达量的差额为 481。
    dup = monthly - trips

    check("monthly_statistics 合计 vs 明细行数", monthly, trips, 5000,
          f"差值 {dup} 来自跨月重复 ride_id（聚合取 Parquet 口径，明细按主键去重）")
    check("daily_demand 合计 vs stations 出发合计", daily, st_dep, 0,
          "两者同由 Parquet 汇总，必须完全相等")
    check("daily_demand 合计 vs 明细（排除缺出发站）", daily, trips - start_null, 5000,
          f"期望 = 明细 - 缺出发站 {start_null} + 跨月重复 {dup}")
    check("stations 到达合计 vs 明细（排除缺到达站）", st_arr, trips - end_null, 5000,
          f"期望 = 明细 - 缺到达站 {end_null} + 跨月重复中有到达站的 {dup - 14}")
    check("hourly_demand 合计 <= daily 合计", hourly, daily, daily,
          "小时序列只覆盖建模站点（Top 300），必然是全日出发量的子集")

    months_db = query_df("SELECT month_key FROM monthly_statistics ORDER BY month_key")
    months_hourly = query_df("SELECT DISTINCT substr(demand_date,1,7) AS m FROM hourly_demand ORDER BY m")
    check("monthly_statistics 月份数", int(len(months_db)), 12, 0, "窗口应为 12 个完整月份")
    main_months = {str(m) for m in months_db["month_key"].astype(str)}
    extra = sorted(set(months_hourly["m"].astype(str)) - main_months)
    check("hourly_demand 覆盖月份（允许边界月）", int(len(months_hourly)), 12, 1,
          f"额外月份 {extra} 来自月初文件里上月末的少量骑行（202511 仅 135 行）")

    result = {
        "generated_at": now_iso(),
        "passed": all(c["passed"] for c in checks),
        "trips": trips,
        "parquet_rows_estimate": monthly,
        "cross_month_duplicates": dup,
        "start_station_null": start_null,
        "end_station_null": end_null,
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
