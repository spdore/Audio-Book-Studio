"""Real-browser acceptance of the reference-based manuscript workspace.

Run from repository root with Python Playwright and a local BROWSER_BIN.
The writing call is explicitly directed to a loopback test fixture.
"""
import os
from pathlib import Path
import tempfile
import threading

from playwright.sync_api import expect, sync_playwright
from verify_browser import Provider, ThreadingHTTPServer, serve

TEXT = """第一章：归来
雾从石阶上漫过。

第二章：旧宅
林深：屋后还有一盏灯。

第三章：雨夜车站
雨是在黄昏后开始下的。站台的铁皮雨棚一阵阵响着。
他站在长椅旁，等下一班列车。

第四章：陌生的线索
收音机忽然亮了。"""


def run():
    with tempfile.TemporaryDirectory(prefix="abs-author-") as tmp:
        provider = ThreadingHTTPServer(("127.0.0.1", 0), Provider)
        threading.Thread(target=provider.serve_forever, daemon=True).start()
        os.environ.update(STORY_BASE_URL=f"http://127.0.0.1:{provider.server_port}/v1", STORY_MODEL="local-fixture")
        app = serve(Path(tmp) / "db", 0)
        threading.Thread(target=app.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as pw:
                opts = {"headless": True, "args": ["--no-sandbox", "--disable-dev-shm-usage"]}
                if os.environ.get("BROWSER_BIN"):
                    opts["executable_path"] = os.environ["BROWSER_BIN"]
                browser = pw.chromium.launch(**opts)
                page = browser.new_page(locale="zh-CN", viewport={"width": 1420, "height": 990})
                page.set_default_timeout(7500)
                l = page.locator
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("dialog", lambda d: d.accept())
                page.goto(f"http://127.0.0.1:{app.server_port}/")
                l("#source-file").set_input_files({"name": "雾中回声.txt", "mimeType": "text/plain", "buffer": TEXT.encode()})
                expect(l("#source-text")).to_have_value(TEXT)
                l("#split").click()
                expect(l("#chapter-nav [data-chapter-index]")).to_have_count(4)
                l('#chapter-nav [data-chapter-index="2"]').click()
                expect(l("#author-heading")).to_have_text("第三章：雨夜车站")
                unchanged = page.evaluate("JSON.stringify(project.chapters)")
                old = l("#author-body").input_value()
                new = old + "\n下一站的钟响了。"
                l("#author-body").fill(new)
                assert l("#source-text").input_value() == TEXT.replace(old, new)
                assert unchanged == page.evaluate("JSON.stringify(project.chapters)"), "Source edits must not silently replace cast annotations"
                l("#author-prev").click()
                expect(l("#author-heading")).to_have_text("第二章：旧宅")
                l("#author-next").click()
                l("#author-size").select_option("20")
                assert l("#author-body").evaluate("(n)=>getComputedStyle(n).fontSize") == "20px"
                l("#author-focus").click()
                expect(l("#author-focus")).to_have_attribute("aria-pressed", "true")
                page.keyboard.press("Escape")
                expect(l("#author-focus")).to_have_attribute("aria-pressed", "false")
                l('.author-tool').filter(has_text="人物一致性").click()
                expect(l("#author-result")).to_be_hidden()
                l("#author-generate").click()
                expect(l("#author-result")).to_be_visible()
                assert any("人物塑造师" in c[1] for c in Provider.calls)
                expect(l("#author-apply")).to_be_hidden()
                l("#author-close").click()
                l(".author-tool").filter(has_text="改写").click()
                l("#author-generate").click()
                expect(l("#author-apply")).to_be_visible()
                assert l("#author-body").input_value() == new
                l("#author-apply").click()
                assert l("#author-body").input_value() != new
                assert "收音机忽然亮了。" in l("#source-text").input_value()
                l("#save").click()
                expect(l("#save-state")).to_have_text("已保存到本机")
                l("#author-scope-toggle").click()
                expect(l("#source-text")).to_be_visible()
                page.set_viewport_size({"width": 390, "height": 844})
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                l(".author-tool").first.click()
                expect(l("#author-dialog")).to_be_visible()
                l("#author-close").click()
                assert not errors, errors
                browser.close()
        finally:
            app.shutdown(); app.server_close(); app.studio.pool.shutdown(wait=True)
            provider.shutdown(); provider.server_close()


if __name__ == "__main__":
    run()
    print("PASS: real chapter editing + navigation, cast preservation, writing controls, model-advice preview/explicit apply, device-local save, 390px layout")
