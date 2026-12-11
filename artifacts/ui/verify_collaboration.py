"""Actual browser acceptance of seven specialist tasks, explicit adoption and restoration.
Run: BROWSER_BIN=/path/to/chrome python artifacts/ui/verify_collaboration.py [screens-dir]
The only model endpoint is a local deterministic fixture: this does not assert model quality.
"""
import json
import os
import re
from pathlib import Path
import sys
import time
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from studio.server import serve

class LocalEditor(BaseHTTPRequestHandler):
    calls=[]
    lock=threading.Lock()
    active=peak=0
    def do_POST(self):
        request=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        cls=type(self)
        with cls.lock:
            cls.calls.append(request);cls.active+=1;cls.peak=max(cls.active,cls.peak)
        time.sleep(.12)
        with cls.lock:cls.active-=1
        output="请让林深在走进站台前摸到口袋里的旧车票，再听见远处的钟声。这样，回到车站的行动就有了动机。"
        reply=json.dumps({"choices":[{"message":{"content":output},"finish_reason":"stop"}]}).encode()
        self.send_response(200);self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(reply)));self.end_headers();self.wfile.write(reply)
    def log_message(self,*_):pass

def run(out):
    out=Path(out);out.mkdir(exist_ok=True,parents=True)
    LocalEditor.calls.clear();LocalEditor.active=LocalEditor.peak=0
    with tempfile.TemporaryDirectory() as t:
        provider=ThreadingHTTPServer(("127.0.0.1",0),LocalEditor)
        threading.Thread(target=provider.serve_forever,daemon=True).start()
        os.environ.update(STORY_BASE_URL=f"http://127.0.0.1:{provider.server_port}/v1",STORY_MODEL="local-editor",STORY_API_KEY="")
        app=serve(Path(t)/"data",0)
        threading.Thread(target=app.serve_forever,daemon=True).start()
        url=f"http://127.0.0.1:{app.server_port}"
        try:
            with sync_playwright() as pw:
                opts={"headless":True,"args":["--no-sandbox","--disable-dev-shm-usage"]}
                if os.environ.get("BROWSER_BIN"):opts["executable_path"]=os.environ["BROWSER_BIN"]
                browser=pw.chromium.launch(**opts);ctx=browser.new_context(locale="zh-CN",viewport={"width":1448,"height":1086})
                pg=ctx.new_page();errors=[];pg.on("pageerror",lambda e:errors.append(str(e)))
                pg.on("dialog",lambda d:d.accept())
                text="第一章 归来\n钟声从河对岸响起。\n第二章 旧宅\n掌心的车票边缘泛黄。\n第三章 雨夜车站\n林深在站台边抬起头。\n林深：又下雨了。"
                ch=ctx.request.post(url+"/api/split",data={"text":text}).json()["chapters"]
                premise="林深带着一张褪色的车票，回到离开三年的小城。"
                outline="归来 → 旧宅 → 雨夜车站：一张旧车票将失踪案引向灯塔。"
                key=ctx.request.post(url+"/api/project",data={"project":{"title":"雾中回声","text":text,"chapters":ch,"library":{"world":"河桥永远向东","people":"林深记得列车的颜色","notes":"不要发送此私人备注"},"writing":{"premise":premise,"outline":outline,"draft":"林深独自站在月台。"}}}).json()["project"]["id"]
                pg.goto(url,wait_until="networkidle");pg.set_default_timeout(7000);l=pg.locator
                # Use the user-facing project picker (may live in a collapsed disclosure).
                for ancestor in l("#projects").locator("xpath=ancestor::details[not(@open)]").all():
                    ancestor.locator(":scope > summary").click()
                l("#projects").select_option(key)
                expect(l("#project-title")).to_have_value("雾中回声")
                l('[data-tab="writer"]').first.click()
                expect(l('#cw-agents button')).to_have_count(7)
                l('[data-cw-role="character"]').click();l("#cw-instructions").fill("请检查林深为何回到车站。")
                l('[data-cw-context="people"]').check()
                l("#cw-run").click();expect(l("#cw-role-state")).to_have_text("待审阅")
                sent=LocalEditor.calls[0]["messages"][1]["content"]
                assert "林深记得列车的颜色" in sent and "河桥永远向东" not in sent and "不要发送" not in sent
                assert len(LocalEditor.calls)==1 and "人物塑造师" in LocalEditor.calls[0]["messages"][0]["content"]
                assert "请检查林深" in LocalEditor.calls[0]["messages"][1]["content"]
                expect(l("#review")).to_have_value("")
                l('[data-cw-side="output"]').click();expect(l("#cw-output-text")).to_contain_text("旧车票")
                with pg.expect_download() as info:l("#cw-download").click()
                assert "人物塑造师" in info.value.suggested_filename
                l('[data-cw-side="details"]').click();pg.evaluate("window.scrollTo(0,0)")
                pg.screenshot(path=str(out/"collaboration-inspector-desktop.png"))
                l("#cw-apply").click();expect(l("#review")).to_have_value(re.compile("人物塑造师"))
                expect(l("#cw-apply")).to_be_disabled(); l("#cw-filter").select_option("apply")
                expect(l("#cw-log")).to_contain_text("已采纳")
                for name in ("planner","world","stylist","continuity","facts","audio_script"):
                    l(f'[data-cw-role="{name}"]').click();l("#cw-run").click();expect(l("#cw-role-state")).to_have_text("待审阅")
                assert len(LocalEditor.calls)==7
                l("#cw-batch-open").click();expect(l("#cw-batch-dialog")).to_be_visible()
                l('#cw-batch-dialog input[value="world"]').check()
                expect(l("#cw-batch-summary")).to_contain_text("3 次模型调用")
                l("#cw-batch-start").click();expect(l("#feedback")).to_contain_text("3 项返回结果")
                assert len(LocalEditor.calls)==10 and LocalEditor.peak==2
                # The re-run character result is back under review, not silently accepted.
                l('[data-cw-role="character"]').click();expect(l("#cw-role-state")).to_have_text("待审阅")
                l("#cw-apply").click();expect(l("#cw-apply")).to_be_disabled()
                # Verify document is sent only on explicit approval.
                expect(l("#source-text")).to_have_value(text)
                l("#save").click();expect(l("#save-state")).to_contain_text("已保存")
                p=ctx.request.get(url+"/api/projects/"+key).json()["project"];saved=json.loads(p["writing"]["collaboration"])
                assert len(saved["outputs"])==7 and saved["outputs"]["character"]["applied"] and saved["notes"]["character"].startswith("请检查")
                pg.reload(wait_until="networkidle");l('[data-tab="writer"]').first.click()
                l('[data-cw-role="character"]').click();expect(l("#cw-apply")).to_have_text("已采纳")
                l('[data-cw-side="history"]').click();expect(l("#cw-history")).to_contain_text("已采纳")
                pg.set_viewport_size({"width":390,"height":844});l('[data-cw-side="details"]').click()
                assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
                pg.evaluate("window.scrollTo(0,0)");pg.screenshot(path=str(out/"collaboration-inspector-mobile.png"),full_page=True)
                assert not errors,errors
                ctx.close();browser.close()
        finally:
            app.shutdown();app.server_close();app.studio.pool.shutdown(wait=True);provider.shutdown();provider.server_close()
    print("PASS: all 7 independent roles, three-role batch with observed concurrency exactly two via loopback; inspect output, TXT download, no implicit writes, explicit adoption, persistent results and history, responsive desk/mobile, zero page errors")
if __name__=="__main__":run(sys.argv[1] if len(sys.argv)>1 else "/tmp/abs-collab-screens")
