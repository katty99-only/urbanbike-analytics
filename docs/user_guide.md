# 使用指南

本文档面向三种使用者：**只想看结果的人**、**要本地跑起来的人**、**要改代码的人**。

---

## 0. 环境要求

| 项目 | 要求 |
| --- | --- |
| 操作系统 | Windows / macOS / Linux |
| Python | 3.11+（本项目实测 3.11.5） |
| 内存 | 建议 8 GB 以上（清洗与训练阶段峰值较高） |
| 磁盘 | 原始数据约 5.6 GB；清洗后 Parquet 约 1.2 GB；SQLite 数据库约 10 GB；合计预留 25 GB |
| 数据库 | PostgreSQL 可选；未安装时自动使用 SQLite |

---

## 1. 安装

```bash
git clone <你的仓库地址>
cd UrbanBike-Analytics

# 创建虚拟环境
python -m venv .venv

# Windows
.\.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

复制环境变量模板（不配置也能跑，默认用 SQLite）：

```bash
cp .env.example .env
```

---

## 2. 获取数据

### 2.1 自动解析窗口并下载

```bash
python run.py resolve    # 只解析数据窗口，不下载
python run.py download   # 下载窗口内全部月份
```

下载结果：

- 原始 ZIP → `data/raw/`
- 来源清单 → `reports/data_source_manifest.json`（含每个月的 SHA256）

支持单月重试：

```bash
python run.py download --month 202607 --force
```

> 网络提示：本项目从官方 S3 下载。如果本机到 S3 带宽很低（实测某些网络只有 0.03–0.25 MB/s），
> 可自行把官方 ZIP 放到 `data/raw/`（文件名必须保持 `YYYYMM-citibike-tripdata.zip`），
> 然后执行 `python scripts/rebuild_manifest.py` 重建清单，再继续后续步骤。
> 校验逻辑会重新计算 SHA256 与 ZIP 完整性，不信任任何外部元数据。

### 2.2 跳过下载直接在已有数据上跑

```bash
python scripts/rebuild_manifest.py
```

---

## 3. 跑完整流水线

```bash
python run.py clean      # 清洗为 Parquet
python run.py load       # 装载数据库 + 构建聚合表
python run.py train      # 训练 5 个模型
python run.py evaluate   # 生成质量报告与模型报告
```

或一次跑完：

```bash
python run.py pipeline
```

### 只跑某几个月

```bash
python run.py clean --month 202601 202602
python run.py load  --month 202601 202602
```

### 快速验证（不训练全量）

```bash
python run.py train --limit-rows 200000 --skip-rf
```

---

## 4. 启动网站

```bash
python run.py dashboard
# 或
python -m streamlit run dashboard/app.py
```

默认地址 <http://localhost:8501>。

### 六个页面

| 页面 | 你能看到什么 | 你能做什么 |
| --- | --- | --- |
| 数据总览 | 总骑行量、日均、平均时长、活跃站点、用户比例、月度与每日趋势 | 切换时间范围 |
| 出行行为分析 | 小时/星期分布、工作日 vs 周末、会员 vs 散客、时长分布、月度季节变化 | 按用户类型、车型筛选 |
| 空间分析 | 站点地图、热门站点排名、出发/到达分布、OD 流向、地理热力 | 缩放拖动地图、选择站点 |
| 需求预测 | 实际 vs 预测曲线、误差指标、模型对比、特征重要性 | 选择模型、站点、时间范围 |
| 运营辅助 | 高/低需求站点、需求变化、调度优先级 | 按需求排序查看 |
| 报告中心 | 数据质量报告、模型评价报告 | 下载 CSV、导出 PDF |

> 运营辅助页展示的是**需求预测**，不是车辆库存。项目没有车辆库存数据，
> 因此不能据此判断缺车、满桩或实际调度需求，页面内有明确声明。

---

## 5. 报告与产物在哪

| 路径 | 内容 |
| --- | --- |
| `reports/environment_check.md` | 环境检查报告 |
| `reports/data_source_manifest.json` | 数据来源清单（含 SHA256） |
| `reports/data_quality_report.md` | 数据质量报告 |
| `reports/data_quality_summary.json` | 质量指标机器可读版 |
| `reports/model_evaluation.md` | 模型评价报告 |
| `reports/model_comparison.csv` | 模型对比表 |
| `reports/model_error_segments.csv` | 分站点/时段/工作日误差 |
| `reports/test_report.md` | 自动化测试报告 |
| `reports/test_results.json` | 测试结果机器可读版 |
| `artifacts/models/` | 模型文件、元数据 |
| `artifacts/feature_importance.csv` | 特征重要性 |
| `artifacts/predictions_*.parquet` | 测试集完整预测 |

---

## 6. 跑测试

```bash
python run.py test
# 或
python -m pytest -q tests
```

只跑某一类：

```bash
python -m pytest -q tests/test_cleaning.py
python -m pytest -q tests/test_models.py
```

---

## 7. 常见问题

**Q：`python run.py download` 很慢或卡住？**
A：官方 S3 在部分网络下带宽极低。可手动下载官方 ZIP 放入 `data/raw/`，
再执行 `python scripts/rebuild_manifest.py`。

**Q：没有 PostgreSQL 能跑吗？**
A：能。默认就是 SQLite（`data/urbanbike.db`）。要切 PostgreSQL，设置：

```
URBANBIKE_DB_URL=postgresql+psycopg2://user:password@localhost:5432/urbanbike
```

**Q：数据库太大想减小？**
A：`trips` 表保存全部骑行记录，是体积主体。若只需分析结果，可在
`configs/config.yaml` 调小 `features.station_limit`，并只用聚合表。

**Q：网站打开空白或报错？**
A：先确认已执行 `load`（聚合表为空时页面会提示无数据），并检查 `log/` 下的日志。

**Q：想改预测站点数量？**
A：改 `configs/config.yaml` 的 `features.station_limit`，然后重跑 `load` 与 `train`。

---

## 8. 目录速查

```
UrbanBike-Analytics/
├── configs/config.yaml        全局配置
├── data/raw/                  原始 ZIP（不入库）
├── data/processed/            清洗后 Parquet
├── dashboard/                 Streamlit 六页
├── docs/                      文档
├── reports/                   所有报告
├── scripts/                   运维脚本
├── src/                       业务代码
├── tests/                     自动化测试
├── artifacts/                 模型与预测产物
├── run.py                     命令行入口
└── PROJECT_PROGRESS.md        项目状态
```
