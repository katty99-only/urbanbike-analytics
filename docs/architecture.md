# 系统架构

## 1. 总览

UrbanBike Analytics 是一条从**官方原始数据**到**可交互分析与预测平台**的完整本地流水线，
全部用 Python 实现，不需要任何云服务或付费组件。

```
Citi Bike 官方 S3 (tripdata)
        │  ① 发现 + 下载 + 校验（SHA256 / ZIP 完整性）
        ▼
data/raw/YYYYMM-citibike-tripdata.zip        原始层，只读
        │  ② 分块清洗（字段别名归一、时间/时长/坐标/用户类型校验）
        ▼
data/processed/trips/month=YYYYMM/*.parquet  清洗层
        │  ③ 分月批量装载（INSERT OR IGNORE，主键去重）
        ▼
SQLite: data/urbanbike.db                    数据库层（PostgreSQL 可切换）
        │  ④ 聚合（站点 / 日 / 小时 / 月）
        ├──────────────► ⑤ 特征工程（滞后、滚动、日历、站点静态）
        │                        │
        │                        ▼
        │                ⑥ 5 个模型训练 / 评估 / 持久化
        │                        │
        ▼                        ▼
Streamlit 六页应用 ◄──────── 预测结果 + 模型指标 + 特征重要性
        │
        ▼
reports/  质量报告、模型评价、测试报告、PDF 导出
```

## 2. 模块划分

| 目录 | 职责 | 主要文件 |
| --- | --- | --- |
| `src/ingestion` | 官方数据发现、下载、校验、来源清单 | `download.py` |
| `src/processing` | 清洗、质量控制统计 | `clean.py` |
| `src/database` | 表结构、连接、装载、聚合、查询 | `schema.py` `db.py` `load.py` `query.py` |
| `src/analysis` | 总体/时间/用户/空间/天气五类分析 | `overview.py` `temporal.py` `user_behavior.py` `spatial.py` `weather.py` |
| `src/features` | 小时网格补全与特征构建 | `build_features.py` |
| `src/models` | 5 个模型的训练、评估、保存 | `train.py` |
| `src/evaluation` | 误差拆解与对比 | 由 `models/train.py` 的 `segment_errors` 提供 |
| `src/reporting` | 质量报告、模型报告、PDF 导出 | `quality.py` `model_report.py` `pdf_report.py` |
| `dashboard` | Streamlit 六页应用 | `app.py` `data.py` `theme.py` `pages/*` |
| `scripts` | 运维脚本（清单重建等） | `rebuild_manifest.py` |
| `tests` | Pytest 自动化测试 | `test_*.py` |

## 3. 数据流与规模控制

12 个完整月份的 NYC 数据规模在**千万行级**，单机不能一次性载入内存，因此流水线做了三处约束：

1. **分块清洗**：逐 ZIP、逐 CSV、按 `cleaning.chunk_size = 300000` 行分块，
   边清洗边追加写入 Parquet（`ParquetWriter`），内存占用与总行数无关。
2. **分月装载**：`trips` 表按 20 万行一批 `executemany` 写入，每批提交，
   中断可从下一个月继续（主键 `ride_id` 保证重复导入安全）。
3. **聚合前置**：`stations` / `daily_demand` / `hourly_demand` / `monthly_statistics`
   都由 Parquet 侧聚合后再写入，避免在数据库里对千万行大表做 `GROUP BY`。

`hourly_demand` 只保存**建模站点集合**（默认出发量前 300 个站点）的小时序列；
全网小时画像由 `trips` 实时聚合。这是刻意的取舍：全网 2000+ 站点 × 365 天 × 24 小时
的稠密网格在 SQLite 中会膨胀到千万行零值，而模型只需要建模站点。

## 4. 数据库后端：PostgreSQL 优先，SQLite 回退

- 表结构用 **SQLAlchemy Core** 统一定义，两种方言共用一套 DDL。
- 连接串解析顺序：环境变量 `URBANBIKE_DB_URL` → `configs/config.yaml` 的 `database.postgres`
  → 回退 `database.sqlite_path`。
- 启动时探测 PostgreSQL 可达性（TCP 5432 + 建连），不可达则自动使用 SQLite 并写入日志。
- 语法差异通过两处适配吸收：
  - 插入去重：SQLite 用 `INSERT OR IGNORE`，PostgreSQL 用 `ON CONFLICT DO NOTHING`；
  - 自增主键：`BigInteger().with_variant(Integer, "sqlite")`，避免 SQLite 只认 `INTEGER PRIMARY KEY`。

**本项目实际运行在后端**：本机未安装 PostgreSQL（见 `reports/environment_check.md`），
因此所有交付结果均来自 SQLite 后端。差异与影响记录在 `docs/known_limitations.md`。

## 5. 建模设计

- **预测目标**：`station_id + hour` 的下一个小时**出发**骑行次数。
- **时间切分**：按 `ts` 排序后 70% / 15% / 15%，不随机打乱。
- **防泄漏**：滞后与滚动特征全部 `shift(1)` 起算；站点静态特征只用训练期统计；
  站点编码映射只在训练集建立。
- **基线**：`station × dow × hour` 历史均值，逐级回退（站点×星期×小时 → 站点 → 全局）。
- **模型**：Linear Regression、Random Forest（30 万行子采样控制内存）、XGBoost、LightGBM。
- **评价**：MAE / RMSE / R²，并额外拆解到站点、时段、工作日-周末三个维度，
  避免只报告整体最优指标。

## 6. Web 层

Streamlit 多页应用，统一亮色商务主题（`dashboard/theme.py`），六个页面：

| 页面 | 内容 |
| --- | --- |
| 数据总览 | 总量 KPI、月度趋势、每日变化、用户比例 |
| 出行行为分析 | 小时/星期分布、工作日-周末、用户对比、时长分布 |
| 空间分析 | 站点地图、热门站点排名、OD 流向、地理热力 |
| 需求预测 | 模型与站点选择、实际 vs 预测、误差、模型对比、特征重要性 |
| 运营辅助 | 高/低需求站点、需求变化、调度优先级（**不含真实库存，明确声明**） |
| 报告中心 | CSV 导出、PDF 报告、质量与模型报告下载 |

数据访问统一走 `dashboard/data.py`，全部基于真实数据库与真实模型产物，
不使用任何随机或占位数据。

## 7. 配置与可复现性

- `configs/config.yaml` 集中管理路径、清洗阈值、特征、模型超参、天气与仪表盘设置。
- `data/source_window.json` 记录数据窗口的解析结果（起止月份、被排除的当前月）。
- `reports/data_source_manifest.json` 记录每个月原始文件的来源 URL、大小、SHA256、CSV 数量、行数。
- `artifacts/models/metadata.json` 记录模型版本、特征清单、时间边界、全部指标。
- 全流程可重跑：`python run.py pipeline`。

## 8. 已知取舍

| 取舍 | 原因 |
| --- | --- |
| SQLite 而非 PostgreSQL | 本机未部署 PostgreSQL；架构保留可切换能力 |
| `hourly_demand` 只存建模站点 | 控制 SQLite 体积；全网画像走 `trips` 实时聚合 |
| Random Forest 子采样 30 万行 | 千万级样本下全量训练内存与耗时不可接受 |
| 原始数据不入库版本控制 | 遵循 Citi Bike 数据分享政策，仓库只放下载脚本 |
