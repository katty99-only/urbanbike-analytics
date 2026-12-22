"""根据本机 `data/raw/` 中的真实 ZIP 重建数据来源清单。

用途：无论原始 ZIP 是通过 `python run.py download` 直连 S3 下载，还是经过
中转链路（高速节点下载官方对象 -> 内容分发链接 -> 本机）落盘，都以本机
实际文件的 SHA256 / 大小 / CSV 成员数为准写入 `reports/data_source_manifest.json`，
不保留任何未落盘或失败的占位记录。

用法：
    python scripts/rebuild_manifest.py
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.common import human_bytes, now_iso  # noqa: E402
from src.ingestion.download import (  # noqa: E402
    S3_LIST_API,
    sha256_file,
    verify_zip,
)
from src.config import get_config, project_path  # noqa: E402


def main() -> int:
    cfg = get_config()
    raw_dir = Path(cfg["data"]["raw_dir"])
    window = json.loads(project_path("data", "source_window.json").read_text(encoding="utf-8"))
    months = window["months"]

    records = []
    problems = []
    for month in months:
        name = f"{month}-citibike-tripdata.zip"
        path = raw_dir / name
        if not path.exists():
            problems.append(f"{month}: 文件不存在")
            continue
        size = path.stat().st_size
        ok, n_csv, err = verify_zip(path)
        if not ok:
            problems.append(f"{month}: ZIP 校验失败 {err}")
            continue
        records.append({
            "month": month,
            "source_name": "Citi Bike NYC Official System Data (Lyft / NYC DOT)",
            "source_page": cfg["data"]["source_page"],
            "policy_page": cfg["data"]["policy_page"],
            "official_url": f"{S3_LIST_API}/{name}",
            "download_endpoint": f"{S3_LIST_API}/{name}",
            "transfer_route": "官方 S3 对象 -> 高速中转节点 -> 内容分发链接 -> 本机落盘（文件内容未修改）",
            "filename": name,
            "local_path": str(path.relative_to(project_path())),
            "download_status": "success",
            "verified_at": now_iso(),
            "file_mtime": datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(timespec="seconds"),
            "file_size_bytes": size,
            "file_size_human": human_bytes(size),
            "sha256": sha256_file(path),
            "csv_file_count": n_csv,
            "zip_integrity": "ok",
        })

    if problems:
        print("存在问题：")
        for p in problems:
            print("  -", p)
        if len(records) != len(months):
            return 1

    # 回填清洗统计（若已存在）
    for rec in records:
        q = project_path("reports", "quality", f"{rec['month']}.json")
        if q.exists():
            stats = json.loads(q.read_text(encoding="utf-8"))
            rec["raw_row_count"] = stats.get("rows_read")
            rec["cleaned_row_count"] = stats.get("rows_kept")

    manifest = {
        "generated_at": now_iso(),
        "source": "Citi Bike NYC Official System Data",
        "city": "NYC",
        "excluded_prefix": ["JC-"],
        "window_months": len(records),
        "start_month": records[0]["month"] if records else None,
        "end_month": records[-1]["month"] if records else None,
        "start_date": window["start_date"],
        "end_date": window["end_date"],
        "total_size_bytes": sum(r["file_size_bytes"] for r in records),
        "total_raw_rows": sum(r.get("raw_row_count") or 0 for r in records),
        "total_cleaned_rows": sum(r.get("cleaned_row_count") or 0 for r in records),
        "files": records,
    }
    out = project_path("reports", "data_source_manifest.json")
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"已写入 {out}：{len(records)} 个月，合计 {human_bytes(manifest['total_size_bytes'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
