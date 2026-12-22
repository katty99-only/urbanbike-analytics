"""空间分析：热门站点、站点分布、OD 流向、地理热点。

坐标处理原则：数据库中 start_lat/lng 已按 NYC bbox 过滤，缺失或越界坐标为空，
地图渲染时显式剔除，绝不把无效坐标当作真实位置绘制。
"""
from __future__ import annotations

import pandas as pd

from src.database.query import query_df


def top_departure_stations(limit: int = 20) -> pd.DataFrame:
    return query_df(
        """
        SELECT start_station_id AS station_id, start_station_name AS station_name,
               COUNT(*) AS departures
        FROM trips
        WHERE start_station_id IS NOT NULL
        GROUP BY 1, 2 ORDER BY departures DESC LIMIT :lim
        """,
        {"lim": limit},
    )


def top_arrival_stations(limit: int = 20) -> pd.DataFrame:
    return query_df(
        """
        SELECT end_station_id AS station_id, end_station_name AS station_name,
               COUNT(*) AS arrivals
        FROM trips
        WHERE end_station_id IS NOT NULL
        GROUP BY 1, 2 ORDER BY arrivals DESC LIMIT :lim
        """,
        {"lim": limit},
    )


def station_table(limit: int = 5000) -> pd.DataFrame:
    return query_df(
        """
        SELECT station_id, station_name, lat, lng, departures, arrivals, total_trips
        FROM stations
        WHERE lat IS NOT NULL AND lng IS NOT NULL
        ORDER BY total_trips DESC LIMIT :lim
        """,
        {"lim": limit},
    )


def od_matrix(limit_od: int = 500, min_trips: int = 30) -> pd.DataFrame:
    """OD 流向 Top N。"""
    return query_df(
        """
        SELECT start_station_id AS origin_id, end_station_id AS dest_id, COUNT(*) AS trips
        FROM trips
        WHERE start_station_id IS NOT NULL AND end_station_id IS NOT NULL
          AND start_station_id <> end_station_id
        GROUP BY 1, 2
        HAVING COUNT(*) >= :min_trips
        ORDER BY trips DESC LIMIT :lim
        """,
        {"lim": limit_od, "min_trips": min_trips},
    )


def od_with_coords(limit_od: int = 200) -> pd.DataFrame:
    """带起终点坐标的 OD 数据，供地图箭头绘制。"""
    return query_df(
        """
        SELECT t.start_station_id AS origin_id, t.end_station_id AS dest_id,
               COUNT(*) AS trips,
               MAX(s1.lat) AS o_lat, MAX(s1.lng) AS o_lng,
               MAX(s2.lat) AS d_lat, MAX(s2.lng) AS d_lng
        FROM trips t
        JOIN stations s1 ON s1.station_id = t.start_station_id
        JOIN stations s2 ON s2.station_id = t.end_station_id
        WHERE s1.lat IS NOT NULL AND s2.lat IS NOT NULL
          AND t.start_station_id <> t.end_station_id
        GROUP BY 1, 2
        ORDER BY trips DESC LIMIT :lim
        """,
        {"lim": limit_od},
    )


def borough_proxy_demand() -> pd.DataFrame:
    """用经纬度分箱近似“区域”，避免引入外部行政边界数据造成失真。

    分箱规则：以 0.02° 网格聚合出发量，仅用于观察热点聚集，不作为行政区统计。
    """
    return query_df(
        """
        SELECT ROUND(start_lat, 2) AS lat_bin, ROUND(start_lng, 2) AS lng_bin, COUNT(*) AS departures
        FROM trips
        WHERE start_lat IS NOT NULL AND start_lng IS NOT NULL
        GROUP BY 1, 2 ORDER BY departures DESC LIMIT 200
        """
    )


def hourly_station_demand(limit: int = 10) -> pd.DataFrame:
    return query_df(
        """
        SELECT station_id, demand_date, hour, departures
        FROM hourly_demand
        WHERE station_id IN (
            SELECT station_id FROM stations ORDER BY departures DESC LIMIT :lim
        )
        ORDER BY station_id, demand_date, hour
        """,
        {"lim": limit},
    )


def spatial_bundle() -> dict:
    return {
        "top_departures": top_departure_stations(),
        "top_arrivals": top_arrival_stations(),
        "stations": station_table(),
        "od": od_matrix(),
        "od_map": od_with_coords(),
        "grid": borough_proxy_demand(),
    }
