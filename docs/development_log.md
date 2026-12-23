# 开发日志

记录真实的开发过程：做了什么、遇到什么问题、怎么解决的。按时间顺序，由早到晚。

---

## 2026-12-22

### 阶段 0：环境检查

**做了什么**
- 检查操作系统、Python、pip、Git、PostgreSQL、磁盘、网络。
- 在 `D:\项目制作\UrbanBike-Analytics` 建立**独立项目目录**（同级已有 `简历`、`customer-churn-system`，未触碰）。
- 创建 `.venv`（Python 3.11.5），安装 pandas / numpy / pyarrow / scikit-learn / xgboost / lightgbm / streamlit / plotly / SQLAlchemy / psycopg2-binary / requests / PyYAML / python-dotenv / pytest / reportlab / matplotlib / tqdm。
- 生成 `reports/environment_check.md`。

**发现的问题**

| 问题 | 处理 |
| --- | --- |
| PostgreSQL 未安装，5432 端口不可达 | 按预案回退 SQLite，保留 `URBANBIKE_DB_URL` 切换能力 |
| C 盘只剩 17.8 GB | 项目与数据全部放 D 盘（可用 137.1 GB） |
| 本机到 Citi Bike 官方 S3 带宽极低（0.03–0.25 MB/s） | 改走中转链路（见阶段 B） |

### 阶段 B：数据获取

**做了什么**
- 实现 `src/ingestion/download.py`：S3 `ListObjectsV2` 分页发现、窗口解析、断点续传、SHA256、ZIP 校验、清单增量落盘。
- 自动解析窗口：`202512` ~ `202611`，排除未完成的 `202612` 与 `JC-`（Jersey City）。
- 12 个月原始 ZIP（合计约 5.6 GB）全部获取并落盘 `data/raw/`。

**遇到的真实问题与解决**

1. **官网页面无法直接解析**
   官网 `system-data` 页面是前端渲染，抓 HTML 拿不到下载列表。
   → 改用 S3 REST `ListObjectsV2` 接口分页列举对象，用正则 `^\d{6}-citibike-tripdata\.zip$` 过滤，
   同时天然排除 `JC-` 前缀。

2. **本机直连 S3 带宽不足**
   单连接 0.03–0.25 MB/s，试过 8 并发 / 4 并发、全局端点 `s3.amazonaws.com`、
   `tripdata.s3.amazonaws.com`、区域端点 `s3.us-east-1.amazonaws.com`，最快 0.22 MB/s，
   多次卡死在 10–50 MB。5 GB 数据在本机直连不可行。
   → 改为：由高带宽节点下载**同一个官方对象**，再经内容分发链接回传本机落盘。
   文件内容未做任何修改，落盘后重新计算 SHA256 与 ZIP 完整性，
   并在 `reports/data_source_manifest.json` 中如实记录传输路径。

3. **中转节点上的串行下载被单月限速**
   串行下载时个别月份掉到 20–30 KB/s，按 1 GB 计算要十几小时。
   → 下载脚本加上 `--speed-limit 400000 --speed-time 20`，低速连接自动断开重试；
   改为多月份并行（6 路）后总吞吐从 3 MB/s 提升到 28 MB/s，12 个月全部完成。

4. **`curl -I` 对分发链接返回 404**
   链接只对 `GET` 生效，`HEAD` 返回 404，导致大小校验误判。
   → 不再用 `HEAD` 取大小，改用已知的官方 `Content-Length` 比对。

5. **本机下载脚本漏了 User-Agent**
   分发链接对空 UA 返回 302 跳转链，最终 404，文件写成 0 字节。
   → 请求统一带浏览器 UA，并加 `-C -` 断点续传。

6. **断点续传残留文件**
   早期中断留下多个 `.part` 文件，重下时被误当作已有进度。
   → 下载前清理 `.part`，改为「目标大小比对 + 断点续传」双保险。

### 阶段 C：数据清洗

**做了什么**
- 实现 `src/processing/clean.py`：分块读取、两套历史字段别名映射、异常计数、月内去重、
  坐标越界置空、Parquet 分区输出。

**遇到的真实问题与解决**

1. **时间过滤后布尔掩码索引错位**
   先按时间剔除行、再用原索引做掩码，会把错误的行置空。
   → 每个剔除步骤后 `reset_index(drop=True)`，重新计算掩码。

2. **pandas 3 的链式赋值告警**
   `df[~too_long]` 在 pandas 3 下触发告警。
   → 统一改为 `df = df[~mask].reset_index(drop=True)`。

3. **pandas 4 弃用告警**
   `Series.dt.dayofweek` 被标记弃用。
   → 全项目改为 `Series.dt.day_of_week`（3 处：清洗、特征、测试）。

**实测清洗结果**（留存率均在 99.9% 以上，剔除原因逐项计数）

| 月份 | 读入行数 | 保留行数 | 留存率 |
| --- | --- | --- | --- |
| 202512 | 2,091,620 | 2,091,171 | 99.98% |
| 202601 | 1,815,733 | 1,815,733 | 100.00% |
| 202602 | 1,219,444 | 1,218,837 | 99.95% |
| 202603 | 2,945,062 | 2,945,062 | 100.00% |
| 202604 | 3,860,371 | 3,859,605 | 99.98% |
| 202605 | 4,693,972 | 4,693,477 | 99.99% |
| 202606 | 5,384,468 | 5,383,239 | 99.98% |
| 202607 | 4,993,137 | 4,992,008 | 99.98% |

### 阶段 D：数据库

**做了什么**
- 8 张表：`trips` / `stations` / `hourly_demand` / `daily_demand` / `monthly_statistics` /
  `model_experiments` / `prediction_results` / `data_ingestion_logs`。
- 方言适配：`INSERT OR IGNORE` vs `ON CONFLICT DO NOTHING`、
  `BigInteger().with_variant(Integer, "sqlite")`。

**遇到的真实问题与解决**

1. **`sqlite3.ProgrammingError: type 'NAType' is not supported`**
   首次装载 202512 直接失败。原因：pandas 的 `string` 扩展类型缺失值是 `pd.NA`，
   `DataFrame.where(pd.notna(df), None)` 并不会把它换成 `None`，绑参时 sqlite3 不认。
   → 新增 `_sqlite_safe()`：时间列转 Python `datetime`、其余列 `astype(object)` 后再替换缺失值。
   补齐后再次装载成功。

2. **`KeyError: "Label(s) ['ride_id'] do not exist"`**
   5 个月装载完成后构建聚合表时报错。原因：`build_aggregates` 的列选择里没有 `ride_id`，
   但聚合里用 `("ride_id", "size")` 计数。
   → 计数改用必然存在的 `started_at` / `ended_at`。

3. **测试没抓到上面这个缺陷**
   原来的数据库测试用「直接插入种子数据」的方式，绕过了「从真实 Parquet 聚合」这条路径，
   所以缺陷漏到了真实运行。
   → 新增端到端用例 `test_build_aggregates_from_parquet`：写一个最小 Parquet 分区，
   直接调用 `build_aggregates`，断言站点/日/小时/月四张表的行数与合计值。

4. **千万行逐行插入随表增长急剧变慢**
   带 3 个二级索引插入时，随表体积增大速率从约 6 万行/秒退化到不足 1.5 万行/秒。
   → 新增 `scripts/bulk_load.py`：装载前 `DROP` 掉 3 个二级索引（只保留主键保证去重），
   装载完成后一次性 `CREATE INDEX` 并 `ANALYZE`。

5. **跨月重复 ride_id 确实存在**
   装载 202605 时「尝试写入 4,693,972 行 / 实际新增 4,693,477 行」，即 495 条跨月重复被主键拦截。
   这正是清洗阶段不在内存里维护千万级 ID 集合、而交给数据库唯一约束兜底的理由。

### 阶段 D：数据库（续）：12 个月全量装载

**口径**：12 个月清洗后 46,041,589 行，入库 46,041,094 行（主键去重 495 条跨月重复 ride_id）。
DB 文件 11.0 GB（含 `monthly_statistics`/`daily_demand`/`hourly_demand` 与 2 个二级索引）。

**遇到的真实问题与解决（第二批）**

6. **`sqlalchemy.exc.StatementError: cannot convert float NaN to integer`（写 stations 表）**
   报错列是 `first_seen`/`last_seen` 的 `NaT`。根因很隐蔽：
   `_sqlite_safe()` 里用列表给 DataFrame 列赋值（`out[c] = [None, Timestamp(...), ...]`），
   pandas 会**重新推断 dtype**，含 `Timestamp` + `None` 的列表被推断成 `datetime64`，
   `None` 又被还原成 `NaT`，于是绑参时 SQLite 方言对 `NaT` 做 `int()` 抛错。
   → 改为 `pd.Series(vals, index=df.index, dtype="object")` 强制 object dtype。
   修复后 stations/daily/hourly/monthly 四张表全部写入成功。

7. **装载后期速率衰减（5M 行从 194s 拖到 249s）**
   主键 B 树随表增大，随机页写入变多。
   → 每批 20 万行在内存里按 `ride_id` 排序后再 `executemany`，插入变为近似顺序追加，
   202608 回到 5.24M 行 / 220s。

8. **索引重建时间远超预期**
   46M 行上 `CREATE INDEX ix_trips_start_station` 超过 20 分钟仍未完成（该列是字符串、重复度高、随机分布）。
   → 只保留 `ix_trips_month_key` 与 `ix_trips_started_at`（这两个是分析查询真正用到的），
   放弃该索引并把结论写进 `docs/known_limitations.md`，不在磁盘上做低收益的长任务。

9. **仪表盘不可能每次开页都扫 4600 万行**
   `GROUP BY hour` 这类查询单次 60–90 秒，`ORDER BY random() LIMIT 20000` 更慢。
   → 两条改造：
   - 计数/均值/结构类指标改读 `monthly_statistics` / `daily_demand` / `stations`（聚合表）；
   - 明细型分析（小时分布、星期分布、用户对比、时长分布、OD、网格）由
     `python -m scripts.build_analysis_cache` 固化成 `reports/analysis/*.csv`，
     网站与报告共用同一份缓存，并校验「月份数 + 明细行数」判断缓存是否过期。
   整体中位数需要全表排序，改为 `reports/aggregate_summary.json` 快照
   （`python -m scripts.build_kpi_snapshot`），快照与库不一致时自动退回实时计算。

10. **`build_feature_frame()` 被用错误的参数名调用**
    训练入口传 `station_limit=`，函数签名是 `station_ids=`，直接 `TypeError`。
    → 训练改为先 `station_ids_for_modeling(limit)` 再传入站点列表。

### 阶段 E–H：分析、训练、网站与测试（2026-12-22 夜）

11. **`duration_histogram` 把明细当直方图写盘 → 1.24 GB CSV**
    早期实现在 pandas 侧对 4600 万行分桶后直接返回明细（带 `bucket` 列），缓存写出来是 1.24 GB。
    → 改为 SQL 侧 `GROUP BY user_type, bucket` 只返回计数，文件降到 1.6 KB，
    并补 `bin_left/bin_right` 便于画图；`analysis_report.fig_duration` 同步改读 `trips` 列。

12. **`_persist_predictions` 用 `prediction_results.c_model_version`**
    正确写法是 `prediction_results.c.model_version`。训练跑完 5 个模型后才在落库这一步崩，
    浪费一轮 5 分钟训练。→ 修正后重跑，写入 5×120,000 行。

13. **天气缓存 JSON 序列化失败**
    `weather_payload()` 里 `date` 与 numpy 标量无法 `json.dumps`，抛
    `Object of type date is not JSON serializable`，导致整轮缓存构建在最后一步中断。
    → 新增 `_to_jsonable()` 递归转换（date/datetime/Timestamp → ISO 字符串，numpy 标量 → 原生类型）。

14. **`_db_signature()` 用 `COUNT(*) FROM trips` 判断缓存是否过期**
    4600 万行 SQLite 冷缓存计数要 60–120 秒，而 `is_fresh()` 在每次读缓存时都会调用。
    → 改读 `monthly_statistics`（12 行）的 `COUNT(*)` 与 `SUM(total_trips)`，毫秒级且同样敏感。

15. **`dashboard.db_ready()` 同样用 `COUNT(*)` 探测**
    首屏打开要 2–3 分钟。→ 改读 `monthly_statistics` 合计，无聚合表时才退化为 `SELECT 1 FROM trips LIMIT 1`。

16. **plotly 7 移除了 `px.scatter_mapbox` / `go.Scattermapbox` / `layout.mapbox`**
    空间分析页直接 `AttributeError`。→ 改为 `px.scatter_map` / `go.Scattermap` / `layout.map`，
    并保留 `getattr` 回退，兼容旧版本。

17. **`change_pct` 用了 `pd.NA` 导致整列 object**
    `(a-b)/b.replace(0, pd.NA)*100` 在 pandas 3 下退化为 object dtype，
    运营页 `nlargest` 报 `Column 'change_pct' has dtype object`。→ 改为 `numpy.where` + `float64`。

18. **`scripts/verify_consistency.py` 直接运行报 `ModuleNotFoundError: src`**
    脚本以文件方式执行时项目根不在 `sys.path`。→ 脚本内插入 `parents[1]` 到 `sys.path`。

19. **一致性校验的“期望值”本身写错了**
    首轮 7 项里 4 项 FAIL，排查后确认不是数据错误，而是口径没对齐：
    聚合表由 Parquet（46,041,589 行）汇总，明细表按 `ride_id` 主键去重（46,041,094 行），
    差额恰为 495 条跨月重复；其中 14 条缺到达站点，故到达量差额是 481。
    另有 `hourly_demand` 覆盖 13 个月（`202512` 文件里含 135 条 11 月末骑行）。
    → 把校验改成“可解释的等式”，把 495/481/13 个月写进 `note`，
    既不放宽到“随便差不差都算过”，也不再误报。
    结果存 `reports/consistency_check.json`。

20. **Git 首次暂存的两个坑**
    - `git add -A | Select-Object -First 5` 会让上游 git 被管道提前终止，暂存只做了一半；
    - `git rm -r --cached .` 在有未提交内容时会拒绝执行，需 `-f`。
    → 统一改成不接管道、必要时 `-f`，并逐组 `git add` 生成分阶段提交历史。

21. **`.gitignore` 漏项**
    `*.db-shm`（WAL 共享内存）、`artifacts/models/*.txt`（LightGBM 2.3 MB 文本模型）、
    `reports/analysis/`（可重建缓存）都没忽略。→ 补齐后仓库内最大文件 22 KB。

22. **测试污染了真实 KPI 快照 → 首屏 156 秒**
    `tests/test_database.py::test_build_aggregates_from_parquet` 把 `processed_dir` 指向了
    临时目录，却没管 `build_aggregates()` 内部写 `reports/aggregate_summary.json` 的那一行，
    于是每跑一次测试，真实的 KPI 快照就被 1 个月 / 2 个站点的样例数据覆盖。
    `overview.overall_summary()` 校验快照发现合计不符 → 回退实时计算 →
    `SELECT ... ORDER BY duration_minutes LIMIT 1 OFFSET count/2` 在 4600 万行上耗时
    **156 秒**，这就是“行为页 3 分钟”的真正原因（cProfile 里 204 秒都是 AppTest 在等脚本跑完）。
    → `build_aggregates(months, summary_path=None)` 增加可指定落盘路径，测试传 `tmp_path`；
    并用 SHA256 前后比对确认测试不再改动真实快照；重跑 `scripts/build_kpi_snapshot.py`（157 秒）
    重建快照后，`overall_summary()` 从 156 秒降到 **1.3 秒**，六页首屏 1.3–3.5 秒。

23. **AppTest 的耗时不能当作页面性能**
    排查过程中发现 `local_script_runner.require_widgets_deltas` 里有 18 万次 `time.sleep(0.001)`，
    累计 204 秒——那是测试框架在轮询脚本是否结束，不是页面代码慢。
    → `scripts/verify_dashboard.py` 改为只统计“页面切换”那一次 `run()` 的耗时，
    并另存 `render_seconds` 字段，避免把框架开销算到应用头上。


24. **`dashboard/pages/` 目录会被 Streamlit 当成多页应用**
    只要页面脚本放在 `pages/` 下，Streamlit 就会在侧边栏自动生成一套英文导航（app / overview /
    behavior …），和自己写的中文 `radio` 导航重复。
    → 目录改名为 `dashboard/views/`，导入语句同步替换。顺带发现 `Rename-Item` 对该目录报
    “Cannot rename… path or device name”，改用 `[System.IO.Directory]::Move()` 才成功。

25. **`SELECT DISTINCT month_key FROM trips` 会多算一个月**
    月初文件里夹带少量上月末的骑行（202511 共 135 行），按 `DISTINCT` 取月份会让侧边栏显示
    “202512 ~ 202611（13 个月）”。
    → `dashboard/data.py::months()` 改为优先读 `monthly_statistics`（12 行），并对 `trips` 兜底。

26. **月份被当成数字画在横轴上**
    `monthly` 缓存里的 `month` 是 `202512` 这样的整数，直接喂给 Plotly 会得到 `202.52k` 的数值轴；
    再改成 `"2025-12"` 字符串后又被解析成日期，显示英文 `Jan 2026`。
    → 统一转成 `YYYY-MM` 标签，并显式设置 `tickformat="%Y-%m"`、`dtick="M2"`、`tick0="2025-12-01"`，
    刻度既对齐数据首月，又不会在窄屏堆叠。

27. **Markdown 语法写进 HTML 卡片不会生效**
    `note()` / `warn()` 输出的是 `<div>`，里面写 `**仅代表需求强度**` 会原样显示星号。
    → HTML 内的强调一律去掉 `**`，需要加粗的直接用 CSS 类。

28. **在线地图底图依赖外部瓦片服务**
    本机 `fetch('https://tile.openstreetmap.org/...')` 与 Carto 瓦片均返回 `Failed to fetch`，
    Plotly `scatter_map` 只剩空白底与版权署名（页面无报错，容易误判为代码 bug）。
    → 空间页新增「底图模式」切换：`离线坐标图` 用同一份经纬度画等比例散点与 OD 连线，
    完全不依赖外部服务；README 与 `known_limitations.md` 3.5 均已说明。

29. **截图宽 1067 而视口 711 曾让人以为是横向溢出**
    内置浏览器 `screenshot({full:true})` 会按整页高度拼接，且带 1.5 倍缩放；同时 Streamlit 在
    窄屏下把侧栏改成浮层，主内容被压在下层，看起来像“左侧被裁”。
    → 用 `scrollWidth == clientWidth` 判定并没有真实横向溢出；截图统一改为折叠侧栏后的视口截图。

### 阶段 I–J

见 `PROJECT_PROGRESS.md`：GitHub 公开仓库 `katty99-only/urbanbike-analytics` 已发布（main 分支）。

### 阶段 K：全站 UI/UX 视觉升级

30. **改了 CSS 但页面没变 —— 是进程没重启，不是选择器写错**
    Streamlit 已加载的模块不会热更新，`dashboard/ui/styles.py` 的改动只有在重启进程后才生效；
    中间一度误判为“选择器被覆盖”，浪费了一轮排查。
    → 规则固化：改样式 / 改模块级变量后必须 `Stop-Process python` 再启动，然后才截图验证。

31. **Streamlit 1.69 的 radio DOM 与旧版不同，`:checked` 完全无效**
    导航结构是 `stRadio → stRadioGroup → div → label[data-testid="stRadioOption"]`，
    选中态落在 label 与父 div 的 `data-selected="true"` 上，圆点是 `div > div:first-child`。
    → 隐藏圆点用 `label[data-testid="stRadioOption"] > div > div:first-child{display:none}`；
    图标用 `label::before` + `mask-image` + `background-color: currentColor`，颜色随选中态自动变。

32. **截图截到了“上一页的内容 + 新页的标题”**
    Streamlit 切换页面时是流式 patch DOM，`.ub-head h1` 已经变成新页名时，下面的区块还是旧页的，
    因此只等 h1 会截到过渡帧。
    → 额外等待“新页首个区块标题出现” + `stStatusWidget` 消失 + 4 秒缓冲；
    每页再各截首屏与中段两张，避免只验收了第一屏。

33. **横向条形图的数值标签显示 `NaN`，且长数字被画布裁掉**
    `text` 传成了类别列（站名），配合 `texttemplate="%{text:.1f}"` 得到 NaN；
    改用紧凑单位后 `165,791` 仍会超出绘图区。
    → `text=df[y]`（数值列），横向默认格式 `.4~s`（显示 `165.8k`），右侧留 58px，悬停仍给精确值。

34. **数值轴 `~s` 会把 0.5 显示成 `500m`**
    SI 前缀的 milli 让“日均需求 0.6 次”的图看起来像 500 的量级。
    → `thousands()` 按量级选格式：`<10` 用 1 位小数、`<1000` 用整数、其余才用 SI 紧凑单位。

35. **390px 下侧栏把内容挤成 120px，且折叠按钮根本不存在**
    侧栏固定 `min-width/max-width: 268px`，在 390 视口里把主区压到 122px；同时 1.69 的窄屏
    折叠控件不在侧栏内，用户无法打开导航。
    → 放弃“抽屉”方案，改为 ≤760px 时 `stAppViewContainer` 纵向排列：侧栏变顶部横排胶囊导航，
    `stMain` 设 `position: static` 回到正常流并占满宽度；同时把 `initial_sidebar_state` 改为 `auto`。
    踩坑点：只改 `flex-direction` 不够，`stMain` 默认是绝对定位，会从 y=0 开始被顶部导航盖住，
    必须同时 `position: static !important`。

36. **内嵌 Markdown 报告把 h1 渲染成 2em，和全站字号断层**
    `st.markdown(model_evaluation.md)` 的标题走浏览器默认样式。
    → 给页头 h1 加 `.page-title`、区块 h3 加 `.sec-title`，再用
    `[data-testid="stMarkdownContainer"] h1:not(.page-title)` 精确收紧正文标题与表格样式，
    避免误伤全局标题。

37. **`st.select_slider` 在 1.69 里不是 `stSelectSlider`**
    它渲染为 `[data-testid="stSlider"]`，内部是隐藏的 `input[type=range]`（`value` 是索引，
    `aria-valuetext` 才是真实档位）。回归脚本一开始按 `stSelectSlider` 定位，直接超时。
    → 统一用 `[data-testid="stSlider"] input[type="range"]` + `aria-valuetext` 断言档位变化。

