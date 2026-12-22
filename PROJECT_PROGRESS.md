# UrbanBike Analytics 项目进度

> 本文件是项目的**状态唯一入口**。每次启动必须先读取 `PROJECT_PROGRESS.md`、`README.md`、
> `docs/development_log.md`、`docs/known_limitations.md` 与 `git status`，并以真实文件与
> 真实测试结果为准，不得仅凭本文件判断状态。

最后更新：2026-12-22 21:20（UTC+8）

## 一、总体状态

| 阶段 | 内容 | 状态 |
| --- | --- | --- |
| 阶段 A | 环境检查报告 `reports/environment_check.md` | COMPLETED |
| 阶段 B | 官方数据获取（12 个月原始 ZIP + 来源清单） | COMPLETED |
| 阶段 C | 数据清洗与质量报告 | COMPLETED |
| 阶段 D | 数据库建设与装载（46,041,094 行） | COMPLETED |
| 阶段 E | 数据分析模块（缓存 + 报告 + 图表） | IN_PROGRESS |
| 阶段 F | 机器学习预测（5 模型全量训练） | COMPLETED |
| 阶段 G | Streamlit Web 系统（真实库验证） | IN_PROGRESS |
| 阶段 H | 自动化测试（42 项）与测试报告 | IN_PROGRESS |
| 阶段 I | 文档完善（README + docs/*） | IN_PROGRESS |
| 阶段 J | Git 仓库与 GitHub 发布 | BLOCKED（待创始人确认账号/仓库名/可见性） |

## 二、阶段 A：环境检查（COMPLETED）

- 报告：`reports/environment_check.md`
- Windows 11（10.0.22631 / i5-1240P / 15.7GB）；Python 3.11.5（项目内 `.venv`）；Git 2.56.0。
- **PostgreSQL 未安装、5432 不可达 → 按预案回退 SQLite**，保留 `URBANBIKE_DB_URL` 切换能力。
- 磁盘：C 盘 17.8 GB 空闲、D 盘 137.1 GB（项目位于 D 盘）。
- 官方站点可达；**本机到 S3 直连带宽仅 0.03–0.25 MB/s**，无法直连完成下载。

## 三、阶段 B：数据获取（COMPLETED）

1. 数据窗口：`data/source_window.json` → `202512` ~ `202611`（12 个完整月），
   显式排除未完成的 `202612`，排除 `JC-` 前缀（Jersey City）。
2. 12 个官方 ZIP 全部落盘 `data/raw/`，合计 7,225,149,155 字节（6.7 GB），
   逐个月份 `zipfile.testzip()` 通过（`zip_integrity: ok`）。
3. `reports/data_source_manifest.json` 已用真实文件重建（20:50 完成）：
   12 条记录，含官方地址、下载时间、字节数、SHA256、CSV 文件数、原始/清洗行数、传输路径。
4. 传输链路：官方 S3 对象 → 高带宽中转节点 → 内容分发链接 → 本机落盘，文件内容未修改，
   SHA256 可核验。本机直连 S3 在多端点、多并发下均失败（实测记录见
   `docs/development_log.md`）。

## 四、阶段 C：数据清洗（COMPLETED）

- 模块：`src/processing/clean.py`（分块读取、历史字段别名自适应、月内去重、跨月保留）。
- 12 个月全部清洗完成：原始 46,053,236 行 → 保留 46,041,589 行（99.975%）。
- 删除明细：负时长 1,137 行、超 24 小时 10,510 行、缺 ride_id 0 行、月内重复 0 行。
- 保留但标记：缺出发坐标 26,368、缺到达坐标 128,704、坐标越界 49、时长 <1 分钟 9。
- 产物：`reports/data_quality_report.md`（3.1 KB）、`reports/data_quality_summary.json`（12.9 KB）、
  `reports/quality/{month}.json` × 12。

## 五、阶段 D：数据库（COMPLETED）

- 后端：SQLite `data/urbanbike.db`（11.07 GB），`URBANBIKE_DB_URL` 可切 PostgreSQL。
- 已装载 46,041,094 行（主键去重 495 条跨月重复 ride_id）。
- 表：`trips`、`stations`(2,650)、`hourly_demand`(2,116,047)、`daily_demand`(815,869)、
  `monthly_statistics`(12)、`model_experiments`、`prediction_results`(600,000)、`data_ingestion_logs`。
- 索引：`ix_trips_month_key`、`ix_trips_started_at`（`start_station_id` 索引在 46M 行上实测超 20 分钟未完成，已放弃，改为聚合表 + 快照方案）。
- KPI 快照：`reports/aggregate_summary.json`（total_trips 46,041,589 / avg_daily 126,141.34 /
  avg_monthly 3,836,799.08 / avg_duration 12.7735 分钟 / median_duration 9.1056 分钟 /
  active_days 365 / active_stations 2,511）。

## 六、阶段 E：数据分析（IN_PROGRESS）

- 缓存层 `src/analysis/cache.py`：26 个分析项固化到 `reports/analysis/*.csv`，
  已生成 15 项（月/日/小时/星期/用户/时段峰值/季节/热门站点等），剩余重项
  （`od_matrix`、`od_map`、`grid`、`heatmap`、`duration_sample`、`weather` 等）后台继续计算，
  单项 1–4 分钟，受 SQLite 全表扫描 IO 限制。
- 报告生成器 `src/reporting/analysis_report.py`：matplotlib 图 + `reports/analysis_report.md`，
  全部走缓存（缺项自动实时计算并回写）。
- 待办：缓存补齐后产出 `reports/analysis_report.md` 与 `artifacts/figures/*.png`。

## 七、阶段 F：机器学习（COMPLETED）

- 训练版本 `v20261222_2039`，用时 316 s，样本 train=1,841,069 / valid=394,515 / test=394,516，
  31 个特征，300 个建模站点。
- 五模型测试集结果（MAE / RMSE / R²）：xgboost **2.9369** / 4.4075 / **0.8014**（最佳）；
  lightgbm 2.9807 / 4.4942 / 0.7935；random_forest 3.1768 / 4.7556 / 0.7688；
  linear_regression 3.2301 / 4.8786 / 0.7567；baseline 4.0967 / 6.4910 / 0.5692。
- 产物：`artifacts/models/*`（含 `metadata.json`）、`artifacts/feature_importance.csv`、
  `reports/model_comparison.csv`、`reports/model_error_segments.csv`、`reports/model_evaluation.md`、
  `artifacts/predictions_*.parquet`、`prediction_results` 表 5×120,000 行。
- 方法学文档：`docs/model_methodology.md`。推理模块 `src/models/predict.py` 已由
  `tests/test_predict.py`（6 项）实测覆盖。

## 八、阶段 G：Streamlit（IN_PROGRESS）

- 六页已编写：数据总览 / 出行行为 / 空间分析 / 需求预测 / 运营辅助 / 报告中心。
- `dashboard/data.py` 已改为“聚合表 + KPI 快照 + 分析缓存”读取，避免每次扫 46M 行。
- 待办：在真实库上启动六页、逐页截图验证、确认无横向溢出与错误。

## 九、阶段 H：测试（IN_PROGRESS）

- 最新全量：`python -m pytest -q tests` → **42 passed**（36 + 新增 `test_predict.py` 6 项）。
- 待办：生成 `reports/test_report.md` 与 `reports/test_results.json`。

## 十、阶段 I：文档（IN_PROGRESS）

- 已具备：`README.md`、`docs/architecture.md`、`docs/data_dictionary.md`、`docs/data_pipeline.md`、
  `docs/model_methodology.md`、`docs/user_guide.md`、`docs/known_limitations.md`、
  `docs/development_log.md`。
- 待办：README 补真实模型结果表与截图；`docs/development_log.md` 追加阶段 E–H 记录。

## 十一、阶段 J：Git / GitHub（BLOCKED）

- Git 已安装（2.56.0）。仓库尚未初始化。
- **需创始人拍板**：GitHub 账号、仓库名称、公开可见性；Git LFS 是否需要。
- 发布前检查清单（.gitignore 覆盖原始数据/数据库/.env/模型大文件、干净环境安装验证）待执行。

## 十二、已知风险与阻塞

| 编号 | 内容 | 处理 |
| --- | --- | --- |
| R1 | PostgreSQL 未安装 | 已回退 SQLite，差异记录于 `docs/known_limitations.md` |
| R2 | 本机到官方 S3 带宽不足 | 已用中转链路解决，SHA256 与来源已记录 |
| R3 | 46M 行 SQLite 全表扫描慢 | 聚合表 + KPI 快照 + 分析缓存三层改造 |
| R4 | 分析缓存重项耗时长 | 后台逐项补齐，报告侧缺项自动实时计算 |
| R5 | GitHub 发布参数未确认 | 等待创始人确认后执行 |

## 十三、下一步任务（按顺序）

1. 等 `reports/analysis/*.csv` 补齐 → 运行分析报告，产出 `reports/analysis_report.md` + 图表。
2. 启动 Streamlit 六页，逐页实测（含导出功能）。
3. 运行 `scripts/verify_consistency.py` 产出 `reports/consistency_check.json`。
4. 生成 `reports/test_report.md` / `reports/test_results.json`。
5. 补 README 模型结果与截图，追加 `docs/development_log.md`。
6. `git init` + 分阶段提交（不推送），完成发布前安全自查。
7. 向创始人确认 GitHub 参数 → 创建仓库 → 推送 → Release。
