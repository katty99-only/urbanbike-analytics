# UrbanBike Analytics · 城市共享单车出行需求分析与预测系统

基于纽约 **Citi Bike 官方公开数据** 的城市共享单车数据分析、时空可视化、需求预测与运营辅助决策平台。
从原始 ZIP 下载、字段清洗、数据入库、时空分析、机器学习预测，一直到 Streamlit 六页可视化与自动化测试，
全部为可运行、可复现的真实代码，**不含任何模拟数据或伪造结果**。

---

## 1. 项目背景

共享单车的运营难题不是"有没有车"，而是**什么时间、哪个站点会缺车或满桩**。
这需要两件事：

1. 把海量骑行明细整理成可分析的小时级需求序列；
2. 用历史规律预测未来一小时的站点出发需求，作为调度与扩容的输入。

本项目用 Citi Bike 连续 12 个完整月份的公开数据完成这两件事，并把结论做成可交互的分析平台。

## 2. 数据来源与口径

| 项目 | 说明 |
| --- | --- |
| 数据来源 | Citi Bike 官方公开数据（`citibikenyc.com/system-data`），对象存储 `s3.amazonaws.com/tripdata` |
| 数据范围 | 连续 12 个**完整且已发布**月份：`202512` – `202611` |
| 城市范围 | 纽约市；**Jersey City（`JC-` 前缀）数据不纳入**主数据集 |
| 明细规模 | 清洗后 46,041,589 行，入库 46,041,094 行（跨月重复 `ride_id` 495 条，按主键去重） |
| 站点规模 | 出现过出发记录的站点 2,511 个（含少量测试/车库站点） |
| 建模站点 | 按全年出发量取前 300 个站点，构成 300 × 8760 小时的需求网格 |
| 天气数据 | Open-Meteo 历史归档（纽约市中心坐标），仅作为扩展特征 |

原始 ZIP 与逐月来源记录见 `reports/data_source_manifest.json`，口径与清洗规则见
`reports/data_quality_report.md`、`docs/data_pipeline.md`。

## 3. 主要功能

- **数据工程**：官方对象存储自动发现 → 断点续传下载 → SHA256/ZIP 校验 → 分块清洗 → Parquet → 批量入库。
- **数据质量**：字段兼容（2013 年以来 Citi Bike 改过多次列名）、时间解析、时长计算、坐标校验、
  重复主键、异常记录分离，全部有可复现统计。
- **数据分析**：总体、时间（小时/星期/工作日-周末/季节）、用户（会员 vs 单次）、空间（热门站点、OD 流向、
  网格热度）、天气关联，均带图表与结论。
- **需求预测**：`station_id + hour` 的下一个小时出发量，5 个模型横向对比（含历史均值基线）。
- **Web 平台**：Streamlit 六页（总览 / 行为 / 空间 / 预测 / 运营 / 报告中心），支持 CSV 与 PDF 导出。
- **工程质量**：Pytest 自动化测试、结构化日志、`PROJECT_PROGRESS.md` 进度记忆、Git 版本管理。

### 界面预览

以下截图来自本机真实运行（数据库已装载 46,041,094 行明细），非设计稿；为 v1.1 视觉升级后的界面。
每页提供 1440px 桌面截图，另有三档分辨率（1440 / 1366 / 390）完整截图在
`docs/screenshots/after/`，验收结论见 `reports/ui_visual_acceptance.md`。

**① 数据总览**：5 个 KPI 卡 + 月度趋势 / 用户类型 / 每日曲线 / 车型构成 + 热门站点 / 近 30 天变化。

![数据总览](docs/screenshots/after/01_overview_1440.png)

**② 出行行为分析**：峰值指标、小时分布、星期分布、星期×小时热力图、用户行为对比。

![出行行为分析](docs/screenshots/after/02_behavior_1440.png)

**③ 空间分析**：站点地图（支持在线底图 / 离线坐标图切换）、热门站点排名、OD 流向、地理热点。

![空间分析](docs/screenshots/after/03_spatial_1440.png)

**④ 需求预测**：5 模型对比、站点级预测曲线、窗口误差指标与特征重要性。

![需求预测](docs/screenshots/after/04_forecast_1440.png)

**⑤ 运营辅助分析**：按需求强度与变化给出的站点优先级（需求侧，不含库存）。

![运营辅助分析](docs/screenshots/after/05_operations_1440.png)

**⑥ 报告中心**：CSV 导出、PDF 报告实时生成、数据质量与模型评价。

![报告中心](docs/screenshots/after/06_reports_1440.png)

## 4. 技术架构

```
Citi Bike S3  ──► src/ingestion    下载 + 校验 + 清单
                     │
                     ▼
              data/raw/*.zip
                     │  src/processing/clean.py（分块、字段映射、质量控制）
                     ▼
        data/processed/trips/month=YYYYMM/trips.parquet
                     │  src/database/load.py（批量入库 + 聚合）
                     ▼
   ┌──────────────── SQLite / PostgreSQL ────────────────┐
   │ trips  stations  hourly_demand  daily_demand        │
   │ monthly_statistics  model_experiments  ...          │
   └─────────────────────────────────────────────────────┘
          │                    │                     │
          ▼                    ▼                     ▼
  src/analysis/*        src/models/train.py     src/reporting/*
  （分析 + 缓存）        （5 模型训练评估）        （质量/模型/分析报告）
          │                    │                     │
          └────────────► dashboard/（Streamlit 六页）◄┘
```

- **数据库**：首选 PostgreSQL，本机未安装时自动回退 SQLite（本项目实测环境为 SQLite）。
  切换只需设置 `URBANBIKE_DB_URL`，业务代码不含方言分支（方言差异集中在 `src/database/query.py`）。
- **不把 4600 万行塞进内存**：清洗按 30 万行分块、Parquet 列式存储、批量 `executemany`、
  聚合表在数据库侧生成。
- **页面不扫明细**：KPI 与结构指标读聚合表，明细型分析读 `reports/analysis/*.csv` 缓存
  （由 `scripts/build_analysis_cache.py` 生成），整体中位数走 KPI 快照。

## 5. 目录结构

```
UrbanBike-Analytics/
├── configs/config.yaml          # 时间窗口、清洗阈值、特征、模型参数
├── data/
│   ├── raw/                     # 官方 ZIP（不修改、不入库版本控制）
│   ├── processed/trips/         # 清洗后 Parquet，按月分区
│   └── urbanbike.db             # SQLite 数据库（本地）
├── src/
│   ├── ingestion/               # 窗口解析、下载、清单
│   ├── processing/              # 字段映射、清洗、质量控制
│   ├── database/                # 建模、装载、聚合、查询方言
│   ├── analysis/                # 总体/时间/用户/空间/天气分析 + 缓存层
│   ├── features/                # 小时网格、滞后/滚动/日历/天气特征
│   ├── models/                  # 训练、评估、加载与重新预测
│   ├── reporting/               # 质量报告、模型报告、分析报告、PDF
│   └── common.py                # 日志、时间、工具
├── dashboard/                   # Streamlit 应用（app.py + views/ + components/）
├── scripts/                     # 运维脚本（批量装载、重建清单、缓存、一致性校验）
├── tests/                       # Pytest 测试
├── reports/                     # 环境检查、质量、模型、分析报告与统计
├── artifacts/                   # 模型文件、图表、特征重要性、预测结果
├── docs/                        # 架构、数据字典、流水线、方法论、使用手册
├── run.py                       # 统一命令入口
└── requirements.txt
```

## 6. 安装

```bash
# 1) Python 3.11+
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate       # macOS / Linux

# 2) 依赖
pip install -r requirements.txt

# 3) 配置（可选：默认 SQLite）
copy .env.example .env             # Windows
# cp .env.example .env             # macOS / Linux
```

`.env` 中最常改的是数据库地址：

```ini
# SQLite（默认，无需额外安装）
URBANBIKE_DB_URL=sqlite:///data/urbanbike.db

# PostgreSQL（推荐用于正式部署）
# URBANBIKE_DB_URL=postgresql+psycopg2://user:password@localhost:5432/urbanbike
```

## 7. 数据下载与建库

```bash
# 解析最近 12 个完整月份（写入 data/source_window.json）
python run.py resolve

# 下载官方 ZIP（断点续传、SHA256、ZIP 校验，已存在则跳过）
python run.py download

# 清洗为 Parquet（分块，按月）
python run.py clean

# 入库 + 构建聚合表（一次性处理 4600 万行，视磁盘性能约 30–60 分钟）
python run.py load

# 大批量装载建议用脚本（先摘二级索引，装载后重建）
python -m scripts.bulk_load

# 装载后的收尾：来源清单、KPI 快照、分析缓存、一致性校验
python scripts/rebuild_manifest.py
python -m scripts.build_kpi_snapshot
python -m scripts.build_analysis_cache
python scripts/verify_consistency.py
```

> 网络受限环境：`scripts/fetch_remaining_local.ps1` 是带断点续传与字节校验的本机下载脚本，
> `data/raw` 里的文件必须与官方对象字节数一致才会被清洗流程接受。

## 8. 模型训练与评估

```bash
python run.py train        # 训练 5 个模型，写 reports/model_comparison.csv 等
python run.py evaluate     # 数据质量报告 + 模型评价报告 + 分析报告 + 图表
python -m src.models.predict --station 519 --rows 48    # 加载已保存模型重新预测
```

**任务定义**：预测「某站点 · 某小时」的出发骑行量（`station_id + hour`），
按时间顺序切分 70% / 15% / 15%（不打乱），300 个建模站点，31 个特征。

**实测结果**（版本 `v20261222_2039`，训练样本 1,841,069 / 验证 394,515 / 测试 394,516，训练耗时 316 秒）：

| 模型 | 验证 MAE | 测试 MAE | 测试 RMSE | 测试 R² | 训练耗时(s) |
| --- | --- | --- | --- | --- | --- |
| **xgboost** | **3.150** | **2.937** | **4.408** | **0.801** | 54.1 |
| lightgbm | 3.146 | 2.981 | 4.494 | 0.794 | 32.5 |
| random_forest | 3.291 | 3.177 | 4.756 | 0.769 | 132.4 |
| linear_regression | 3.557 | 3.230 | 4.879 | 0.757 | 8.5 |
| baseline（站点×星期×小时历史均值） | 4.832 | 4.097 | 6.491 | 0.569 | 0.0 |

- 最优模型 **XGBoost**：测试集 MAE 2.937 次/站点·小时，相对基线（4.097）降低 **28.3%**，R² 0.801。
- 特征重要性前五：`lag_1`（上一小时需求）0.331、`dow_hour_mean` 0.218、`roll_max_3` 0.070、
  `lag_24` 0.049、`roll_mean_3` 0.046；天气三项合计约 5%，起辅助作用。
- 误差集中在工作日 17–19 点（MAE 5.08，需求峰值时段），凌晨 0–5 点最低（1.06）。
- 防泄漏：所有滞后与滚动特征 `shift(1)`，滚动统计按站点分组，站点静态特征只用训练期数据。
  详见 `docs/model_methodology.md`、`reports/model_evaluation.md`。

## 9. 启动网站

```bash
python run.py dashboard          # 等价于 streamlit run dashboard/app.py
# 浏览器打开 http://localhost:8501
```

六个页面：数据总览、出行行为分析、空间分析、需求预测、运营辅助分析、报告中心。

## 10. 测试

```bash
python run.py test               # 等价于 pytest -q tests
```

测试覆盖：清洗与字段映射、数据库装载与聚合一致、特征工程与防泄漏、模型训练/保存/加载、
报告生成、页面数据层。测试报告中会明确区分"真实样本"与"合成测试数据"。

## 11. 使用限制

- 数据是**历史出行记录**，不含车辆库存、桩位占用与调度工单，因此"运营辅助"只能给出
  **需求侧优先级**，不能判断"缺车/满桩"。
- 预测目标是站点小时**出发量**，不预测到达量，也不预测单辆车的位置。
- 「空间分析」的在线底图依赖浏览器能访问 OpenStreetMap / Carto 瓦片服务；受限网络下页面提供
  「离线坐标图」模式（同一份真实经纬度，等比例散点 + OD 连线），不会出现空白地图。
- 结论随数据窗口变化；本项目窗口为 202512–202611。
- 详细边界见 `docs/known_limitations.md`。

## 12. 许可证与数据归属

- 骑行数据版权归 **Citi Bike / Lyft / NYC DOT** 所有，按其
  [Data Sharing Policy](https://citibikenyc.com/data-sharing-policy) 使用；本项目不 redistributes 原始数据。
- 天气数据来自 [Open-Meteo](https://open-meteo.com/)（CC BY 4.0）。
- 本项目代码用于学习与作品展示。

## 13. 文档索引

| 文档 | 内容 |
| --- | --- |
| `docs/architecture.md` | 架构、模块职责、规模控制、数据库回退 |
| `docs/data_dictionary.md` | 原始/Parquet/数据库/特征四层字段字典 |
| `docs/data_pipeline.md` | 七步流水线与实测问题 |
| `docs/model_methodology.md` | 特征、划分、模型、指标与误差分析 |
| `docs/user_guide.md` | 安装、取数、跑流水线、页面说明、FAQ |
| `docs/known_limitations.md` | 数据/建模/工程/结论边界 |
| `docs/development_log.md` | 真实开发过程与踩坑记录 |
| `PROJECT_PROGRESS.md` | 阶段状态与下一步任务 |
