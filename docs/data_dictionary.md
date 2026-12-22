# 数据字典

本项目的数据分四层：**原始层（raw）→ 清洗层（processed Parquet）→ 数据库层（SQLite / PostgreSQL）→ 聚合层（分析表）**。
本文档描述每一层的字段含义、类型与约束。

数据来源：Citi Bike NYC 官方公开数据（Lyft / NYC DOT 发布），
来源页面 <https://citibikenyc.com/system-data>，使用政策 <https://citibikenyc.com/data-sharing-policy>。
本项目**不重新分发原始数据**，仅提供自动下载脚本。

---

## 1. 原始层 `data/raw/`

| 项 | 说明 |
| --- | --- |
| 文件命名 | `YYYYMM-citibike-tripdata.zip` |
| 内容 | 每月一个 ZIP，内含 1~12 个 CSV 分片（各月分片数不同） |
| 记录粒度 | 一次骑行一行 |
| 排除内容 | `JC-YYYYMM-citibike-tripdata.zip`（Jersey City 数据，本项目不混入主数据集） |
| 完整性校验 | 文件大小与官方对象 `Content-Length` 一致；`zipfile.testzip()` 通过；记录 SHA256 |

官方文件在不同年份出现过**两套字段命名**，本项目在清洗层做别名统一，不假定字段一致。

### 原始字段（两套命名）

| 规范列 | 现行命名 | 早期命名 |
| --- | --- | --- |
| 骑行 ID | `ride_id` | `ride_id` / `trip_id` |
| 车型 | `rideable_type` | `bike_type` |
| 开始时间 | `started_at` | `starttime` |
| 结束时间 | `ended_at` | `stoptime` |
| 出发站点名 | `start_station_name` | `start station name` |
| 出发站点 ID | `start_station_id` | `start station id` |
| 到达站点名 | `end_station_name` | `end station name` |
| 到达站点 ID | `end_station_id` | `end station id` |
| 出发纬度 | `start_lat` | `start station latitude` |
| 出发经度 | `start_lng` | `start station longitude` |
| 到达纬度 | `end_lat` | `end station latitude` |
| 到达经度 | `end_lng` | `end station longitude` |
| 用户类型 | `member_casual` | `usertype` |

> 说明：本数据窗口（2025-12 ~ 2026-11）实际使用的是现行命名；别名表为兼容历史文件而保留。

---

## 2. 清洗层 `data/processed/trips/month=YYYYMM/trips.parquet`

每行一次有效骑行，按月份分区，Snappy 压缩。

| 字段 | 类型 | 含义 | 约束 / 处理规则 |
| --- | --- | --- | --- |
| `ride_id` | string | 骑行唯一标识 | 非空；月内去重保留首条；跨月重复由数据库主键兜底 |
| `rideable_type` | string | 车型（`classic_bike` / `electric_bike` 等） | 转小写并去空格，不合法值保留原值 |
| `started_at` | timestamp | 开始时间 | 不可解析的行整行剔除，计入 `invalid_or_missing_time` |
| `ended_at` | timestamp | 结束时间 | 同上 |
| `duration_minutes` | float32 | 骑行时长（分钟） | 由结束减开始计算；负值剔除；> 1440 分钟剔除 |
| `start_station_id` | string | 出发站点 ID | 允许空（部分行程无站点信息） |
| `start_station_name` | string | 出发站点名 | 同上 |
| `end_station_id` | string | 到达站点 ID | 同上 |
| `end_station_name` | string | 到达站点名 | 同上 |
| `start_lat` / `start_lng` | float | 出发坐标 | 缺失或超出 NYC 边界框（40.45–41.10 / -74.35–-73.55）时**置空但保留记录** |
| `end_lat` / `end_lng` | float | 到达坐标 | 同上 |
| `member_casual` | string | 用户类型（`member` / `casual`） | 统一小写；无法识别置空并计入 `unknown_user_type_rows` |
| `start_date` | date | 开始日期 | 派生字段 |
| `start_hour` | int8 | 开始小时（0–23） | 派生字段 |
| `day_of_week` | int8 | 星期（0=周一，6=周日） | 派生字段 |
| `is_weekend` | bool | 是否周末 | `day_of_week >= 5` |
| `month_key` | string | 月份标识 `YYYYMM` | 派生字段，与分区一致 |

清洗规则与丢弃计数说明见 `docs/data_pipeline.md` 与 `reports/data_quality_report.md`。

---

## 3. 数据库层

后端优先 PostgreSQL；本机未安装则自动回退 SQLite（`data/urbanbike.db`）。
所有表由 SQLAlchemy Core 定义（`src/database/schema.py`），两种方言共用同一套类型。

### 3.1 `trips` — 骑行记录

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `ride_id` | VARCHAR(64) **PK** | 全局唯一；重复导入被主键约束拦截（`INSERT OR IGNORE`） |
| `rideable_type` | VARCHAR(32) | 车型 |
| `started_at` | DATETIME NOT NULL | 开始时间，索引 |
| `ended_at` | DATETIME NOT NULL | 结束时间 |
| `duration_minutes` | FLOAT | 时长（分钟） |
| `start_station_id` / `start_station_name` | VARCHAR(64)/(128) | 出发站点 |
| `end_station_id` / `end_station_name` | VARCHAR(64)/(128) | 到达站点 |
| `start_lat` / `start_lng` / `end_lat` / `end_lng` | FLOAT | 坐标（无效时为 NULL） |
| `member_casual` | VARCHAR(16) | 用户类型 |
| `start_hour` | INTEGER | 小时 |
| `day_of_week` | INTEGER | 星期 |
| `is_weekend` | BOOLEAN | 周末标记 |
| `month_key` | VARCHAR(6) | 月份，索引 |

索引：`ix_trips_started_at`、`ix_trips_start_station`、`ix_trips_month_key`。

### 3.2 `stations` — 站点维表

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `station_id` | VARCHAR(64) **PK** | 站点 ID |
| `station_name` | VARCHAR(128) | 站点名（取众数） |
| `lat` / `lng` | FLOAT | 站点坐标（出发/到达中位数；越界置 NULL） |
| `departures` / `arrivals` / `total_trips` | BIGINT | 全窗口累计量 |
| `first_seen` / `last_seen` | DATETIME | 首次/末次出现时间 |

### 3.3 `hourly_demand` — 站点小时需求（建模表）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | 自增 PK | — |
| `station_id` | VARCHAR(64) NOT NULL | 站点 |
| `demand_date` | DATE NOT NULL | 日期 |
| `hour` | INTEGER NOT NULL | 小时 0–23 |
| `departures` | INTEGER NOT NULL | 该小时出发骑行数 |
| `arrivals` | INTEGER NOT NULL | 该小时到达骑行数（当前写 0，见下方说明） |

唯一约束：`(station_id, demand_date, hour)`。
**范围说明**：只保存建模站点集合（默认出发量前 300 个站点）的小时序列；
全网小时画像由 `trips` 实时聚合，避免在 SQLite 中保存数千万行零值网格。

### 3.4 `daily_demand` — 站点日需求

`station_id` + `demand_date` 唯一，`departures` / `arrivals` 为当日计数。

### 3.5 `monthly_statistics` — 月度统计

`month_key` 主键；`total_trips`、`active_stations`、`avg_duration_minutes`、
`median_duration_minutes`、`member_trips`、`casual_trips`、`electric_trips`、
`classic_trips`、`weekend_trips`、`weekday_trips`。

### 3.6 `model_experiments` — 模型实验登记

`model_name` + `model_version` 唯一；记录训练/验证/测试时间边界、超参、三套指标
（`train_metrics` / `valid_metrics` / `test_metrics`，JSON）、特征配置与产物路径。

### 3.7 `prediction_results` — 预测结果

`model_version`、`station_id`、`target_hour`、`predicted`、`actual`、`split`。
索引：`(station_id, target_hour)`、`model_version`。网站「需求预测」页读取本表。

### 3.8 `data_ingestion_logs` — 导入日志

`month_key`、`stage`、`rows_in`、`rows_out`、`status`、`message`、`created_at`。
每次装载写一条，用于核对导入量与重复情况。

---

## 4. 特征层（模型输入）

由 `src/features/build_features.py` 从 `hourly_demand` 构建，输出到 `artifacts/feature_config.json`。

| 特征 | 含义 | 可得性 |
| --- | --- | --- |
| `hour` | 目标小时 | 预测时点已知 |
| `dow` | 星期 | 已知 |
| `month` | 月份 | 已知 |
| `is_weekend` | 是否周末 | 已知 |
| `lag_1/2/3` | 前 1/2/3 小时出发量 | 均为**历史**值（严格 `shift(1)` 起算） |
| `lag_24/48/168` | 前 1/2/7 天同一小时出发量 | 历史值 |
| `roll_mean_3/24/168` | 滚动均值（右对齐、不含当期） | 历史值 |
| `st_mean/st_std/st_max` | 站点历史统计（仅训练期计算） | 训练期统计量，防止信息泄漏 |
| `station_code` | 站点整数编码（仅训练集建映射） | 静态 |

> 所有滞后与滚动特征都基于 `shift(1)` 之后的序列，**目标小时本身不参与构造**，
> 因此不存在未来信息泄漏；该性质由 `tests/test_features.py` 中的数据泄漏检查覆盖。

---

## 5. 天气数据（扩展模块）

来源：Open-Meteo Archive API（`https://archive-api.open-meteo.com/v1/archive`），
坐标取纽约市中心（40.7306, -73.9352），时区 `America/New_York`。

| 变量 | 单位 |
| --- | --- |
| `temperature_2m` | °C |
| `precipitation` | mm |
| `rain` | mm |
| `snowfall` | cm |
| `windspeed_10m` | km/h |
| `relativehumidity_2m` | % |
| `weathercode` | WMO 天气代码 |

匹配方式：按 `date + hour` 与骑行小时序列左连接。天气模块失败不影响基础系统运行。
