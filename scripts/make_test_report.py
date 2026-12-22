"""运行 Pytest 并生成真实测试报告。

产物：
* `reports/test_results.json`：逐用例结果（名称、结果、耗时、失败信息）
* `reports/test_report.md`：汇总报告

不修改任何测试标准，只做“运行 + 如实记录”。失败用例会原样写进报告，不隐藏。
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"


def run_pytest(targets: list[str] | None = None) -> Path:
    xml_path = Path(tempfile.gettempdir()) / "urbanbike_junit.xml"
    if xml_path.exists():
        xml_path.unlink()
    cmd = [sys.executable, "-m", "pytest", "-q", "--junit-xml", str(xml_path), *(targets or ["tests"])]
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    print(proc.stdout[-4000:])
    if proc.returncode not in (0, 1):  # 1 = 有失败用例，仍可解析
        print(proc.stderr[-2000:], file=sys.stderr)
    if not xml_path.exists():
        raise RuntimeError("Pytest 未生成 JUnit 报告，无法汇总")
    return xml_path


def parse(xml_path: Path) -> dict:
    root = ET.parse(xml_path).getroot()
    suites = root.findall("testsuite") or [root]
    cases = []
    for suite in suites:
        for case in suite.findall("testcase"):
            status = "passed"
            detail = ""
            for tag in ("failure", "error", "skipped"):
                node = case.find(tag)
                if node is not None:
                    status = {"failure": "failed", "error": "error", "skipped": "skipped"}[tag]
                    detail = (node.get("message") or node.text or "").strip()
                    break
            cases.append({
                "name": case.get("name"),
                "classname": case.get("classname"),
                "status": status,
                "duration_s": round(float(case.get("time") or 0), 3),
                "detail": detail[:800],
            })
    summary = {"passed": 0, "failed": 0, "error": 0, "skipped": 0}
    for c in cases:
        summary[c["status"]] += 1
    summary["total"] = len(cases)
    summary["duration_s"] = round(sum(c["duration_s"] for c in cases), 2)
    return {"summary": summary, "cases": cases}


def write_reports(result: dict) -> None:
    REPORTS.mkdir(exist_ok=True)
    payload = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "command": "python -m pytest -q tests",
        "python": sys.version.split()[0],
        **result,
    }
    (REPORTS / "test_results.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    s = result["summary"]
    lines = [
        "# 测试报告",
        "",
        f"生成时间：{payload['generated_at']}",
        "",
        "## 汇总",
        "",
        "| 指标 | 数值 |",
        "| --- | ---: |",
        f"| 用例总数 | {s['total']} |",
        f"| 通过 | {s['passed']} |",
        f"| 失败 | {s['failed']} |",
        f"| 错误 | {s['error']} |",
        f"| 跳过 | {s['skipped']} |",
        f"| 总耗时（秒） | {s['duration_s']} |",
        "",
        "运行命令：`python -m pytest -q tests`（逐用例结果见 `reports/test_results.json`）",
        "",
        "## 用例明细",
        "",
        "| 模块 | 用例 | 结果 | 耗时(s) |",
        "| --- | --- | --- | ---: |",
    ]
    for c in sorted(result["cases"], key=lambda x: (x["classname"] or "", x["name"] or "")):
        module = (c["classname"] or "").split(".")[0]
        mark = {"passed": "PASS", "failed": "FAIL", "error": "ERROR", "skipped": "SKIP"}[c["status"]]
        lines.append(f"| {module} | `{c['name']}` | {mark} | {c['duration_s']:.2f} |")

    bad = [c for c in result["cases"] if c["status"] in ("failed", "error")]
    if bad:
        lines += ["", "## 失败明细", ""]
        for c in bad:
            lines += [f"### `{c['classname']}::{c['name']}`", "", "```", c["detail"], "```", ""]
    else:
        lines += ["", "所有用例通过，无失败项。", ""]

    lines += [
        "## 覆盖范围",
        "",
        "| 层次 | 文件 | 说明 |",
        "| --- | --- | --- |",
        "| 数据 | `tests/test_cleaning.py` | 字段映射、时间解析、缺失值、重复、坐标、时长规则 |",
        "| 数据库 | `tests/test_database.py` | 建表、导入、主键约束、重复导入、聚合 |",
        "| 特征 | `tests/test_features.py` | 滞后/滚动构造、时间顺序、数据泄漏检查 |",
        "| 模型 | `tests/test_models.py` | 基线、指标、时间切分、站点静态特征 |",
        "| 推理 | `tests/test_predict.py` | 真实模型加载、特征对齐、预测有效性、可重复性 |",
        "| 报表 | `tests/test_reports.py` | 质量汇总、报告生成、导出 |",
        "| 看板 | `tests/test_dashboard.py` | 数据层取数与页面模块可导入 |",
        "",
        "## 说明",
        "",
        "- 用例使用合成样本或明确标记的小样本，不依赖 4600 万行全量库，保证可在干净环境复跑；",
        "- `tests/test_predict.py` 直接读取 `artifacts/models/` 的真实训练产物，缺产物时跳过并标注 SKIP；",
        "- 全量数据链路的真实验证记录见 `docs/development_log.md` 与 `reports/` 下的实测日志。",
        "",
    ]
    (REPORTS / "test_report.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"已写入 {REPORTS / 'test_report.md'} 与 {REPORTS / 'test_results.json'}")
    print(f"结果：{s}")


def main() -> None:
    targets = sys.argv[1:] or None
    write_reports(parse(run_pytest(targets)))


if __name__ == "__main__":
    main()
