"""用户行为分析：Member vs Casual 的时长、时段、工作日/周末与站点偏好。

注意：数据中只有 member/casual 订阅类型，没有收入、职业等字段，
因此所有结论只描述“订阅用户 / 单次用户”的骑行行为差异，不做人群属性推断。
"""
from __future__ import annotations

import pandas as pd

from src.database.query import dow_expr, hour_expr, is_weekend_expr, query_df


def duration_by_user() -> pd.DataFrame:
    return query_df(
        """
        SELECT member_casual AS user_type,
               COUNT(*) AS trips,
               AVG(duration_minutes) AS avg_duration,
               MIN(duration_minutes) AS min_duration,
               MAX(duration_minutes) AS max_duration
        FROM trips
        WHERE member_casual IS NOT NULL
        GROUP BY 1
        """
    )


def duration_histogram(bins: int = 30, max_minutes: float = 60) -> pd.DataFrame:
    """骑行时长分布（截断到 max_minutes，避免长尾压扁图形）。

    聚合在 SQL 侧完成：只返回 `user_type × bucket` 的计数，不把逐条骑行拉回内存。
    （早期版本在 pandas 侧分桶，会把 4000 万行明细写成 1 GB 级 CSV，已修正。）
    """
    width = max_minutes / bins
    df = query_df(
        """
        SELECT member_casual AS user_type,
               CAST(duration_minutes / :w AS INTEGER) AS bucket,
               COUNT(*) AS trips
        FROM trips
        WHERE member_casual IS NOT NULL AND duration_minutes <= :mx
        GROUP BY 1, 2
        ORDER BY 1, 2
        """,
        {"mx": max_minutes, "w": width},
    )
    if df.empty:
        return df
    # 边界值（duration == max_minutes）可能落进第 bins 个桶，归并到最后一个桶
    df["bucket"] = df["bucket"].clip(upper=bins - 1).astype(int)
    df = df.groupby(["user_type", "bucket"], as_index=False)["trips"].sum()
    df["bin_left"] = (df["bucket"] * width).round(2)
    df["bin_right"] = ((df["bucket"] + 1) * width).round(2)
    return df.sort_values(["user_type", "bucket"]).reset_index(drop=True)


def hour_by_user() -> pd.DataFrame:
    return query_df(
        f"""
        SELECT {hour_expr()} AS hour, member_casual AS user_type, COUNT(*) AS trips
        FROM trips WHERE member_casual IS NOT NULL
        GROUP BY 1, 2 ORDER BY 1
        """
    )


def weekday_by_user() -> pd.DataFrame:
    return query_df(
        f"""
        SELECT {dow_expr()} AS dow, member_casual AS user_type, COUNT(*) AS trips
        FROM trips WHERE member_casual IS NOT NULL
        GROUP BY 1, 2 ORDER BY 1
        """
    )


def daytype_by_user() -> pd.DataFrame:
    return query_df(
        f"""
        SELECT member_casual AS user_type,
               CASE WHEN {is_weekend_expr()} = 1 THEN '周末' ELSE '工作日' END AS day_type,
               COUNT(*) AS trips,
               AVG(duration_minutes) AS avg_duration
        FROM trips WHERE member_casual IS NOT NULL
        GROUP BY 1, 2
        """
    )


def top_stations_by_user(user_type: str, limit: int = 10) -> pd.DataFrame:
    return query_df(
        """
        SELECT start_station_id AS station_id, start_station_name AS station_name,
               COUNT(*) AS trips
        FROM trips
        WHERE member_casual = :ut AND start_station_id IS NOT NULL
        GROUP BY 1, 2 ORDER BY trips DESC LIMIT :lim
        """,
        {"ut": user_type, "lim": limit},
    )


def behavior_bundle() -> dict:
    return {
        "duration": duration_by_user(),
        "hourly": hour_by_user(),
        "weekday": weekday_by_user(),
        "daytype": daytype_by_user(),
        "top_member": top_stations_by_user("member"),
        "top_casual": top_stations_by_user("casual"),
    }
