"""Motion follows actual blocked requests, not a demonstration timer."""
import json
import os
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from studio.server import serve


def response(text):
    return {"choices": [{"message": {"content": text}}]}


class GatedEditor(BaseHTTPRequestHandler):
    arrived = threading.Event()
    release = threading.Event()
    second_arrived = threading.Event()
    second_release = threading.Event()
    calls = 0
    fail_once = False
    lock = threading.Lock()

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        with type(self).lock:
            type(self).calls += 1
            index = self.calls
        if self.fail_once:
            type(self).fail_once = False
            self.send_error(400)
            return
        if index == 1:
            self.arrived.set()
            self.release.wait(20)
        if index == 4:
            self.second_arrived.set()
            self.second_release.wait(20)
        data = json.dumps(response("第一章 归来\n列车在凌晨抵达。"), ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


def test_motion(out):
    out.mkdir(parents=True, exist_ok=True)
    provider = ThreadingHTTPServer(("127.0.0.1", 0), GatedEditor)
    threading.Thread(target=provider.serve_forever, daemon=True).start()
    os.environ.update(STORY_BASE_URL=f"http://127.0.0.1:{provider.server_port}/v1",
                      STORY_MODEL="local-motion-fixture", STORY_API_KEY="")
    with tempfile.TemporaryDirectory() as d, sync_playwright() as pw:
        app = serve(Path(d), 0)
        threading.Thread(target=app.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{app.server_port}"
        options = {"args": ["--no-sandbox", "--disable-dev-shm-usage"]}
        if os.environ.get("BROWSER_BIN"):
            options["executable_path"] = os.environ["BROWSER_BIN"]
        br = pw.chromium.launch(**options)
        held={}
        try:
            page = br.new_page(locale="zh-CN", viewport={"width":1448,"height":1086}, reduced_motion="no-preference")
            page.on("dialog", lambda d: d.accept())
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            def intercept(route):
                body = route.request.post_data_json
                if body.get("stage") == "specialist":
                    held[body["specialist"]] = route
                else:
                    route.continue_()
            page.route("**/api/write", intercept)
            page.goto(base)
            L = page.locator
            L(".window-nav [data-tab=writer]").click()
            expect(L("#provider-state")).to_have_text("写作模型已配置")
            L("#premise").fill("雾散后，一位乘客迟迟没有下车。")
            L("#cw-batch-open").click()
            L('#cw-batch-dialog input[value="world"]').check()
            L("#cw-batch-start").click()
            active = L('#cw-agents [data-cw-state="active"]')
            role = lambda key: L(f'[data-cw-role="{key}"]')
            def animations():
                return page.evaluate("""() => document.getAnimations()
                   .filter(a=>a.animationName?.startsWith('cw-work-')).length""")
            expect(active).to_have_count(2, timeout=3500)
            expect(role("continuity")).to_have_attribute("data-cw-state", "queued")
            expect(role("continuity")).to_contain_text("已排队")
            assert animations()==2
            assert set(held)=={"world","character"},held.keys()
            # Actual running UI frames, with the requests left pending during capture.
            clip=L(".cw-team-card").bounding_box()
            assert clip
            for frame in range(12):
                page.screenshot(path=str(out/f"active-{frame:02}.png"), clip=clip)
                page.wait_for_timeout(75)
            page.emulate_media(reduced_motion="reduce")
            expect(role("world")).to_contain_text("运行中")
            assert animations()==0
            page.emulate_media(reduced_motion="no-preference")
            held.pop("world").fulfill(json={"text":"世界观审阅完成","model":"fixture"})
            expect(role("world")).to_have_attribute("data-cw-state","result")
            expect(role("continuity")).to_have_attribute("data-cw-state","active")
            expect(active).to_have_count(2)
            page.screenshot(path=str(out/"queue-handoff.png"),clip=clip)
            for frame in range(12):
                page.screenshot(path=str(out/f"handoff-{frame:02}.png"),clip=clip)
                page.wait_for_timeout(75)
            held.pop("character").fulfill(status=400,json={"error":"本地测试失败"})
            held.pop("continuity").fulfill(json={"text":"连贯性审校完成","model":"fixture"})
            expect(active).to_have_count(0)
            assert animations()==0
            page.screenshot(path=str(out/"settled.png"),clip=clip)
            # Real server and local gated provider prove the pipeline step advances
            # on the wire only when the provider actually receives the next call.
            # A focused premise must not push Run out from under the pointer on blur.
            page.set_viewport_size({"width":768,"height":844})
            L("#write-full").scroll_into_view_if_needed()
            unfocused = L("#write-full").bounding_box()["y"]
            L("#premise").evaluate("(node) => node.focus({preventScroll:true})")
            assert abs(L("#write-full").bounding_box()["y"] - unfocused) < 1
            L("#write-full").click()
            expect(L('[data-cw-field="outline"]')).to_have_attribute("data-cw-state","active",timeout=3500)
            assert GatedEditor.arrived.wait(1)
            expect(L("#cw-pipe-state")).to_contain_text("大纲策划")
            expect(active).to_have_count(0)
            assert animations()>=1
            page.set_viewport_size({"width":1448,"height":1086})
            page.screenshot(path=str(out/"outline-active.png"))
            GatedEditor.release.set()
            expect(L('[data-cw-field="draft"]')).to_have_attribute("data-cw-state","active",timeout=3500)
            assert GatedEditor.second_arrived.wait(1)
            expect(L("#cw-pipe-state")).to_contain_text("正文作者")
            expect(L("#cw-pipe-state")).to_contain_text("第 1 章")
            expect(L('[data-cw-field="outline"]')).not_to_have_attribute("data-cw-state","active")
            GatedEditor.second_release.set()
            expect(L("#revision")).not_to_have_value("",timeout=8000)
            expect(L('#cw-pipeline [data-cw-state="active"]')).to_have_count(0)
            assert animations()==0
            GatedEditor.fail_once=True
            L("#write-full").click()
            expect(L("#feedback")).to_contain_text("创作流程未完成")
            expect(L('#cw-pipeline [data-cw-state="active"]')).to_have_count(0)
            assert animations()==0
            assert not held and not errors,(held,errors)
            print("PASS: 2 live agents only; queued is still; handoff and error/finish cleanup; reduced motion; real outline and draft events; interrupted workflow clears activity.")
            page.close()
        finally:
            GatedEditor.release.set()
            GatedEditor.second_release.set()
            for route in list(held.values()):
                route.abort()
            br.close()
            app.shutdown()
            app.studio.pool.shutdown(wait=True)
            app.server_close()
            provider.shutdown()
            provider.server_close()


if __name__=="__main__":
    test_motion(Path(sys.argv[1] if len(sys.argv)>1 else "/tmp/studio-collab-motion"))
