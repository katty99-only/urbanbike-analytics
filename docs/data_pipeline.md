# 数据处理流水线

本文档描述从官方原始数据到分析结果的**每一步真实处理**：做了什么、为什么这样做、
如何验证、失败如何处理。所有数值均来自本项目的实际运行结果，不是设计稿。

流水线入口：

```bash
python run.py resolve     # 解析数据窗口
python run.py download    # 下载并校验原始 ZIP
python run.py clean       # 清洗为 Parquet
python run.py load        # 装载数据库并构建聚合表
python run.py train       # 训练与评估 5 个模型
python run.py evaluate    # 生成质量报告与模型报告
```

或一次性 `python run.py pipeline`。

---

## 第 1 步：数据窗口解析（`resolve`）

**规则**

1. 通过 S3 REST `ListObjectsV2` 分页列出 `tripdata` 桶的全部对象（官网页面是前端渲染，无法直接解析）。
2. 只接受形如 `^\d{6}-citibike-tripdata\.zip$` 的对象——`JC-` 前缀（Jersey City）被正则直接排除。
3. 排除**当前月**：当月文件仍在滚动发布，不是完整月。
4. 取最近 12 个完整月份作为窗口。

**实际结果**（`data/source_window.json`）

| 项目 | 值 |
| --- | --- |
| 窗口 | `202512` ~ `202611` |
| 起止日期 | 2025-12-01 ~ 2026-11-30 |
| 最新已发布完整月 | `202611` |
| 被排除的当前月 | `202612` |

---

## 第 2 步：下载与校验（`download`）

**每个月的处理**

1. 若本地 ZIP 已存在 → 先 `zipfile.testzip()` 校验，通过则跳过（幂等，不重复下载）。
2. 下载走 `.part` 临时文件，HTTP `Range` 断点续传，失败指数退避重试（最多 8 次）。
3. 下载完成比对官方 `Content-Length`，不一致即删除并报错。
4. 校验 ZIP 完整性与 CSV 成员数。
5. 计算 SHA256，写入 `reports/data_source_manifest.json`（增量落盘，任务中断不丢记录）。

**实测遇到的真实问题与处理**

| 问题 | 现象 | 处理 |
| --- | --- | --- |
| 本机到 S3 带宽极低 | 单连接 0.03–0.25 MB/s，8 并发无改善，多次卡在 10–50 MB | 改用高带宽节点下载官方对象，再经内容分发链接回传本机；文件内容与官方对象一致，SHA256 记录在清单中 |
| 断点续传文件损坏 | 早期中断留下 `.part` | 下载前清理残留 `.part`，改为按目标大小比对后重下 |
| 部分月份连接被限速 | 单月长时间低速 | 加 `--speed-limit/--speed-time` 卡死检测 + 多次重试 |

**数据来源清单**：`reports/data_source_manifest.json`，每个月一条记录，含
月份、来源名称、官方 URL、下载/校验时间、文件名、字节数、SHA256、CSV 文件数、
原始记录数、清洗后记录数。

---

## 第 3 步：清洗（`clean`）

**为什么要分块**：单月 CSV 解压后可达数百 MB 至 1 GB，12 个月合计上千万行，
一次性 `read_csv` 会打爆内存。

**流程**

1. 打开 ZIP，逐个 CSV 成员流式读取（`pd.read_csv(chunksize=300000)`）。
2. 列名归一：按别名表把两套历史命名映射到 13 个规范列，缺列补 NA。
3. 时间解析：`ISO8601` 严格解析，失败即 `NaN`。
4. 剔除规则（逐条计数，不静默删除）：
   - 开始或结束时间不可解析 → 剔除；
   - 时长为负 → 剔除；
   - 时长 > 1440 分钟 → 剔除（明显异常/未归还）；
   - `ride_id` 缺失或为空 → 剔除；
   - 月内 `ride_id` 重复 → 保留首条。
5. 坐标处理：缺失或超出 NYC 边界框（40.45–41.10 / -74.35–-73.55）→ **坐标置空但保留记录**，
   避免无效坐标被画到地图上，同时不丢失骑行量。
6. 派生字段：`duration_minutes`、`start_date`、`start_hour`、`day_of_week`、`is_weekend`、`month_key`。
7. 结果追加写入 `data/processed/trips/month=YYYYMM/trips.parquet`（Snappy + 字典编码）。

**输出**

- `data/processed/trips/month=YYYYMM/trips.parquet`
- `reports/quality/{month}.json`：读入行数、保留行数、各剔除原因计数、留存率。

**实测首月（202512）**

| 指标 | 值 |
| --- | --- |
| 读入行数 | 2,091,620 |
| 保留行数 | 2,091,171 |
| 留存率 | 99.98% |
| 输出大小 | 104.5 MB |

---

## 第 4 步：装载与聚合（`load`）

**trips 装载**

- 按 20 万行一批 `executemany`，每批提交；
- 插入语句按方言生成：SQLite `INSERT OR IGNORE`、PostgreSQL `ON CONFLICT DO NOTHING`；
- 主键 `ride_id` 拦截跨月重复，装载后比对「尝试写入数」与「实际新增数」得到重复量；
- 每月写一条 `data_ingestion_logs`。

**PARQUET → 聚合表**

| 表 | 计算方式 |
| --- | --- |
| `stations` | 出发/到达分别聚合后外连接，坐标取中位数，名称取众数 |
| `daily_demand` | 站点 × 日 的出发/到达计数，再跨月合并 |
| `hourly_demand` | 只保留建模站点集合（出发量前 300）的 站点 × 日 × 小时 计数 |
| `monthly_statistics` | 每月骑行量、活跃站点、时长均值/中位数、会员/散客、车型、工作日/周末 |

建模站点集合由一遍轻量扫描（只读 `start_station_id` 一列）先算出来，
主循环里即时过滤，避免把全网 2000+ 站点 × 365 天 × 24 小时的中间网格堆进内存。

---

## 第 5 步：特征工程（`build_features`）

1. 对建模站点构造**稠密小时网格**（缺失小时补 0 需求）——因为「某小时没有骑行」本身就是有效信号。
2. 日历特征：`hour`、`dow`、`month`、`is_weekend`。
3. 滞后特征：`lag_1/2/3/24/48/168`。
4. 滚动特征：`roll_mean_3/24/168`。
5. 站点静态特征：`st_mean/st_std/st_max`，**只用训练期数据统计**。
6. 站点编码：只在训练集建映射，验证/测试集未出现过的站点编码为 `-1`。

所有滞后与滚动都以 `shift(1)` 为起点，目标小时自身不参与特征构造。

---

## 第 6 步：训练与评估（`train`）

见 `docs/model_methodology.md`。

---

## 第 7 步：报告（`evaluate`）

| 产物 | 内容 |
| --- | --- |
| `reports/data_quality_report.md` | 逐月清洗统计、剔除原因分布、留存率、字段缺失情况 |
| `reports/data_quality_summary.json` | 上述数据的机器可读版本 |
| `reports/model_evaluation.md` | 5 个模型的三套指标、分群误差、结论 |
| `reports/model_comparison.csv` | 模型对比表 |
| `reports/model_error_segments.csv` | 站点 / 时段 / 工作日-周末 误差拆解 |

---

## 失败处理原则

| 原则 | 说明 |
| --- | --- |
| 不让子模块拖垮主流程 | 天气数据获取失败只记录告警，不影响分析与预测 |
| 不静默丢数据 | 每条被剔除的记录都归入明确原因并计数 |
| 不为通过而降低标准 | 测试失败必须定位并修复，不允许删除断言或屏蔽异常 |
| 不虚构结果 | 报告中所有数值来自数据库或实际运行输出 |
