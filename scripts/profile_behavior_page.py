"""定位“出行行为分析”页的慢调用：用 cProfile 记录单页渲染。

用法：
    python scripts/profile_behavior_page.py
输出：
    reports/profile_behavior.txt（累计耗时前 25 项）
"""
from __future__ import annotations

import cProfile
import io
import pstats
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest  # noqa: E402


def run_once() -> float:
    at = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=900)
    at.run()  # 首屏：数据总览
    t0 = time.time()
    at.radio[0].set_value("出行行为分析").run()
    return time.time() - t0


def main() -> None:
    prof = cProfile.Profile()
    prof.enable()
    elapsed = run_once()
    prof.disable()

    s = io.StringIO()
    pstats.Stats(prof, stream=s).sort_stats("cumulative").print_stats(25)
    out = ROOT / "reports" / "profile_behavior.txt"
    out.write_text(f"页面渲染耗时：{elapsed:.1f}s\n\n" + s.getvalue(), encoding="utf-8")
    print(f"耗时 {elapsed:.1f}s，剖析结果见 {out}")
    print("\n".join(s.getvalue().splitlines()[:34]))


if __name__ == "__main__":
    main()
