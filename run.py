"""统一入口：`python run.py <command>`。

命令
----
resolve   解析最近 N 个完整发布月份
download  下载官方原始数据
clean     清洗为 Parquet
load      装载数据库并构建聚合表
train     训练需求预测模型
evaluate  生成模型评价与数据质量报告
pipeline  resolve -> download -> clean -> load -> train -> evaluate
dashboard 启动 Streamlit
test      运行 pytest
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def cmd_resolve(args: argparse.Namespace) -> None:
    from src.ingestion.download import resolve_window

    resolve_window(args.months)


def cmd_download(args: argparse.Namespace) -> None:
    from src.ingestion.download import download_window, resolve_window

    window = resolve_window(args.months)
    download_window(window, workers=args.workers)


def cmd_clean(args: argparse.Namespace) -> None:
    from src.processing.clean import clean_window

    clean_window(args.month, force=args.force)


def cmd_load(args: argparse.Namespace) -> None:
    from src.database.load import load_all

    load_all(args.month, skip_trips=args.skip_trips)


def cmd_train(args: argparse.Namespace) -> None:
    from src.models.train import train_all

    train_all(station_limit=args.station_limit, limit_rows=args.limit_rows, skip_rf=args.skip_rf)


def cmd_evaluate(args: argparse.Namespace) -> None:
    from src.reporting.analysis_report import build_analysis_report
    from src.reporting.quality import build_quality_reports
    from src.reporting.model_report import build_model_report

    build_quality_reports()
    build_model_report()
    build_analysis_report()


def cmd_pipeline(args: argparse.Namespace) -> None:
    cmd_resolve(args)
    cmd_download(args)
    cmd_clean(args)
    cmd_load(args)
    cmd_train(args)
    cmd_evaluate(args)


def cmd_dashboard(args: argparse.Namespace) -> None:
    app = ROOT / "dashboard" / "app.py"
    subprocess.run([sys.executable, "-m", "streamlit", "run", str(app),
                    "--server.port", str(args.port)], check=False)


def cmd_test(args: argparse.Namespace) -> None:
    subprocess.run([sys.executable, "-m", "pytest", "-q", "tests", *args.pytest_args], check=False)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="UrbanBike Analytics 命令行入口")
    sub = p.add_subparsers(dest="command", required=True)

    def add_common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--months", type=int, default=12)
        sp.add_argument("--month", nargs="*", default=None)
        sp.add_argument("--force", action="store_true")
        sp.add_argument("--workers", type=int, default=4)
        sp.add_argument("--skip-trips", action="store_true")
        sp.add_argument("--station-limit", type=int, default=None)
        sp.add_argument("--limit-rows", type=int, default=None)
        sp.add_argument("--skip-rf", action="store_true")

    for name, fn in [
        ("resolve", cmd_resolve), ("download", cmd_download), ("clean", cmd_clean),
        ("load", cmd_load), ("train", cmd_train), ("evaluate", cmd_evaluate),
        ("pipeline", cmd_pipeline),
    ]:
        sp = sub.add_parser(name)
        add_common(sp)
        sp.set_defaults(func=fn)

    sp = sub.add_parser("dashboard")
    sp.add_argument("--port", type=int, default=8501)
    sp.set_defaults(func=cmd_dashboard)

    sp = sub.add_parser("test")
    sp.add_argument("pytest_args", nargs="*", default=[])
    sp.set_defaults(func=cmd_test)
    return p


def main() -> None:
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
