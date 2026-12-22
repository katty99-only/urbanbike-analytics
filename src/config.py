"""集中式配置加载。

所有模块通过 `get_config()` 获取同一份配置，避免路径/参数散落在各处。
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_ROOT / "configs" / "config.yaml"

_cache: dict[str, Any] | None = None


def get_config(reload: bool = False) -> dict[str, Any]:
    """读取 configs/config.yaml，并把相对路径解析为项目内绝对路径。"""
    global _cache
    if _cache is not None and not reload:
        return _cache

    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        cfg: dict[str, Any] = yaml.safe_load(f)

    # 相对路径 -> 项目根目录下的绝对路径
    for key in ("raw_dir", "staging_dir", "processed_dir", "sample_dir", "external_dir"):
        cfg["data"][key] = str(_resolve(cfg["data"][key]))
    cfg["database"]["sqlite_path"] = str(_resolve(cfg["database"]["sqlite_path"]))
    _cache = cfg
    return cfg


def _resolve(path_like: str) -> Path:
    p = Path(path_like)
    return p if p.is_absolute() else (PROJECT_ROOT / p).resolve()


def project_path(*parts: str) -> Path:
    """项目内路径拼接（自动创建父目录由调用方决定）。"""
    return PROJECT_ROOT.joinpath(*parts)


def ensure_dir(path: str | Path) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def database_url(cfg: dict[str, Any] | None = None) -> str:
    """返回可用的数据库 URL：PostgreSQL 可用则优先，否则回退 SQLite。

    * `URBANBIKE_DB_URL` 环境变量可整体覆盖（测试与 CI 使用）；
    * 回退是显式且可验证的行为，调用方可通过 `get_database_backend()` 读取实际后端。
    """
    override = os.environ.get("URBANBIKE_DB_URL")
    if override:
        return override
    cfg = cfg or get_config()
    db = cfg["database"]
    if db.get("preferred") == "postgresql":
        pg = db["postgres"]
        password = os.environ.get(pg.get("password_env", ""), "")
        url = (
            f"postgresql+psycopg2://{pg['user']}:{password}"
            f"@{pg['host']}:{pg['port']}/{pg['database']}"
        )
        if _postgres_reachable(pg["host"], int(pg["port"])):
            return url
    return f"sqlite:///{db['sqlite_path']}"


def get_database_backend(cfg: dict[str, Any] | None = None) -> str:
    cfg = cfg or get_config()
    url = database_url(cfg)
    return "postgresql" if url.startswith("postgresql") else "sqlite"


def _postgres_reachable(host: str, port: int, timeout: float = 0.6) -> bool:
    import socket

    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def window_path() -> Path:
    return project_path("data", "source_window.json")
