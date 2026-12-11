"""Check presentation mode without pretending Chromium is WKWebView or WebView2."""
from pathlib import Path
import os
import sys
import tempfile
import threading
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from studio.server import serve


def main():
    out=Path(sys.argv[1]) if len(sys.argv)>1 else Path("/tmp/studio-native-surface")
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="studio-native-view-") as tmp, sync_playwright() as pw:
        app=serve(Path(tmp),0)
        threading.Thread(target=app.serve_forever,daemon=True).start()
        base=f"http://127.0.0.1:{app.server_port}/"
        opts={"args":["--no-sandbox","--disable-dev-shm-usage","--disable-background-networking"]}
        if os.getenv("BROWSER_BIN"): opts["executable_path"]=os.environ["BROWSER_BIN"]
        br=pw.chromium.launch(**opts)
        try:
            p=br.new_page(locale="zh-CN",viewport={"width":1448,"height":1086})
            p.goto(base)
            expect(p.locator(".traffic-lights")).to_be_visible()
            box=p.locator(".studio-window").bounding_box()
            assert box and 30<box["x"]<38 and 62<box["y"]<70,box
            p.goto(base+"?native=1")
            expect(p.locator("html")).to_have_attribute("data-native-window","true")
            expect(p.locator(".traffic-lights")).to_be_hidden()
            box=p.locator(".studio-window").bounding_box()
            assert box and abs(box["x"])<.5 and abs(box["y"])<.5 and abs(box["width"]-1448)<1 and abs(box["height"]-1086)<1,box
            p.get_by_role("button",name="协作中心",exact=True).first.click()
            expect(p.locator("#pane-writer")).to_be_visible()
            assert "?native=1" in p.url
            p.screenshot(path=str(out/"桌面内容区-浏览器模拟.png"))
            p.get_by_role("button",name="语言与外观",exact=True).first.click()
            p.get_by_role("link",name="字体许可",exact=True).click()
            expect(p.locator("#font-license-terms")).to_contain_text("SIL OPEN FONT LICENSE")
            expect(p.locator("#font-license-terms")).to_contain_text("HUAWEI DEVICE")
            assert "?native=1" in p.url
            p.close()
            print("PASS: browser view retains reference framing; native presentation fills window and hides fake controls. Chromium presentation check only.")
        finally:
            br.close()
            app.shutdown()
            app.studio.pool.shutdown(wait=True)
            app.server_close()


if __name__=="__main__":
    main()
