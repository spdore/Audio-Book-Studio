"""Capture real UI screenshots with synthetic manuscripts and localhost test services.

Run with Python Playwright/Chromium, FFmpeg/ffprobe and the Flite filter.
The fiction and outputs are original test fixtures, not user manuscripts.
"""
import io
import json
import math
import random
import struct
import wave
import os
from pathlib import Path
import sys
import tempfile
import threading

from playwright.sync_api import expect, sync_playwright

from verify_browser import Provider, ROOT, ThreadingHTTPServer, serve

ZH = (ROOT / "examples/mist-echo.txt").read_text()
EN = """Chapter 1 The Return
The town had changed since Lin left.
Chapter 2 The Old House
The train ticket still lay in the drawer.
Chapter 3 The Night Station
Rain drummed on the metal roof of the station.
Lin: It is raining again.
He looked toward the tracks until they disappeared in the fog.
Su: I will explain everything. Meet me in the waiting room at eight.
For three years, he had pictured that room with the lights turned off.
Lin: Then I had better catch the last train.
The light in the waiting room did not go out.
Chapter 4 The Clue
There were two cups of tea by the window.
Chapter 5 The Library
The old newspaper revealed the name of a second passenger.
Chapter 6 Echoes
The fog lifted just before dawn."""

class StudioFixture(Provider):
    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        prompt = " ".join(m["content"] for m in q["messages"])
        if "媒体" in prompt or "配音" in prompt:
            val = "旁白：雨声比脚步声更近了。\n林深：又下雨了。\n苏遥：来候车室，我会告诉你真相。"
        elif "大纲" in q["messages"][0]["content"][:80]:
            val = "第一幕：林深在雨中回到站台。\n第二幕：陌生短信改变了他的计划。\n第三幕：他带着未解的疑问走向候车室。"
        else:
            val = "人物动机：让林深在看到短信前认出候车室的灯，以呼应第一章的归来。保留‘她终究没有回来’，这句适合段落留白。"
        data = json.dumps({"choices": [{"message": {"content": val}, "finish_reason": "stop"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

def sample_track(music=False):
    out=io.BytesIO()
    rng=random.Random(18)
    with wave.open(out,'wb') as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(16000)
        samples=[]
        for i in range(48000):
            t=i/16000
            env=.55+.40*math.sin(math.pi*t/3)**2
            value=(math.sin(2*math.pi*146.83*t)+.4*math.sin(2*math.pi*220*t))/2 if music else rng.uniform(-1,1)
            samples.append(round(value*11800*env))
        f.writeframes(struct.pack('<'+'h'*len(samples),*samples))
    return out.getvalue()

def main():
    out = Path(sys.argv[1]) if len(sys.argv)>1 else ROOT / "docs" / "pro-screens"
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="studio-pro-demo-") as temp:
        provider = ThreadingHTTPServer(("127.0.0.1",0), StudioFixture)
        threading.Thread(target=provider.serve_forever, daemon=True).start()
        os.environ.update(STORY_BASE_URL=f"http://127.0.0.1:{provider.server_port}/v1", STORY_MODEL="local-fixture", AUDIOBOOK_TTS_PROVIDER="flite")
        app = serve(Path(temp)/"project",0)
        threading.Thread(target=app.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as pw:
                args={"args":["--no-sandbox","--disable-dev-shm-usage"]}
                if os.environ.get("BROWSER_BIN"): args["executable_path"]=os.environ["BROWSER_BIN"]
                browser=pw.chromium.launch(**args)
                page=browser.new_page(viewport={"width":1448,"height":1086},locale="zh-CN",device_scale_factor=1)
                page.on("dialog",lambda dialog:dialog.accept())
                errors=[];page.on("pageerror",lambda error:errors.append(str(error)))
                page.goto(f"http://127.0.0.1:{app.server_port}")
                page.set_default_timeout(11000)
                loc=page.locator
                def nav(tab):loc('[data-tab="'+tab+'"]').click()
                def import_book(title,text):
                    loc("#source-file").set_input_files({"name":title+".txt","mimeType":"text/plain","buffer":text.encode()})
                    expect(loc("#source-text")).to_have_value(text)
                    loc("#project-title").fill(title)
                    loc("#split").click()
                    expect(loc(".chapter-link")).to_have_count(6)
                    loc("#save").click()
                    expect(loc("#save-state")).to_have_text("已保存到本机")
                    loc(".chapter-link").nth(2).click()
                def shot(name, mobile=False):
                    if mobile:
                        page.set_viewport_size({"width":390,"height":844})
                        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),name
                    page.evaluate("window.scrollTo(0,0)")
                    page.screenshot(path=str(out/(name+".png")),full_page=mobile,animations="disabled")
                    if mobile:page.set_viewport_size({"width":1448,"height":1086})
                import_book("雾中回声",ZH)
                expect(loc("#author-heading")).to_contain_text("雨夜车站")
                shot("01-writing");shot("01-writing-mobile",True)
                nav("writer");loc("#premise").fill("第三章｜雨夜车站。让主人公林深在陌生短信抵达前主动做出一个选择，并埋下旧车票的伏笔。")
                loc("#write-full").click()
                expect(loc("#revision")).not_to_have_value("",timeout=25000)
                loc("#cw-instructions").fill("核对林深是否在收到短信前已有能够推动情节的动机。给出两处具体改进。")
                loc("#cw-run").click()
                expect(loc("#cw-role-state")).to_have_text("待审阅")
                loc("#save").click();expect(loc("#save-state")).to_have_text("已保存到本机")
                shot("02-collaboration");shot("02-collaboration-mobile",True)
                nav("scripts")
                import_book("雾中回声 · 英语配音样例",EN)
                nav("cast")
                expect(loc("#segment-list .segment")).to_have_count(7)
                loc("#cast-map select").first.select_option("flite:slt")
                loc("#segment-list .segment").nth(1).locator("select").select_option("flite:awb")
                loc("#segment-list .segment").nth(1).click()
                loc("#sound-prepare").click()
                expect(loc("#sound-progress")).to_have_text("本页波形 7 / 7",timeout=60000)
                loc('[aria-label="添加环境音轨素材"]').set_input_files({"name":"合成雨声样例.wav","mimeType":"audio/wav","buffer":sample_track()})
                expect(loc("#sound-tracks")).to_contain_text("合成雨声样例.wav")
                loc('[aria-label="添加音乐轨素材"]').set_input_files({"name":"合成音乐样例.wav","mimeType":"audio/wav","buffer":sample_track(True)})
                expect(loc("#sound-tracks")).to_contain_text("合成音乐样例.wav")
                # All four lanes have waveforms from real PCM (two TTS tracks, two uploaded local clips).
                expect(loc("#sound-tracks .sound-clip svg")).to_have_count(9,timeout=15000)
                loc("#save").click();expect(loc("#save-state")).to_have_text("已保存到本机")
                shot("03-production");shot("03-production-mobile",True)
                nav("mix")
                loc("#audio-files").set_input_files([
                    {"name":"01 归来.wav","mimeType":"audio/wav","buffer":sample_track()},
                    {"name":"02 雨夜车站.wav","mimeType":"audio/wav","buffer":sample_track(True)}
                ])
                expect(loc(".recording")).to_have_count(2)
                loc("#mix-title").fill("雾中回声 · 演示录音集")
                loc("#assemble").click()
                expect(loc("#job-list a")).to_have_count(1,timeout=40000)
                shot("04-bindery");shot("04-bindery-mobile",True)
                assert not errors,errors
                browser.close()
        finally:
            app.shutdown();app.server_close();app.studio.pool.shutdown(wait=True)
            provider.shutdown();provider.server_close()
if __name__=="__main__":
    main()
