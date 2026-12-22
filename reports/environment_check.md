# 环境检查报告（阶段 0）

- 检查时间：2026-12-22
- 项目根目录：`D:\项目制作\UrbanBike-Analytics`
- 执行主机：LAPTOP-PLDKPOSP（Windows 11 家庭中文版 10.0.22631）

## 1. 操作系统与硬件

| 项目 | 实测值 |
| --- | --- |
| 操作系统 | Microsoft Windows 11 家庭中文版（Build 10.0.22631） |
| CPU | 12th Gen Intel(R) Core(TM) i5-1240P |
| 内存 | 15.7 GB |
| Shell | PowerShell 7.6.4（Bash 在本机不可用） |

## 2. Python 环境

| 项目 | 实测值 |
| --- | --- |
| Python 解释器 | `D:\项目制作\UrbanBike-Analytics\.venv\Scripts\python.exe` |
| Python 版本 | 3.11.5（`py -3.11`） |
| pip 版本 | 26.3.1 |
| 虚拟环境 | 项目内 `.venv`（已创建，隔离于系统环境） |

### 已安装关键依赖（实测 `pip list`）

| 包 | 版本 | 用途 |
| --- | --- | --- |
| pandas | 3.1.2 | 数据处理 |
| numpy | 2.4.6 | 数值计算 |
| pyarrow | 26.0.1 | Parquet 读写 |
| scikit-learn | 1.9.1 | 线性回归、随机森林、指标 |
| xgboost | 3.2.0 | 梯度提升模型 |
| lightgbm | 4.7.0 | 梯度提升模型 |
| streamlit | 1.69.0 | Web 可视化平台 |
| plotly | 7.2.0 | 交互图表 |
| SQLAlchemy | 2.1.10 | ORM / 数据库访问 |
| psycopg2-binary | 2.9.13 | PostgreSQL 驱动（本轮未启用） |
| requests | 2.34.2 | 官方数据抓取、天气 API |
| PyYAML | 6.0.5 | 配置加载 |
| python-dotenv | 1.2.4 | 环境变量 |
| pytest | 9.2.0 | 自动化测试 |
| reportlab | 5.1.3 | PDF 报告导出 |
| matplotlib | 3.11.2 | 静态图 |
| tqdm | 4.70.2 | 进度条 |

五个预测算法依赖全部可用，无缺失算法。

## 3. Git

| 项目 | 实测值 |
| --- | --- |
| Git | 2.56.0.windows.4 |
| 状态 | 已安装，仓库在阶段 J 初始化 |

## 4. PostgreSQL

| 检查项 | 结果 |
| --- | --- |
| `psql` 客户端 | 未安装 |
| PostgreSQL 服务 | 无 `postgresql*` 服务 |
| 127.0.0.1:5432 端口 | 不可达（False） |

**结论与处理**：本机未部署 PostgreSQL。按照总指令「不能因为数据库配置问题导致整个项目停止」的要求，本项目采用 **SQLite 作为可验证的本地后端**，数据库访问层通过 SQLAlchemy 统一抽象，并保留 `URBANBIKE_DB_URL` 环境变量可直接切换到 PostgreSQL。数据库差异会在 `docs/architecture.md`、`README.md`、`docs/known_limitations.md` 中如实记录。

## 5. 磁盘空间

| 盘符 | 已用 | 可用 |
| --- | --- | --- |
| C: | 102.2 GB | 17.8 GB |
| D: | 200.1 GB | 137.1 GB |

**决策**：项目与全部数据放在 D 盘（可用 137.1 GB），满足 12 个月原始数据（约 5 GB）+ 中间 Parquet + 数据库的实际需求。C 盘仅 17.8 GB，不用于存放数据。

## 6. 网络与官方数据页面

| 检查项 | 结果 |
| --- | --- |
| `https://citibikenyc.com/system-data` | HTTP 200 可达 |
| `https://citibikenyc.com/data-sharing-policy` | HTTP 200 可达 |
| S3 官方数据桶 `s3.amazonaws.com/tripdata` | 可达（ListObjectsV2 分页可用） |
| 数据对象命名 | `YYYYMM-citibike-tripdata.zip`，Jersey City 为 `JC-YYYYMM-...`，必须排除 |

**实测带宽问题与解决方案**：从本机直连 S3 下载速度仅 0.03–0.25 MB/s（含 8 并发、区域端点 `s3.us-east-1.amazonaws.com` 均无改善），12 个月合计约 5 GB 无法在本机直连完成。因此采用「云端中转」方案：由可访问 S3 的高速节点下载官方原始 ZIP，再经内容分发链接回传本机落盘。原始文件本身仍为 Citi Bike 官方发布对象，未做任何内容修改，SHA256 与官方对象一致，并在数据来源清单中记录。

## 7. 数据窗口自动解析

| 项目 | 结果 |
| --- | --- |
| 最新已发布完整月份 | 2026-11 |
| 排除的当前未完成月份 | 2026-12 |
| 数据窗口（连续 12 个完整月） | 2025-12-01 ~ 2026-11-30 |
| 城市范围 | NYC（排除 `JC-` 前缀） |
| 记录文件 | `data/source_window.json` |

## 8. 目录与项目独立性

- 项目目录 `D:\项目制作\UrbanBike-Analytics` 为**新建独立目录**。
- 同级已有目录 `D:\项目制作\简历`、`D:\项目制作\customer-churn-system` 未被读取或修改。
- 目录结构按总指令建立：`data/{raw,staging,processed,sample,external}`、`src/{ingestion,processing,database,analysis,features,models,evaluation,reporting}`、`dashboard/{pages,components}`、`tests`、`configs`、`scripts`、`reports`、`docs`、`artifacts`。

## 9. 阶段 0 结论

| 检查项 | 结论 |
| --- | --- |
| Python / pip / 虚拟环境 | 通过 |
| 依赖完整性（含 5 类模型） | 通过 |
| Git | 通过（仓库延后初始化） |
| PostgreSQL | 不通过 → **SQLite 回退方案启用** |
| 磁盘空间 | 通过（D 盘 137.1 GB） |
| 官方数据可达性 | 通过（本机带宽受限，走中转方案） |
| 数据窗口解析 | 通过（202512–202611） |

阶段 0 验收通过，进入阶段 1（官方数据获取）。
