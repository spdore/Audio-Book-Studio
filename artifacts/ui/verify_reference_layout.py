"""Regression test for the reference desktop window at 1448×1086.

Numbers are screen coordinates from the three approved concepts, not screenshot
pixels baked into the app. The fixture opens real workspaces through visible controls.
"""
import os
import sys
import tempfile
import threading
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from studio.server import serve  # noqa: E402

TARGET = {
    "scripts": {
        ".studio-window": (34, 66, 1383, 946),
        ".rail": (34, 126, 282, 885),
        ".author-paper": (316, 126, 768, 790),
        ".author-assistant": (1084, 126, 332, 790),
        ".author-stats": (327, 916, 1078, 84),
        "#author-heading": (352, 235, None, None),
    },
    "writer": {
        ".studio-window": (34, 66, 1383, 946),
        ".rail": (34, 126, 252, 886),
        ".cw-inspector": (1073, 126, 343, 886),
        ".cw-flow-card": (301, 277, 759, 144),
        ".cw-team-card": (301, 433, 759, 353),
        ".cw-log-card": (301, 800, 759, None),
    },
    "cast": {
        ".studio-window": (29, 50, 1394, 956),
        ".rail": (29, 107, 250, 898),
        ".sound-context": (279, 107, None, None),
        ".sound-script": (289, 158, 468, 369),
        ".sound-library": (769, 158, 344, 369),
        ".sound-inspector": (1122, 107, 300, 847),
        ".sound-timeline": (289, 538, 824, 419),
    },
}


def check_layout(page, tab):
    for selector, dims in TARGET[tab].items():
        box = page.locator(selector).first.bounding_box()
        assert box, (tab, selector)
        tolerance = 14 if not selector.startswith(".sound-") else 24
        for k, target in zip(("x", "y", "width", "height"), dims):
            if target is not None:
                assert abs(box[k] - target) <= tolerance, (tab, selector, k, box[k], target)
    print("Reference coordinate checks pass:", tab, flush=True)


def main():
    root = Path(__file__).resolve().parents[2]
    with tempfile.TemporaryDirectory(prefix="studio-reference-") as d, sync_playwright() as pw:
        app = serve(Path(d), 0)
        threading.Thread(target=app.serve_forever, daemon=True).start()
        opts = {"args": ["--no-sandbox", "--disable-dev-shm-usage"]}
        if os.environ.get("BROWSER_BIN"):
            opts["executable_path"] = os.environ["BROWSER_BIN"]
        browser = pw.chromium.launch(**opts)
        try:
            page = browser.new_page(viewport={"width": 1448, "height": 1086}, locale="zh-CN")
            page.goto(f"http://127.0.0.1:{app.server_port}")
            with page.expect_file_chooser() as imported:
                page.get_by_role("button", name="导入小说", exact=True).click()
            imported.value.set_files(root / "examples/mist-echo.txt")
            page.get_by_role("button", name="整理成配音脚本", exact=True).click()
            expect(page.locator(".chapter-link")).to_have_count(6)
            page.locator(".chapter-link").nth(2).click()
            expect(page.locator("#author-heading")).to_contain_text("雨夜车站")
            check_layout(page, "scripts")
            page.get_by_role("button", name="协作中心", exact=True).first.click()
            expect(page.locator("#cw-agents [data-cw-role]")).to_have_count(7)
            check_layout(page, "writer")
            page.get_by_role("button", name="音频工作台", exact=True).first.click()
            expect(page.locator(".sound-line").first).to_be_visible()
            check_layout(page, "cast")
            for size in (390, 768, 1024):
                page.set_viewport_size({"width": size, "height": 844})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), size
        finally:
            browser.close()
            app.shutdown()
            app.studio.pool.shutdown(wait=True)
            app.server_close()


if __name__ == "__main__":
    main()
