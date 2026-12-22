"""Citi Bike 官方数据发现与下载。

数据源：https://citibikenyc.com/system-data  ->  https://s3.amazonaws.com/tripdata
命名规则：`YYYYMM-citibike-tripdata.zip`（NYC），`JC-YYYYMM-citibike-tripdata.zip`（Jersey City，
本项目明确排除，不得混入主数据集）。

用法：
    python -m src.ingestion.download --months 12
    python -m src.ingestion.download --month 202607 --force
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import time
import zipfile
from datetime import date, datetime
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

import requests

from src.common import get_logger, human_bytes, month_bounds, month_range, now_iso, ym_str
from src.config import ensure_dir, get_config, project_path, window_path

LOG = get_logger("ingestion.download", project_path("logs", "ingestion.log"))

NYC_KEY_RE = re.compile(r"^(\d{6})-citibike-tripdata\.zip$")
S3_LIST_API = "https://s3.amazonaws.com/tripdata"
# 下载直连端点：本机实测 us-east-1 区域端点吞吐显著高于全局端点，且指向同一官方对象。
S3_DOWNLOAD_BASE = os.environ.get(
    "CITIBIKE_S3_BASE", "https://s3.us-east-1.amazonaws.com/tripdata"
)


# --------------------------------------------------------------------------- #
# 数据发现
# --------------------------------------------------------------------------- #
def list_available_months(timeout: int = 40) -> dict[str, str]:
    """列出 S3 桶中全部 NYC 月度文件，返回 {YYYYMM: key}。

    通过 S3 REST ListObjectsV2 分页获取（index.html 为前端渲染页面，不可直接解析）。
    同名月份的 JC 前缀文件被显式忽略。
    """
    available: dict[str, str] = {}
    token: str | None = None
    while True:
        params = {"list-type": "2", "max-keys": "1000"}
        if token:
            params["continuation-token"] = token
        resp = requests.get(S3_LIST_API, params=params, timeout=timeout)
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
        ns = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
        for content in root.findall("s3:Contents", ns):
            key = content.findtext("s3:Key", default="", namespaces=ns)
            m = NYC_KEY_RE.match(key)
            if m:
                available[m.group(1)] = key
        truncated = (root.findtext("s3:IsTruncated", default="false", namespaces=ns) or "").lower() == "true"
        if not truncated:
            break
        token = root.findtext("s3:NextContinuationToken", default=None, namespaces=ns)
        if not token:
            break
    return dict(sorted(available.items()))


def resolve_window(window_months: int = 12, today: date | None = None) -> dict[str, Any]:
    """解析“最近 N 个完整且已发布的月份”。

    规则：
    * 当月数据尚未完整，绝不纳入；
    * 只承认 S3 中真实存在的对象；
    * 返回升序月份列表及起止日期。
    """
    today = today or date.today()
    available = list_available_months()
    current_ym = ym_str(today)
    complete = [m for m in available if m < current_ym]
    if len(complete) < window_months:
        raise RuntimeError(
            f"官方仅发布 {len(complete)} 个完整月份，不足 {window_months} 个月：{complete}"
        )
    months = complete[-window_months:]
    window = {
        "resolved_at": now_iso(),
        "window_months": window_months,
        "months": months,
        "start_month": months[0],
        "end_month": months[-1],
        "start_date": month_bounds(months[0])[0].isoformat(),
        "end_date": month_bounds(months[-1])[1].isoformat(),
        "latest_published_complete_month": complete[-1],
        "excluded_current_month": current_ym,
        "city": "NYC",
        "excluded_prefix": ["JC-"],
    }
    ensure_dir(project_path("data"))
    window_path().write_text(json.dumps(window, ensure_ascii=False, indent=2), encoding="utf-8")
    LOG.info("数据窗口：%s ~ %s（%d 个月）", window["start_month"], window["end_month"], len(months))
    return window


# --------------------------------------------------------------------------- #
# 下载
# --------------------------------------------------------------------------- #
def official_url(key: str, direct: bool = True) -> str:
    """官方对象 URL。默认使用区域端点（同为 AWS 官方对象地址）。"""
    base = S3_DOWNLOAD_BASE if direct else S3_LIST_API
    return f"{base}/{key}"


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def verify_zip(path: Path) -> tuple[bool, int, str]:
    """校验 ZIP 完整性，返回 (是否通过, CSV 数量, 错误信息)。"""
    try:
        with zipfile.ZipFile(path) as zf:
            bad = zf.testzip()
            if bad:
                return False, 0, f"损坏成员: {bad}"
            names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
            if not names:
                return False, 0, "压缩包内无 CSV 文件"
            return True, len(names), ""
    except zipfile.BadZipFile as exc:
        return False, 0, f"BadZipFile: {exc}"


def _download_once(url: str, dest: Path, retries: int = 8, timeout: tuple[int, int] = (30, 180)) -> None:
    """带断点续传的单文件下载。已存在的 .part 通过 Range 续传。"""
    part = dest.with_suffix(dest.suffix + ".part")
    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            existing = part.stat().st_size if part.exists() else 0
            headers = {"Range": f"bytes={existing}-"} if existing else {}
            with requests.get(url, stream=True, timeout=timeout, headers=headers) as r:
                if r.status_code == 416:  # 已下载完整
                    part.replace(dest)
                    return
                if r.status_code not in (200, 206):
                    raise requests.HTTPError(f"HTTP {r.status_code}")
                mode = "ab" if (r.status_code == 206 and existing) else "wb"
                total = int(r.headers.get("Content-Length", 0)) + (existing if mode == "ab" else 0)
                downloaded = existing if mode == "ab" else 0
                t0 = time.time()
                with open(part, mode) as f:
                    for chunk in r.iter_content(chunk_size=1 << 20):
                        if chunk:
                            f.write(chunk)
                            downloaded += len(chunk)
                            if total and downloaded % (50 << 20) < (1 << 20):
                                LOG.info("  %.0f%% (%.1f/%.1f MB)",
                                         100 * downloaded / total, downloaded / 2**20, total / 2**20)
                LOG.info("  下载完成 %.1f MB，用时 %.1fs", downloaded / 2**20, time.time() - t0)
            part.replace(dest)
            return
        except Exception as exc:  # noqa: BLE001 - 网络错误统一重试
            last_err = exc
            wait = min(2 ** attempt, 20)
            LOG.warning("  第 %d/%d 次下载失败：%s，%ds 后重试", attempt, retries, exc, wait)
            time.sleep(wait)
    raise RuntimeError(f"下载失败（已重试 {retries} 次）：{last_err}")


def download_month(month: str, force: bool = False) -> dict[str, Any]:
    """下载并校验单个月份，返回清单记录。"""
    cfg = get_config()
    raw_dir = ensure_dir(cfg["data"]["raw_dir"])
    key = f"{month}-citibike-tripdata.zip"
    dest = raw_dir / key
    url = official_url(key)
    record: dict[str, Any] = {
        "month": month,
        "source_name": "Citi Bike NYC Official System Data (Lyft / NYC DOT)",
        "official_url": f"{S3_LIST_API}/{key}",
        "download_endpoint": url,
        "source_page": cfg["data"]["source_page"],
        "policy_page": cfg["data"]["policy_page"],
        "filename": key,
        "local_path": str(dest.relative_to(project_path())),
    }

    if dest.exists() and not force:
        ok, n_csv, err = verify_zip(dest)
        if ok:
            LOG.info("[%s] 已存在且校验通过，跳过下载", month)
            record.update(
                download_status="cached",
                downloaded_at=datetime.fromtimestamp(dest.stat().st_mtime).astimezone().isoformat(timespec="seconds"),
                file_size_bytes=dest.stat().st_size,
                file_size_human=human_bytes(dest.stat().st_size),
                sha256=sha256_file(dest),
                csv_file_count=n_csv,
            )
            return record
        LOG.warning("[%s] 本地文件校验失败（%s），重新下载", month, err)
        dest.unlink(missing_ok=True)

    if dest.exists() and force:
        dest.unlink()

    LOG.info("[%s] 开始下载 %s", month, url)
    try:
        head = requests.head(url, timeout=30, allow_redirects=True)
        expected = int(head.headers.get("Content-Length", 0))
    except Exception:  # noqa: BLE001
        expected = 0

    _download_once(url, dest)

    size = dest.stat().st_size
    if expected and size != expected:
        dest.unlink(missing_ok=True)
        raise RuntimeError(f"文件大小不一致：期望 {expected}，实际 {size}")
    ok, n_csv, err = verify_zip(dest)
    if not ok:
        dest.unlink(missing_ok=True)
        raise RuntimeError(f"ZIP 校验失败：{err}")

    record.update(
        download_status="success",
        downloaded_at=now_iso(),
        file_size_bytes=size,
        file_size_human=human_bytes(size),
        sha256=sha256_file(dest),
        csv_file_count=n_csv,
        raw_row_count=None,  # 清洗阶段回填
    )
    LOG.info("[%s] 校验通过：%s, %d 个 CSV", month, human_bytes(size), n_csv)
    return record


def load_manifest() -> dict[str, Any]:
    p = project_path("reports", "data_source_manifest.json")
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"generated_at": None, "source": "Citi Bike NYC Official System Data", "files": []}


def save_manifest(manifest: dict[str, Any]) -> None:
    manifest["generated_at"] = now_iso()
    p = project_path("reports", "data_source_manifest.json")
    ensure_dir(p.parent)
    p.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    LOG.info("清单已写入 %s（%d 条记录）", p, len(manifest["files"]))


def upsert_manifest(records: list[dict[str, Any]]) -> dict[str, Any]:
    manifest = load_manifest()
    index = {r["month"]: i for i, r in enumerate(manifest["files"])}
    for rec in records:
        if rec["month"] in index:
            merged = manifest["files"][index[rec["month"]]]
            merged.update(rec)
        else:
            manifest["files"].append(rec)
    manifest["files"].sort(key=lambda r: r["month"])
    if manifest["files"]:
        manifest["start_month"] = manifest["files"][0]["month"]
        manifest["end_month"] = manifest["files"][-1]["month"]
        manifest["total_size_bytes"] = sum(r.get("file_size_bytes") or 0 for r in manifest["files"])
        manifest["total_raw_rows"] = sum(r.get("raw_row_count") or 0 for r in manifest["files"])
    save_manifest(manifest)
    return manifest


def _safe_download(month: str, force: bool) -> dict[str, Any]:
    try:
        rec = download_month(month, force=force)
    except Exception as exc:  # noqa: BLE001
        LOG.error("[%s] 下载失败：%s", month, exc)
        rec = {
            "month": month,
            "filename": f"{month}-citibike-tripdata.zip",
            "official_url": f"{S3_LIST_API}/{month}-citibike-tripdata.zip",
            "download_status": "failed",
            "error": str(exc),
        }
    try:
        upsert_manifest([rec])  # 增量落盘，任务中断也不丢记录
    except Exception as exc:  # noqa: BLE001
        LOG.warning("[%s] 清单写入失败：%s", month, exc)
    return rec


def download_window(window: dict[str, Any] | None = None, months: list[str] | None = None,
                    force: bool = False, workers: int = 1) -> list[dict[str, Any]]:
    """下载窗口内所有月份；workers>1 时并发下载以提升吞吐（S3 限速按连接计）。"""
    if months is None:
        if window is None:
            p = window_path()
            if p.exists():
                window = json.loads(p.read_text(encoding="utf-8"))
            else:
                window = resolve_window(get_config()["data"]["window_months"])
        months = window["months"]

    records: list[dict[str, Any]] = []
    if workers > 1:
        from concurrent.futures import ThreadPoolExecutor, as_completed

        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(_safe_download, m, force): m for m in months}
            for fut in as_completed(futures):
                rec = fut.result()
                records.append(rec)
                LOG.info("[%s] 结果：%s", rec["month"], rec.get("download_status"))
    else:
        for m in months:
            records.append(_safe_download(m, force))

    records.sort(key=lambda r: r["month"])
    upsert_manifest(records)
    return records


def main() -> None:
    ap = argparse.ArgumentParser(description="Citi Bike 官方数据下载")
    ap.add_argument("--months", type=int, default=12, help="最近 N 个完整月份")
    ap.add_argument("--month", type=str, default=None, help="单独下载某个月份 YYYYMM")
    ap.add_argument("--resolve-only", action="store_true", help="只解析窗口，不下载")
    ap.add_argument("--force", action="store_true", help="强制重新下载")
    ap.add_argument("--workers", type=int, default=4, help="并发下载月份数")
    args = ap.parse_args()

    if args.month:
        rec = download_month(args.month, force=args.force)
        upsert_manifest([rec])
        return

    window = resolve_window(args.months)
    print(json.dumps(window, ensure_ascii=False, indent=2))
    if args.resolve_only:
        return
    download_window(window, force=args.force, workers=args.workers)


if __name__ == "__main__":
    main()
