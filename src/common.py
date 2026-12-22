"""通用工具：日志、时间窗口、格式化。"""
from __future__ import annotations

import logging
import sys
from datetime import date, datetime
from pathlib import Path


def get_logger(name: str = "urbanbike", log_file: str | Path | None = None) -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s", "%Y-%m-%d %H:%M:%S")

    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    logger.addHandler(sh)

    if log_file:
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(log_file, encoding="utf-8")
        fh.setFormatter(fmt)
        logger.addHandler(fh)
    return logger


def month_bounds(ym: str) -> tuple[date, date]:
    """'202601' -> (2026-01-01, 2026-01-31)"""
    y, m = int(ym[:4]), int(ym[4:])
    start = date(y, m, 1)
    end = date(y + (m == 12), (m % 12) + 1, 1)
    from datetime import timedelta

    return start, end - timedelta(days=1)


def ym_str(d: date) -> str:
    return f"{d.year:04d}{d.month:02d}"


def prev_month(d: date) -> date:
    return date(d.year - (d.month == 1), (d.month - 2) % 12 + 1, 1)


def month_range(last_month: str, n: int) -> list[str]:
    """返回以 last_month 结尾的连续 n 个月，升序。"""
    y, m = int(last_month[:4]), int(last_month[4:])
    out = []
    for i in range(n - 1, -1, -1):
        total = y * 12 + (m - 1) - i
        out.append(f"{total // 12:04d}{total % 12 + 1:02d}")
    return out


def human_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}PB"


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")
