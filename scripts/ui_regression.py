"""视觉升级后的功能回归检查（真实浏览器交互，不做任何数据伪造）。

覆盖：导航可用、六个页面可打开、关键控件存在、筛选联动生效、导出入口保留。
用法：python scripts/ui_regression.py
"""
from __future__ import annotations

import json
import sys

from playwright.sync_api import sync_playwright

URL = "http://localhost:8501"
PAGES = ["数据总览", "出行行为分析", "空间分析", "需求预测", "运营辅助分析", "报告中心"]
MARKERS = ["出行规模与用户结构", "时间规律", "站点地图", "站点级预测明细", "需求最高 / 最低站点", "数据导出"]

results: list[dict] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append({"check": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (f" | {detail}" if detail else ""))


def goto(page, index: int) -> None:
    if index == 0:
        page.wait_for_function(
            "m => [...document.querySelectorAll('.ub-section h3')].some(e => e.textContent.includes(m))",
            arg=MARKERS[0], timeout=120_000)
        return
    page.get_by_text(PAGES[index], exact=True).first.click()
    page.wait_for_function(
        "n => document.querySelector('.ub-head h1')?.textContent.trim() === n",
        arg=PAGES[index], timeout=120_000)
    page.wait_for_function(
        "m => [...document.querySelectorAll('.ub-section h3')].some(e => e.textContent.includes(m))",
        arg=MARKERS[index], timeout=120_000)
    page.wait_for_function(
        "() => !document.querySelector('[data-testid=\"stStatusWidget\"]')", timeout=120_000)
    page.wait_for_timeout(2500)


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1440, "height": 940})
        page = ctx.new_page()
        errors: list[str] = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.goto(URL, wait_until="networkidle", timeout=180_000)
        page.wait_for_selector(".ub-head h1", timeout=180_000)
        page.wait_for_timeout(3000)

        # 1. 导航项齐全
        nav_items = page.eval_on_selector_all(
            "[data-testid='stSidebar'] label[data-testid='stRadioOption']",
            "els => els.map(e => e.textContent.trim())")
        check("侧边导航包含 6 个页面", nav_items == PAGES, str(nav_items))
        check("品牌区已渲染", page.locator(".ub-brand .name").count() == 1)
        check("底部系统状态卡已渲染", page.locator(".ub-status").count() == 1)

        # 2. 六个页面依次可打开，页头/区块标题渲染正常
        for i, name in enumerate(PAGES):
            goto(page, i)
            h1 = page.locator(".ub-head h1").inner_text().strip()
            kpi = page.locator(".kpi").count()
            check(f"打开「{name}」", h1 == name, f"h1={h1} KPI 卡={kpi}")

        # 3. 空间分析：切换底图模式
        goto(page, 2)
        before = page.locator("[data-testid='stPlotlyChart']").count()
        page.get_by_text("离线坐标图", exact=True).first.click()
        page.wait_for_timeout(4000)
        after = page.locator("[data-testid='stPlotlyChart']").count()
        has_lon = page.evaluate(
            "() => [...document.querySelectorAll('.xtitle')].some(e => e.textContent.includes('经度'))")
        check("空间分析切换离线坐标图", before == after and has_lon, f"图表数 {before}→{after}")

        # 4. 需求预测：调整 N 天，窗口样本随之变化
        goto(page, 3)
        page.wait_for_selector("[data-testid='stSlider']", timeout=60_000)
        slider = page.locator("[data-testid='stSlider']").first
        hint_before = page.locator(".kpi .hint").nth(1).inner_text()
        peak = slider.locator("input[type='range']")
        for _ in range(7):
            peak.press("ArrowRight")
            page.wait_for_timeout(250)
        page.wait_for_timeout(4000)
        hint_after = page.locator(".kpi .hint").nth(1).inner_text()
        check("需求预测调整天数后重算误差", hint_before != hint_after,
              f"{hint_before} → {hint_after}")

        # 5. 运营辅助：窗口切换生效（select_slider 在 1.69 里同样渲染为 stSlider）
        goto(page, 4)
        card = page.locator(".kpi .hint").first.inner_text()
        inp = page.locator("[data-testid='stSlider'] input[type='range']").first
        val_before = inp.get_attribute("aria-valuetext")
        inp.press("ArrowLeft")
        page.wait_for_timeout(6000)
        inp2 = page.locator("[data-testid='stSlider'] input[type='range']").first
        val_after = inp2.get_attribute("aria-valuetext")
        card2 = page.locator(".kpi .hint").first.inner_text()
        check("运营辅助切换窗口后指标更新", val_before != val_after and card != card2,
              f"窗口 {val_before}→{val_after}；{card} → {card2}")

        # 6. 报告中心：导出入口保留
        goto(page, 5)
        dl = page.locator("[data-testid='stDownloadButton'] button").count()
        gen = page.get_by_text("生成 PDF 报告", exact=True).count()
        check("报告中心 CSV 下载按钮 ≥3", dl >= 3, f"实际 {dl}")
        check("报告中心 PDF 生成按钮存在", gen >= 1)
        check("报告中心数据质量指标卡", page.locator(".kpi").count() >= 4,
              f"KPI 卡 {page.locator('.kpi').count()}")

        check("控制台无 error 级日志", not errors, f"{len(errors)} 条：" + "; ".join(errors[:2]))
        browser.close()

    out = "reports/ui_regression.json"
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(results, fh, ensure_ascii=False, indent=2)
    failed = [r for r in results if not r["ok"]]
    print(f"\n共 {len(results)} 项，通过 {len(results) - len(failed)}，失败 {len(failed)}")
    print(f"报告：{out}")
    sys.exit(0 if not failed else 1)


if __name__ == "__main__":
    main()
