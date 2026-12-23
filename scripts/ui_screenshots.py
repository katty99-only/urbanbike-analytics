"""用 Playwright 在多个视口宽度下截取六个页面，并检测横向溢出与页面报错。

用法（需要装有 playwright 的环境）：
    python scripts/ui_screenshots.py --out docs/screenshots/after --tag after --widths 1440,1366,390
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

PAGES = ["数据总览", "出行行为分析", "空间分析", "需求预测", "运营辅助分析", "报告中心"]
SLUGS = ["01_overview", "02_behavior", "03_spatial", "04_forecast", "05_operations", "06_reports"]
# 每页首个区块标题：用于确认“新页面的内容已经渲染出来”，避免截到切换瞬间的旧内容
MARKERS = ["出行规模与用户结构", "时间规律", "站点地图", "站点级预测明细", "需求最高 / 最低站点", "数据导出"]
URL = "http://localhost:8501"

WAIT_RENDER = """
() => {
  const busy = document.querySelector('[data-testid="stStatusWidget"]');
  const head = document.querySelector('.ub-head h1');
  return !!head && !busy;
}
"""


SCROLL_TO = """
(y) => {
  ['[data-testid="stMain"]', 'main', '[data-testid="stAppViewContainer"]', 'body', 'html']
    .forEach(s => { const el = document.querySelector(s); if (el) el.scrollTop = y; });
}
"""


def _open_sidebar(page) -> None:
    """窄屏下侧栏默认收起，点开折叠控件才能点到导航。"""
    sel = '[data-testid="stSidebarCollapsedControl"] button'
    if page.is_visible(sel):
        page.click(sel)
        page.wait_for_timeout(600)


def _close_sidebar(page, width: int) -> None:
    """窄屏截图前收起抽屉，避免遮挡内容。"""
    if width > 700:
        return
    sel = '[data-testid="stSidebarCollapseButton"] button'
    if page.is_visible(sel):
        page.click(sel)
        page.wait_for_timeout(700)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="docs/screenshots/after")
    ap.add_argument("--tag", default="after")
    ap.add_argument("--widths", default="1440,1366,390")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    widths = [int(w) for w in args.widths.split(",")]
    report: list[dict] = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width in widths:
            height = 940 if width >= 1000 else 844
            ctx = browser.new_context(viewport={"width": width, "height": height},
                                      device_scale_factor=1)
            page = ctx.new_page()
            errors: list[str] = []
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.goto(URL, wait_until="networkidle", timeout=180_000)
            page.wait_for_selector(".ub-head h1", timeout=180_000)
            page.wait_for_timeout(3500)

            for name, slug, marker in zip(PAGES, SLUGS, MARKERS):
                if name != PAGES[0]:
                    _open_sidebar(page)
                    page.get_by_text(name, exact=True).first.click()
                    page.wait_for_function(
                        "n => document.querySelector('.ub-head h1')?.textContent.trim() === n", arg=name,
                        timeout=180_000)
                # 等目标页的区块标题出现 + 渲染完成（避免截到切换过程中的旧内容）
                page.wait_for_function(
                    "m => [...document.querySelectorAll('.ub-section h3')].some(e => e.textContent.includes(m))",
                    arg=marker, timeout=180_000)
                page.wait_for_function(WAIT_RENDER, timeout=180_000)
                page.wait_for_timeout(4000)
                _close_sidebar(page, width)
                page.mouse.move(width / 2, min(420, height - 200))
                page.mouse.wheel(0, -20000)
                page.wait_for_timeout(600)
                page.evaluate(SCROLL_TO + "(0)")
                page.wait_for_timeout(600)
                page.mouse.move(2, 2)
                page.wait_for_timeout(400)
                shot = out / f"{slug}_{width}.png"
                page.screenshot(path=str(shot), full_page=False)
                page.mouse.move(width / 2, min(600, height - 120))
                page.mouse.wheel(0, 900)
                page.wait_for_timeout(1500)
                page.mouse.move(2, 2)
                page.wait_for_timeout(400)
                shot2 = out / f"{slug}_{width}_s2.png"
                page.screenshot(path=str(shot2), full_page=False)
                metrics = page.evaluate(
                    "(() => { const de = document.documentElement; "
                    "const over = [...document.querySelectorAll('*')].filter(el => {"
                    "  const r = el.getBoundingClientRect();"
                    "  return r.width > window.innerWidth + 2 && r.height > 30 && r.left > -50;"
                    "}).length;"
                    "return {sw: de.scrollWidth, cw: de.clientWidth, over}; })()"
                )
                report.append({
                    "width": width, "page": name, "file": str(shot), "file_scrolled": str(shot2),
                    "scrollWidth": metrics["sw"], "clientWidth": metrics["cw"],
                    "overflow": metrics["sw"] > metrics["cw"] + 2,
                    "wide_elements": metrics["over"],
                    "console_errors": list(errors[-3:]),
                })
            ctx.close()
        browser.close()

    summary = out / f"report_{args.tag}.json"
    summary.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    bad = [r for r in report if r["overflow"]]
    print(f"截图 {len(report)} 张 → {out}")
    print(f"横向溢出页面：{len(bad)}")
    for r in bad:
        print("  ", r["width"], r["page"], r["scrollWidth"], r["clientWidth"])
    print(f"报告：{summary}")


if __name__ == "__main__":
    main()
