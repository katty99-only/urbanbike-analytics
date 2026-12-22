# 测试报告

生成时间：2026-12-23T00:21:25+08:00

## 汇总

| 指标 | 数值 |
| --- | ---: |
| 用例总数 | 42 |
| 通过 | 42 |
| 失败 | 0 |
| 错误 | 0 |
| 跳过 | 0 |
| 总耗时（秒） | 4.71 |

运行命令：`python -m pytest -q tests`（逐用例结果见 `reports/test_results.json`）

## 用例明细

| 模块 | 用例 | 结果 | 耗时(s) |
| --- | --- | --- | ---: |
| tests | `test_clean_chunk_filters_and_flags` | PASS | 0.02 |
| tests | `test_duration_and_derived_columns` | PASS | 0.02 |
| tests | `test_legacy_column_mapping` | PASS | 0.07 |
| tests | `test_out_of_bbox_is_not_dropped_but_nulled` | PASS | 0.01 |
| tests | `test_db_not_ready_with_empty_db` | PASS | 0.11 |
| tests | `test_db_ready_with_seeded` | PASS | 0.02 |
| tests | `test_page_has_render[dashboard.pages.behavior]` | PASS | 0.00 |
| tests | `test_page_has_render[dashboard.pages.forecast]` | PASS | 0.00 |
| tests | `test_page_has_render[dashboard.pages.operations]` | PASS | 0.00 |
| tests | `test_page_has_render[dashboard.pages.overview]` | PASS | 0.00 |
| tests | `test_page_has_render[dashboard.pages.reports]` | PASS | 0.00 |
| tests | `test_page_has_render[dashboard.pages.spatial]` | PASS | 0.00 |
| tests | `test_page_modules_import[dashboard.components.charts]` | PASS | 0.16 |
| tests | `test_page_modules_import[dashboard.data]` | PASS | 0.02 |
| tests | `test_page_modules_import[dashboard.pages.behavior]` | PASS | 0.01 |
| tests | `test_page_modules_import[dashboard.pages.forecast]` | PASS | 0.01 |
| tests | `test_page_modules_import[dashboard.pages.operations]` | PASS | 0.01 |
| tests | `test_page_modules_import[dashboard.pages.overview]` | PASS | 0.01 |
| tests | `test_page_modules_import[dashboard.pages.reports]` | PASS | 0.01 |
| tests | `test_page_modules_import[dashboard.pages.spatial]` | PASS | 0.01 |
| tests | `test_page_modules_import[dashboard.theme]` | PASS | 2.02 |
| tests | `test_build_aggregates_from_parquet` | PASS | 0.62 |
| tests | `test_insert_and_query` | PASS | 0.02 |
| tests | `test_primary_key_prevents_duplicate` | PASS | 0.02 |
| tests | `test_seeded_aggregates` | PASS | 0.02 |
| tests | `test_tables_created` | PASS | 0.01 |
| tests | `test_calendar_features` | PASS | 0.01 |
| tests | `test_dense_hourly_grid` | PASS | 0.04 |
| tests | `test_feature_columns_include_calendar_and_lags` | PASS | 0.04 |
| tests | `test_lag_features_use_only_past` | PASS | 0.28 |
| tests | `test_baseline_learns_station_level_mean` | PASS | 0.01 |
| tests | `test_metrics_values` | PASS | 0.02 |
| tests | `test_station_static_features_from_train_only` | PASS | 0.01 |
| tests | `test_time_split_is_chronological` | PASS | 0.01 |
| tests | `test_load_model_returns_version_matching_metadata` | PASS | 0.93 |
| tests | `test_metadata_contains_required_fields` | PASS | 0.00 |
| tests | `test_missing_feature_raises` | PASS | 0.01 |
| tests | `test_predict_frame_shape_and_columns` | PASS | 0.01 |
| tests | `test_prediction_correlation_with_history` | PASS | 0.01 |
| tests | `test_predictions_are_finite_and_non_negative` | PASS | 0.02 |
| tests | `test_build_pdf_report` | PASS | 0.11 |
| tests | `test_build_quality_reports` | PASS | 0.02 |

所有用例通过，无失败项。

## 覆盖范围

| 层次 | 文件 | 说明 |
| --- | --- | --- |
| 数据 | `tests/test_cleaning.py` | 字段映射、时间解析、缺失值、重复、坐标、时长规则 |
| 数据库 | `tests/test_database.py` | 建表、导入、主键约束、重复导入、聚合 |
| 特征 | `tests/test_features.py` | 滞后/滚动构造、时间顺序、数据泄漏检查 |
| 模型 | `tests/test_models.py` | 基线、指标、时间切分、站点静态特征 |
| 推理 | `tests/test_predict.py` | 真实模型加载、特征对齐、预测有效性、可重复性 |
| 报表 | `tests/test_reports.py` | 质量汇总、报告生成、导出 |
| 看板 | `tests/test_dashboard.py` | 数据层取数与页面模块可导入 |

## 说明

- 用例使用合成样本或明确标记的小样本，不依赖 4600 万行全量库，保证可在干净环境复跑；
- `tests/test_predict.py` 直接读取 `artifacts/models/` 的真实训练产物，缺产物时跳过并标注 SKIP；
- 全量数据链路的真实验证记录见 `docs/development_log.md` 与 `reports/` 下的实测日志。
