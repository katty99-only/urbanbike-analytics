"""数据库连接与初始化。"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from src.config import database_url, get_config, get_database_backend
from src.database.schema import metadata

_engine: Engine | None = None


def get_engine(echo: bool = False) -> Engine:
    global _engine
    if _engine is not None and not echo:
        return _engine
    url = database_url()
    kwargs: dict = {"echo": echo, "future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 60}
    engine = create_engine(url, **kwargs)
    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _sqlite_pragma(dbapi_conn, _):  # noqa: ANN001
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA synchronous=OFF")
            cur.execute("PRAGMA cache_size=-200000")  # ~200MB page cache
            cur.execute("PRAGMA temp_store=MEMORY")
            cur.close()

    if echo:
        return engine
    _engine = engine
    return engine


def init_db(drop: bool = False) -> Engine:
    """建表（幂等）。"""
    engine = get_engine()
    if drop:
        metadata.drop_all(engine)
    metadata.create_all(engine)
    return engine


def reset_analytics_tables() -> None:
    """只清空聚合表，用于重算聚合（不动 trips）。"""
    engine = get_engine()
    with engine.begin() as conn:
        for name in ("hourly_demand", "daily_demand", "monthly_statistics", "stations"):
            conn.execute(text(f"DELETE FROM {name}"))


@contextmanager
def session_scope() -> Iterator[Session]:
    engine = get_engine()
    factory = sessionmaker(bind=engine, future=True)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def table_names() -> list[str]:
    return inspect(get_engine()).get_table_names()


def backend_info() -> dict[str, str]:
    cfg = get_config()
    return {
        "backend": get_database_backend(cfg),
        "url": database_url(cfg).replace(cfg["database"]["postgres"].get("password", ""), "***"),
    }


def row_count(table: str) -> int:
    with get_engine().connect() as conn:
        return int(conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one())
