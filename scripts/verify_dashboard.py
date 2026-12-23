"""用 Streamlit 官方 AppTest 在真实数据库上逐页渲染六个页面。

这不是“导入模块”式的伪验证：AppTest 会真实执行页面代码（读数据库、画图、渲染组件），
任何未捕获异常都会记录在 `at.exception` 中。导出按钮不在此处点击（Streamlit 不能模拟下载），
导出功能由 `tests/test_reports.py` 与手工导出验证覆盖。

用法：
    python scripts/verify_dashboard.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest  # noqa: E402

PAGES = ["数据总览", "出行行为分析", "空间分析", "需求预测", "运营辅助分析", "报告中心"]


def check_page(page: str, timeout: float) -> dict:
    at = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=timeout)
    at.run()  # 首屏（数据总览）；AppTest 首次运行含组件扫描，不计入页面耗时
    t0 = time.time()
    at.radio[0].set_value(page).run()
    elapsed = round(time.time() - t0, 2)
    errors = [str(e.value) for e in at.exception]
    # 页面内兜底会用 st.error 输出，也视为异常
    st_errors = [e.value for e in at.error]
    return {
        "page": page,
        "ok": not errors and not st_errors,
        "render_seconds": elapsed,
        "exceptions": errors,
        "error_boxes": st_errors,
        "markdown_blocks": len(at.markdown),
        "charts": len(at.get("plotly_chart")) if hasattr(at, "get") else None,
        "metrics": len(at.metric),
        "dataframes": len(at.dataframe),
    }


def main() -> int:
    results = []
    for page in PAGES:
        print(f"渲染 {page} …", flush=True)
        try:
            results.append(check_page(page, timeout=300))
        except Exception as exc:  # noqa: BLE001
            results.append({"page": page, "ok": False, "exceptions": [f"{type(exc).__name__}: {exc}"]})
        r = results[-1]
        print(f"  {'OK ' if r['ok'] else 'FAIL'} {r.get('render_seconds')}s "
              f"charts={r.get('charts')} metrics={r.get('metrics')} tables={r.get('dataframes')}")
        for e in r.get("exceptions", []):
            print("   !", e[:300])

    payload = {"pages": results, "all_ok": all(r["ok"] for r in results)}
    out = ROOT / "reports" / "dashboard_check.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已写入 {out}｜总体：{'全部正常' if payload['all_ok'] else '存在异常'}")
    return 0 if payload["all_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
