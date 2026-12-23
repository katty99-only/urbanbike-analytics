# UrbanBike Analytics 项目进度

> 本文件是项目的**状态唯一入口**。每次启动必须先读取 `PROJECT_PROGRESS.md`、`README.md`、
> `docs/development_log.md`、`docs/known_limitations.md` 与 `git status`，并以真实文件与
> 真实测试结果为准，不得仅凭本文件判断状态。

最后更新：2026-12-23 22:40（UTC+8）

## 一、总体状态

| 阶段 | 内容 | 状态 |
| --- | --- | --- |
| 阶段 A | 环境检查报告 `reports/environment_check.md` | COMPLETED |
| 阶段 B | 官方数据获取（12 个月原始 ZIP + 来源清单） | COMPLETED |
| 阶段 C | 数据清洗与质量报告 | COMPLETED |
| 阶段 D | 数据库建设与装载（46,041,094 行） | COMPLETED |
| 阶段 E | 数据分析模块（26 项缓存 + 11 张图 + 报告） | COMPLETED |
| 阶段 F | 机器学习预测（5 模型全量训练 + 推理验收） | COMPLETED |
| 阶段 G | Streamlit 六页真实库验证（首屏 1.3–3.5 s） | COMPLETED |
| 阶段 H | 自动化测试（42 项）与测试报告 | COMPLETED |
| 阶段 I | 文档完善（README 已含模型结果表 + 六页真实截图） | COMPLETED |
| 阶段 J | Git 仓库与 GitHub 发布 | COMPLETED（https://github.com/katty99-only/urbanbike-analytics ，public，main） |
| 阶段 K | 全站 UI/UX 视觉升级（设计系统 + 六页 + 三档分辨率验收） | COMPLETED |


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

## 六、阶段 E：数据分析（COMPLETED）

- 缓存层 `src/analysis/cache.py`：26 项分析全部固化到 `reports/analysis/*.csv`（合计 41,741 行）。
- 报告：`reports/analysis_report.md`（六大章节）+ `artifacts/figures/*.png`（11 张，matplotlib）。
- 关键实测值：总骑行 46,041,589；日均 126,141；平均 12.77 分钟 / 中位 9.11 分钟；
  会员 82.50%（37,985,909）/ 单次 17.50%；电动车 72.78%；
  峰值月 2026-06（5,383,239）、谷值月 2026-02（1,218,837），峰谷比 4.4；
  工作日 17 点档 3,412,268 次、08 点档 2,627,230 次（双峰通勤）。
- 天气（Open-Meteo）与需求关联已入缓存 `reports/analysis/weather.json`。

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

## 八、阶段 G：Streamlit（COMPLETED，性能待优化）

- 六页：数据总览 / 出行行为 / 空间分析 / 需求预测 / 运营辅助 / 报告中心。
- 验证方式：`scripts/verify_dashboard.py` 用 Streamlit 官方 AppTest 在真实 46M 行库上逐页渲染，
  结果 `reports/dashboard_check.json`：**六页全部 OK**（图表 4/7/5/3/3/0，表格 1/3/1/2/3/1）。
- 本轮修掉的页面级真实缺陷：
  1. `px.scatter_mapbox` 在 plotly 7 已移除 → 改 `scatter_map` / `Scattermap` / `layout.map`；
  2. `change_pct` 因 `pd.NA` 退化为 object，运营页 `nlargest` 报错 → 改 numpy 计算 + float64；
  3. `db_ready()` 用 `COUNT(*)` 探测导致首屏 2–3 分钟 → 改读 `monthly_statistics`。
- **性能（已解决，原 R6）**：首屏曾 156 秒，根因是测试覆盖了 `reports/aggregate_summary.json`
  （KPI 快照），页面回退到实时算“46M 行中位数”。修复后快照命中，`overall_summary()` 1.3 秒，
  六页渲染 1.29 / 1.76 / 1.50 / 3.47 / 3.17 / 2.00 秒（见 `reports/dashboard_check.json` 的 `render_seconds`）。

## 九、阶段 H：测试（COMPLETED）

- `python -m pytest -q tests` → **42 passed**（数据/数据库/特征/模型/推理/报表/看板七层）。
- 报告脚本 `scripts/make_test_report.py` → `reports/test_report.md`、`reports/test_results.json`。
- 一致性校验 `scripts/verify_consistency.py` → `reports/consistency_check.json`，7 项全 PASS：
  聚合表（Parquet 口径 46,041,589）与明细（去重 46,041,094）差 495 条跨月重复 ride_id，
  到达量差 481（其中 14 条缺到达站），`hourly_demand` 覆盖 13 个月（含 202511 的 135 行边界骑行）。

## 十、阶段 I：文档（COMPLETED）

- 已具备：`README.md`、`docs/architecture.md`、`docs/data_dictionary.md`、`docs/data_pipeline.md`、
  `docs/model_methodology.md`、`docs/user_guide.md`、`docs/known_limitations.md`、
  `docs/development_log.md`（已追加阶段 E–H 的 11 条真实踩坑）。
- README 已补：5 模型实测对比表（XGBoost MAE 2.937 / R² 0.801，较基线降 28.3%）、特征重要性、
  误差分解，以及六页真实界面截图（`docs/screenshots/`）。
- 截图环境说明：本机无法访问 OSM/Carto 瓦片，空间页改用页面自带的「离线坐标图」视图并已在
  README 与 `docs/known_limitations.md`（3.5）中标注。

## 十一、阶段 J：Git / GitHub（COMPLETED）

- 仓库已初始化并建立 17 个分阶段提交（骨架 → ingestion → processing → database → analysis →
  models → reporting → dashboard → scripts → tests → 数据配置 → 文档 → 性能修复 → 看板收尾）。
- 仓库内最大文件 22 KB；`data/raw`、`*.db`、`.venv`、模型二进制、分析缓存、Streamlit 日志均已忽略。
- **已发布**：GitHub 账号 `katty99-only`，仓库 `urbanbike-analytics`（public，默认分支 `main`），
  地址 https://github.com/katty99-only/urbanbike-analytics 。
- 不含 LFS 需求（无大文件入库）。

## 十一·B、阶段 K：全站 UI/UX 视觉升级（COMPLETED）

- 设计系统：`dashboard/ui/{tokens,styles,components,chart_theme}.py` + `.streamlit/config.toml`；
  `dashboard/theme.py` 降为兼容层，旧页面导入不破。
- 六页全部重构为「页头（面包屑+chip）→ KPI 卡组 → 区块 → 图表/表格 → 口径说明」统一结构。
- 图表统一走 Plotly 模板 `urbanbike`；新增离线坐标图、环形中心汇总、紧凑数值标注、热力图周序修正。
- 新增分析内容（全部基于现有真实数据）：热门出发/到达 TOP 10、工作日 vs 周末、工作日高峰时段、
  近 30 天需求与环比、特征重要性占比表、站点级误差 KPI、数据来源清单入口。
- 响应式：≤760px 改「顶部横排导航 + 单列内容」，≤640px KPI 两列、多列纵向堆叠。
- 验收：1440 / 1366 / 390 三档 × 6 页 = 18 组截图，横向溢出 0、console error 0；
  功能回归 16/16 通过（`scripts/ui_regression.py` → `reports/ui_regression.json`）。
- 报告：`reports/ui_before_audit.md`、`reports/ui_after_audit.md`、`reports/ui_visual_acceptance.md`；
  截图：`docs/screenshots/after/`（含每页首屏与中段）。

## 十二、已知风险与阻塞

| 编号 | 内容 | 处理 |
| --- | --- | --- |
| R1 | PostgreSQL 未安装 | 已回退 SQLite，差异记录于 `docs/known_limitations.md` |
| R2 | 本机到官方 S3 带宽不足 | 已用中转链路解决，SHA256 与来源已记录 |
| R3 | 46M 行 SQLite 全表扫描慢 | 聚合表 + KPI 快照 + 分析缓存三层改造 |
| R4 | 分析缓存重项耗时长 | 已全部补齐（26 项，41,741 行） |
| R5 | GitHub 发布参数未确认 | **已解决**：`katty99-only/urbanbike-analytics`（public，main） |
| R6 | 出行行为页冷启动偶发 ~3 分钟 | **已解决**：cProfile 证实 204/209 秒花在 AppTest 的 `require_widgets_deltas`（18 万次 `time.sleep`），并非页面本身；真实浏览器页面切换 1.3–3.5 秒 |
| R7 | 离线底图无行政边界 | 在线瓦片可用时默认在线底图；受限网络切「离线坐标图」，已在页面与 `docs/known_limitations.md` 标注 |
| R8 | 运营优先级得分大量封顶 100 | 属既有归一化口径（P50/P95），非视觉问题，需单独立项调整算法 |

## 十三、下一步任务（按顺序）

1. 若需对外演示：在可访问瓦片的环境下重跑 `scripts/ui_screenshots.py`，替换 `docs/screenshots/after/`。
2. 可选：把 `use_container_width` 统一替换为 `width="stretch"`，消除 Streamlit 弃用提示。
3. 可选：运营优先级得分改为百分位排名，提升区分度（需确认口径变更）。


