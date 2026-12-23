"""网站层测试：页面可导入、数据层在空库/有数据时都不崩溃。"""
from __future__ import annotations

import importlib

import pytest


PAGE_MODULES = [
    "dashboard.theme",
    "dashboard.data",
    "dashboard.components.charts",
    "dashboard.views.overview",
    "dashboard.views.behavior",
    "dashboard.views.spatial",
    "dashboard.views.forecast",
    "dashboard.views.operations",
    "dashboard.views.reports",
]


@pytest.mark.parametrize("name", PAGE_MODULES)
def test_page_modules_import(name):
    mod = importlib.import_module(name)
    assert mod is not None


@pytest.mark.parametrize("name", [
    "dashboard.views.overview", "dashboard.views.behavior", "dashboard.views.spatial",
    "dashboard.views.forecast", "dashboard.views.operations", "dashboard.views.reports",
])
def test_page_has_render(name):
    mod = importlib.import_module(name)
    assert callable(getattr(mod, "render"))


def test_db_not_ready_with_empty_db(temp_db):
    from dashboard import data

    data.db_ready.clear() if hasattr(data.db_ready, "clear") else None
    assert data.db_ready() is False


def test_db_ready_with_seeded(seeded_db):
    from dashboard import data

    assert data.db_ready() is True
