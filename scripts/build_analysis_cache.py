"""生成全部分析缓存（reports/analysis/*.csv 与 weather.json）。

装载完数据、或数据窗口发生变化后跑一次即可；网站与报告都会读这份缓存。

    python -m scripts.build_analysis_cache
    python -m scripts.build_analysis_cache --force   # 强制重算
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.analysis.cache import main  # noqa: E402

if __name__ == "__main__":
    main()
