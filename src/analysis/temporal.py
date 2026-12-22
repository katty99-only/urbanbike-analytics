"""时间维度分析：小时、星期、工作日/周末、月度与季节、早晚高峰。"""
from __future__ import annotations

import pandas as pd

from src.database.query import DOW_NAMES, SEASON_MAP, dow_expr, hour_expr, is_weekend_expr, month_expr, query_df


def hour_profile() -> pd.DataFrame:
    """全网逐小时需求（0-23），含工作日/周末拆分与用户类型拆分。"""
    return query_df(
        f"""
        SELECT {hour_expr()} AS hour,
               COUNT(*) AS trips,
               SUM({is_weekend_expr()}) AS weekend_trips,
               SUM(1 - {is_weekend_expr()}) AS weekday_trips,
               SUM(CASE WHEN member_casual = 'member' THEN 1 ELSE 0 END) AS member_trips,
               SUM(CASE WHEN member_casual = 'casual' THEN 1 ELSE 0 END) AS casual_trips
        FROM trips
        GROUP BY 1 ORDER BY 1
        """
    )


def weekday_profile() -> pd.DataFrame:
    df = query_df(
        f"""
        SELECT {dow_expr()} AS dow, COUNT(*) AS trips
        FROM trips GROUP BY 1 ORDER BY 1
        """
    )
    df["day_name"] = df["dow"].map(lambda i: DOW_NAMES[int(i)] if 0 <= int(i) < 7 else str(i))
    return df


def weekday_weekend_profile() -> pd.DataFrame:
    df = query_df(
        f"""
        SELECT CASE WHEN {is_weekend_expr()} = 1 THEN '周末' ELSE '工作日' END AS day_type,
               COUNT(*) AS trips,
               AVG(duration_minutes) AS avg_duration
        FROM trips GROUP BY 1
        """
    )
    return df


def hour_by_daytype() -> pd.DataFrame:
    """工作日 / 周末的小时曲线，用于识别早晚高峰。"""
    df = query_df(
        f"""
        SELECT {hour_expr()} AS hour,
               CASE WHEN {is_weekend_expr()} = 1 THEN 'weekend' ELSE 'weekday' END AS day_type,
               COUNT(*) AS trips
        FROM trips GROUP BY 1, 2 ORDER BY 1
        """
    )
    return df


def monthly_profile() -> pd.DataFrame:
    return query_df(
        f"""
        SELECT {month_expr()} AS month,
               COUNT(*) AS trips,
               AVG(duration_minutes) AS avg_duration
        FROM trips GROUP BY 1 ORDER BY 1
        """
    )


def season_profile() -> pd.DataFrame:
    df = monthly_profile()
    if df.empty:
        return df
    df["season"] = df["month"].str[5:7].map(SEASON_MAP)
    return df.groupby("season", as_index=False).agg(trips=("trips", "sum"), avg_duration=("avg_duration", "mean"))


def peak_hours(top_n: int = 3) -> pd.DataFrame:
    """按工作日/周末分别给出需求最高的小时。"""
    df = hour_by_daytype()
    out = []
    for dt, grp in df.groupby("day_type"):
        top = grp.sort_values("trips", ascending=False).head(top_n)
        for _, r in top.iterrows():
            out.append({"day_type": "周末" if dt == "weekend" else "工作日",
                        "hour": int(r["hour"]), "trips": int(r["trips"])})
    return pd.DataFrame(out)


def weekday_hour_heatmap() -> pd.DataFrame:
    return query_df(
        f"""
        SELECT {dow_expr()} AS dow, {hour_expr()} AS hour, COUNT(*) AS trips
        FROM trips GROUP BY 1, 2 ORDER BY 1, 2
        """
    )


def temporal_bundle() -> dict:
    hourly = hour_profile()
    peaks = peak_hours()
    weekday = weekday_profile()
    return {
        "hourly": hourly,
        "weekday": weekday,
        "weekday_weekend": weekday_weekend_profile(),
        "hour_by_daytype": hour_by_daytype(),
        "monthly": monthly_profile(),
        "season": season_profile(),
        "peaks": peaks,
        "heatmap": weekday_hour_heatmap(),
    }
