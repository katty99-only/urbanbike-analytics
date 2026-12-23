# 视觉验收报告

- 验收时间：2026-12-23
- 验收对象：UrbanBike Analytics v1.1.0（Streamlit 1.69.0）
- 验收方式：真实浏览器（Chromium + Playwright）在 1440 / 1366 / 390 三档宽度逐页截图 + DOM 度量 + 交互回归
- 工具：`scripts/ui_screenshots.py`（截图与溢出检测）、`scripts/ui_regression.py`（功能回归）
- 原始数据：`docs/screenshots/after/report_all.json`、`reports/ui_regression.json`

---

## 1. 结论

| 验收项 | 结果 |
| --- | --- |
| 六个页面完成视觉升级 | 通过（6/6） |
| 统一设计系统建立 | 通过（tokens / styles / components / chart_theme / config.toml） |
| 原有功能正常运行 | 通过（回归 16/16） |
| 图表使用真实数据 | 通过（与数据库、`reports/analysis/*.csv` 一致，无模拟数据） |
| 筛选与交互正常 | 通过（底图切换、N 天窗口、运营窗口、站点选择均实测） |
| 无横向溢出 | 通过（18/18，`scrollWidth == clientWidth`） |
| 控制台错误 | 通过（18/18 页面 error 级日志为 0） |
| 桌面端适配 | 通过（1440 / 1366 两档） |
| 移动端基本可用 | 通过（390 单列 + 顶部横排导航） |
| 优化前后截图 | 已产出（`docs/screenshots/*.png` 与 `docs/screenshots/after/*`） |

整体判定：**验收通过**，遗留项见第 6 节（均为非阻塞的增强建议）。

## 2. 分辨率与溢出检查

| 宽度 | 页面数 | 横向溢出 | console error | 备注 |
| --- | --- | --- | --- | --- |
| 1440 | 6 | 0 | 0 | 桌面主用档位 |
| 1366 | 6 | 0 | 0 | 笔记本常见档位 |
| 390 | 6 | 0 | 0 | 顶部横排导航 + 单列内容 |

390 档有 1–3 个「宽于视口」的内部元素（地图画布、表格滚动容器），但均被容器 `overflow` 收住，文档宽度未溢出（`scrollWidth = 390 = clientWidth`），属预期行为。

## 3. 功能回归明细

`scripts/ui_regression.py` 的 16 项检查全部 PASS：

| # | 检查项 | 结果 |
| --- | --- | --- |
| 1 | 侧边导航包含 6 个页面 | PASS |
| 2 | 品牌区已渲染 | PASS |
| 3 | 底部系统状态卡已渲染 | PASS |
| 4–9 | 逐页打开（数据总览 / 行为分析 / 空间分析 / 需求预测 / 运营辅助 / 报告中心） | PASS（KPI 卡 5/4/3/3/4/4） |
| 10 | 空间分析切换「离线坐标图」 | PASS（图表数 5→5，出现「经度」轴） |
| 11 | 需求预测调整 N 天窗口 | PASS（窗口样本 280 → 525 条，误差重算） |
| 12 | 运营辅助切换对比窗口 | PASS（窗口 30 → 14 天，指标同步更新） |
| 13 | 报告中心 CSV 下载按钮 | PASS（3 个） |
| 14 | 报告中心 PDF 生成按钮 | PASS |
| 15 | 报告中心数据质量指标卡 | PASS（4 张） |
| 16 | 控制台无 error | PASS（0 条） |

## 4. 数据一致性抽查

页面上展示的关键数字与底层数据源逐一对照，未出现被美化或改写的统计口径：

| 指标 | 页面值 | 数据来源 |
| --- | --- | --- |
| 总骑行量 | 46,041,589 | `kpi_snapshot` |
| 日均骑行量 | 126,141 | 同上（365 个有效日） |
| 平均骑行时长 | 12.8 分钟（中位 9.1） | 同上 |
| 活跃站点 | 2,511 | 同上 |
| 会员占比 | 82.5% | `user_share` |
| 车型构成 | 电动 72.8% / 经典 27.2% | `bike_share` |
| 工作日高峰 | 17:00，3,412,268 次 | `peak_hours` |
| 周末高峰 | 15:00，911,828 次 | `peak_hours` |
| 模型最优 | xgboost，测试 MAE 2.9369 / RMSE 4.4075 / R² 0.8014 | `model_comparison.csv` |
| 数据保留率 | 99.97%（46,053,236 → 46,041,589） | `data_quality_summary.json` |

说明：首页「热门站点」条形标签用紧凑单位（如 `165.8k`），悬停显示精确值（165,791），仅为展示格式，未改动数值本身。

## 5. 截图索引

每页两张：首屏（`_<width>.png`）与中段（`_<width>_s2.png`）。

| 页面 | 1440 | 1366 | 390 |
| --- | --- | --- | --- |
| 数据总览 | `01_overview_1440.png` / `_s2` | `01_overview_1366.png` / `_s2` | `01_overview_390.png` / `_s2` |
| 出行行为分析 | `02_behavior_1440.png` / `_s2` | `02_behavior_1366.png` / `_s2` | `02_behavior_390.png` / `_s2` |
| 空间分析 | `03_spatial_1440.png` / `_s2` | `03_spatial_1366.png` / `_s2` | `03_spatial_390.png` / `_s2` |
| 需求预测 | `04_forecast_1440.png` / `_s2` | `04_forecast_1366.png` / `_s2` | `04_forecast_390.png` / `_s2` |
| 运营辅助分析 | `05_operations_1440.png` / `_s2` | `05_operations_1366.png` / `_s2` | `05_operations_390.png` / `_s2` |
| 报告中心 | `06_reports_1440.png` / `_s2` | `06_reports_1366.png` / `_s2` | `06_reports_390.png` / `_s2` |

改造前基线：`docs/screenshots/01_overview.png` … `06_reports.png`。

## 6. 遗留问题与后续建议

1. **在线底图依赖外部瓦片**：本次验收环境可访问 OSM 瓦片，内网环境需切「离线坐标图」。已在页面提供切换，但离线图无行政区划线，精度弱于在线底图。
2. **优先级得分饱和**：归一化按 P50/P95 计算，导致大量站点得分封顶 100，区分度不足；属既有算法口径，本次未改（如需改为百分位排名需单独立项）。
3. **Streamlit 弃用警告**：`use_container_width` 在 1.69 有弃用提示（仅日志，不影响运行）；后续升级到 `width="stretch"` 时需统一替换。
4. **窄屏信息密度**：390 档为保证可读性隐藏了 KPI 辅助说明、系统状态卡，属有意取舍。
5. **图表导出**：Plotly 工具栏保留（可存 PNG），但未做全站"一键导出图表"。

## 7. 复现方式

```powershell
# 启动服务（改样式后必须重启）
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py --server.port 8501

# 三档宽度截图 + 溢出检测
python scripts/ui_screenshots.py --out docs/screenshots/after --tag all --widths 1440,1366,390

# 功能回归
python scripts/ui_regression.py
```

（截图脚本需要装有 Playwright 与 Chromium 的环境。）
