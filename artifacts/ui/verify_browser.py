"""Optional browser acceptance: python artifacts/ui/verify_browser.py [output-dir].

Install Playwright and Chromium separately; set BROWSER_BIN for a local Chrome.
No hosted APIs, real manuscript, or real credentials are used. Real local FFmpeg
with the Flite filter is required. All application data is temporary. The local
stub below exercises provider-compatible writing and casting, not model quality.
"""
import io
import json
import os
import re
import time
import struct
import subprocess
import sys
import tempfile
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from studio.server import serve  # noqa: E402

EN = """Chapter 1 The Lighthouse
Night fell on Grey Point.
Mira: I can still see the water.
"Then keep the light on."
Chapter 2 The Return
At dawn the boat returned.
Ivo: We heard your bell through the fog."""
ZH = """第一章 港口来信
海风把信吹到了台阶上。
小满：这是谁留给我们的？
林澈：看，封口上画着一盏灯。
第二章 山顶灯房
钟声在山坡另一侧响起。
小满：趁天黑以前，我们把信送到。"""

class Provider(BaseHTTPRequestHandler):
    calls = []

    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        sys_prompt, user_prompt = (m["content"] for m in q["messages"])
        self.calls.append((q["model"], sys_prompt.split("。")[0]))
        if "有声书选角" in sys_prompt:
            passages = json.loads(user_prompt)["chapters"][0]["passages"]
            text = json.dumps({"assignments": [{"id": x["id"], "speaker": "Ivo"} for x in passages if x["speaker"] == "unknown"]})
        elif "大纲编辑" in sys_prompt:
            text = "让守灯人找到的一条线索，在结尾得到回应。"
        elif "大纲责任编辑" in sys_prompt:
            text = "第一章：暴风雨来临，守灯人听见海上的铃声。\n第二章：船员凭灯光重返港口。"
        elif "小说策划" in sys_prompt:
            text = "第一章：雾锁海岸。守灯人拾到一封信。\n第二章：灯光亮起，失踪的船回到港口。"
        elif "独立文学编辑" in sys_prompt:
            text = "伏笔已回收；可在最后一段增加风声和铃声的对比。"
        else:
            text = "Chapter 1 The Watch\nThe lantern burned until dawn.\nMira: Keep the light on."
        data = json.dumps({"choices": [{"message": {"content": text}, "finish_reason": "stop"}]}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def log_message(self, *_):
        pass

def sample_wav():
    out=io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(struct.pack("<h", 0)*1600)
    return out.getvalue()

def run():
    out = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).parent.resolve()
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="audio-book-studio-ui-") as tmp:
        provider = ThreadingHTTPServer(("127.0.0.1", 0), Provider)
        threading.Thread(target=provider.serve_forever,daemon=True).start()
        os.environ.update(STORY_BASE_URL=f"http://127.0.0.1:{provider.server_port}/v1", STORY_MODEL="local-fixture", AUDIOBOOK_TTS_PROVIDER="flite")
        app = serve(Path(tmp)/"db",0)
        threading.Thread(target=app.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as pw:
                opts = dict(headless=True,args=["--no-sandbox","--disable-dev-shm-usage"])
                if os.environ.get("BROWSER_BIN"): opts["executable_path"] = os.environ["BROWSER_BIN"]
                browser = pw.chromium.launch(**opts)
                desk = browser.new_context(viewport={"width":1420,"height":1000}, locale="zh-CN", accept_downloads=True)
                page = desk.new_page()
                errors=[]; page.on("pageerror",lambda e: errors.append(str(e)))
                page.on("dialog",lambda d:d.accept())
                page.goto(f"http://127.0.0.1:{app.server_port}"); page.set_default_timeout(8000)
                loc=page.locator
                tab=lambda t: loc(f'[data-tab="{t}"]').click()
                def snap(name):
                    page.evaluate("window.scrollTo(0,0)")
                    page.screenshot(path=str(out/name), full_page=True, animations="disabled")
                # Text file picker, deterministic Chinese chapter extraction and local saving.
                loc("#source-file").set_input_files({"name":"山海来信.txt","mimeType":"text/plain","buffer":ZH.encode()})
                expect(loc("#source-text")).to_have_value(ZH)
                loc("#split").click(); expect(loc(".toc-list li")).to_have_count(2)
                loc("#save").click(); expect(loc("#save-state")).to_have_text("已保存到本机")
                loc("#project-title").fill("山海来信 · 演播版"); loc("#save").click()
                expect(loc("#save-state")).to_have_text("已保存到本机")
                loc("#history-box > summary").click()
                loc("#history-list option:not([value=''])").first.wait_for(state="attached")
                loc("#restore-history").click(); expect(loc("#project-title")).to_have_value("山海来信")
                loc("#history-box > summary").click()
                snap("01-manuscript-desktop.png")
                # Real staged writing with a deterministic local provider, not a paid endpoint.
                tab("writer"); loc("#premise").fill("海岸、守灯人与一封迟到的信。两位角色的短篇。")
                loc("#write-full").click()
                expect(loc("#revision")).to_have_value(re.compile("lantern"),timeout=12000)
                assert len(Provider.calls)==6, Provider.calls
                # A professional workbench separates the flow diagram and its editable documents.
                tab_files = loc('[data-cw-view="files"]')
                if tab_files.count(): tab_files.click()
                loc('[data-stage="draft"]').click()
                expect(loc("#feedback")).to_contain_text("结果已更新")
                tab_flow = loc('[data-cw-view="flow"]')
                if tab_flow.count(): tab_flow.click()
                snap("02-writing-desktop.png")
                # Import English manuscript: bundled Flite voices speak English only.
                tab("scripts"); loc("#source-file").set_input_files({"name":"The Lighthouse.md","mimeType":"text/plain","buffer":EN.encode()})
                expect(loc("#source-text")).to_have_value(EN)
                loc("#split").click(); expect(loc("#toc .toc-list button").first).to_contain_text("Lighthouse")
                loc("#to-cast").click(); expect(loc(".segment")).to_have_count(3)
                loc("#cast-ai").click(); expect(loc("#feedback")).to_contain_text("已应用")
                loc("#cast-map select").first.select_option("flite:slt")
                loc(".segment select").nth(1).select_option("flite:awb")
                loc(".segment button").first.click()
                expect(loc("#preview-player")).to_have_attribute("src",re.compile(r"^/media/cache/"))
                end=time.monotonic()+10
                while time.monotonic()<end and not page.evaluate("document.querySelector('#preview-player').readyState >= 2"): time.sleep(.05)
                assert page.evaluate("document.querySelector('#preview-player').duration > 0")
                loc("#render").click()
                download_link = loc("#job-list a").first
                expect(download_link).to_contain_text("下载 M4B",timeout=60000)
                with page.expect_download() as info: download_link.click()
                book=Path(tmp)/"result.m4b"; info.value.save_as(book)
                tags=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_chapters","-of","json",str(book)]))
                assert [c["tags"]["title"] for c in tags["chapters"]]==["Chapter 1 The Lighthouse","Chapter 2 The Return"],tags
                snap("03-casting-desktop.png")
                # Standalone assembly with real uploaded PCM. Reorder, append clip, export WAV.
                tab("mix"); a=sample_wav()
                loc("#audio-files").set_input_files([{"name":"潮声.wav","mimeType":"audio/wav","buffer":a},{"name":"回港.wav","mimeType":"audio/wav","buffer":a}])
                expect(loc(".recording")).to_have_count(2)
                loc(".recording").last.get_by_role("button",name="上移").click()
                expect(loc(".recording input:not([type=file])").first).to_have_value("回港")
                loc(".recording input[type=file]").first.set_input_files({"name":"尾音.wav","mimeType":"audio/wav","buffer":a})
                expect(loc(".recording .hint").first).to_contain_text("尾音")
                loc("#mix-title").fill("海岸录音集"); loc("#mix-format").select_option("wav"); loc("#assemble").click()
                expect(download_link).to_contain_text("下载 WAV",timeout=60000)
                with page.expect_download() as info: download_link.click()
                w=Path(tmp)/"assembled.wav"; info.value.save_as(w)
                with wave.open(str(w),"rb") as f: assert 0.26<f.getnframes()/f.getframerate()<0.34
                snap("04-bindery-desktop.png")
                # All four workspaces must fit a narrow browser with no horizontal scrolling.
                page.set_viewport_size({"width":390,"height":844})
                for i,t in enumerate(["scripts","writer","cast","mix"],1):
                    tab(t)
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),t
                    snap(f"0{i}-{t}-mobile.png")
                # Reopen persisted project, then create a new project and run entire chain.
                page.reload()
                expect(loc("#job-list a")).to_have_count(1)  # standalone WAV only
                expect(loc("#job-list a")).to_have_text("下载 WAV")
                tab("cast"); expect(loc(".segment select").nth(1)).to_have_value("flite:awb")
                loc("#new-project").click();tab("writer")
                loc("#premise").fill("An English short story at the lighthouse.")
                loc("#write-book").click()
                expect(loc("#pane-cast")).to_be_visible(timeout=12000)
                expect(loc("#job-list a")).to_have_count(1,timeout=60000)  # new project only
                expect(loc("#job-list a")).to_have_text("下载 M4B")
                assert not errors,errors
                desk.close();browser.close()
        finally:
            app.shutdown();app.server_close();app.studio.pool.shutdown(wait=True)
            provider.shutdown();provider.server_close()
    print("PASS: DOM interactions, real project history, writing+cast contract, real Flite preview/M4B, chapter metadata, independent WAV assembly, mobile layout, reload, full chain; 8 screenshots")
if __name__=="__main__":run()
