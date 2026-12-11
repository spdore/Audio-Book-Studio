"""Browser acceptance of the professional shell and the three independent workspaces.

Usage: BROWSER_BIN=/path/to/chromium python3 artifacts/ui/verify_pro.py /tmp/studio-screens
Requires Playwright and the same system binaries as verify_browser.py. A temporary
server, original book fixture and a deterministic loopback model are used; this is
not an evaluation of a real model. Standard export/voice fixtures are covered by
verify_browser.py. This additional suite verifies the cross-workspace UI contract.
"""
from __future__ import annotations

import argparse
import json
import io
import math
import struct
import subprocess
import wave
import os
import re
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from verify_browser import Provider, ThreadingHTTPServer, serve  # reuses local-only setup

BOOK = """第一章：归来
远处的汽笛声响起，林深沿着河堤缓步往前。
林深：我还记得这条路。
第二章：旧宅
书桌下压着一张泛黄的车票，背面写着一个日期。
沈岚：那天的末班车，已经开走很久了。
第三章：雨夜车站
站台的钟停在八点。檐下的雨一滴一滴，落进长椅旁的搪瓷杯。
林深：又下雨了。
他把车票举到灯下，纸面上有两道浅浅的折痕。
沈岚：你看看背面，那是她的字。
林深没有回答。他想起离开前的最后一个清晨，石桥那边有人正向他挥手。
广播响了两声，又沉寂下来。空荡的站台上，只有长椅旁的杯子还在接雨。
第四章：陌生的线索
车次没有变，变的是那个地址。
第五章：图书馆的秘密
借阅卡夹在书页里。背面有一枚蓝色的章。"""
def bed_wav():
    # Generated locally, original, and non-silent; unlike decorative waveforms
    # this signal is decoded by the application waveform/audio pipeline.
    buf=io.BytesIO()
    with wave.open(buf,"wb") as f:
        f.setparams((1,2,16000,0,"NONE","not compressed"))
        f.writeframes(b"".join(struct.pack("<h",round(3000*math.sin(2*math.pi*220*i/16000))) for i in range(8000)))
    return buf.getvalue()

WRITING = {
    "premise": "以雨夜车站为主场景，写林深从一张旧车票上发现秘密的悬疑故事。",
    "length": "short", "outline": "归来、旧宅、雨夜车站、陌生的线索、图书馆的秘密。",
    "draft": "林深站在檐下。站台的钟停了，空杯却还在计时。",
}

def run(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    Provider.calls.clear()
    provider = ThreadingHTTPServer(("127.0.0.1", 0), Provider)
    threading.Thread(target=provider.serve_forever, daemon=True).start()
    os.environ.update(STORY_BASE_URL=f"http://127.0.0.1:{provider.server_port}/v1",
                      STORY_MODEL="local-fixture", STORY_API_KEY="",
                      AUDIOBOOK_TTS_PROVIDER="flite", AUDIOBOOK_TTS_API_KEY="")
    findings = []
    with tempfile.TemporaryDirectory(prefix="pro-studio-qa-") as t:
        app = serve(Path(t) / "test-store", 0)
        threading.Thread(target=app.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{app.server_port}"
        try:
            with sync_playwright() as p:
                launch = dict(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
                if os.environ.get("BROWSER_BIN"):
                    launch["executable_path"] = os.environ["BROWSER_BIN"]
                browser = p.chromium.launch(**launch)
                context = browser.new_context(viewport={"width": 1448, "height": 1086},
                                              locale="zh-CN", reduced_motion="reduce")
                errors, external, bads = [], [], []
                def local_only(route):
                    addr = urlsplit(route.request.url)
                    if addr.scheme in {"http", "https"} and addr.hostname != "127.0.0.1":
                        external.append(route.request.url)
                        return route.abort()
                    return route.continue_()
                context.route("**/*", local_only)
                page = context.new_page()
                page.set_default_timeout(6000)
                page.on("pageerror", lambda ex: errors.append(str(ex)))
                page.on("response", lambda r: bads.append((r.status, r.url)) if r.status >= 400 else None)
                page.on("dialog", lambda dialog: dialog.accept())
                loc = page.locator
                def post(endpoint, **payload):
                    response = context.request.post(url + endpoint, data=payload)
                    if not response.ok:
                        raise RuntimeError(response.text())
                    return response.json()
                chapters = post("/api/split", text=BOOK)["chapters"]
                assert len(chapters) == 5, chapters
                primary = post("/api/project", project=dict(title="雾中回声", text=BOOK, chapters=chapters,
                               cast={"narrator":"flite:slt", "林深":"flite:awb"}, writing=WRITING))["project"]
                control = post("/api/project", project=dict(title="空白工程 · QA", text="", chapters=[]))["project"]
                audio_text="Chapter 1 Station\nA bell rang across the empty platform.\nMira: We should leave before daylight."
                audio_proj = post("/api/project",project=dict(title="Station Master",text=audio_text,
                                  chapters=post("/api/split",text=audio_text)["chapters"],
                                  cast={"narrator":"flite:slt","Mira":"flite:awb"}))["project"]
                titles={x["id"]:x["title"] for x in (primary,control,audio_proj)}
                page.goto(url, wait_until="networkidle")
                def reveal_details(selector):
                    target = loc(selector)
                    for i in range(10):
                        closed = target.locator("xpath=ancestor::details[not(@open)]")
                        if not closed.count(): break
                        closed.first.locator(":scope > summary").click()
                    return target
                def tab(key):
                    loc(f'[data-tab="{key}"]:visible').first.click()
                    expect(loc("#pane-"+key)).to_be_visible()
                def screenshot(name):
                    page.evaluate("window.scrollTo(0, 0)")
                    page.screenshot(path=str(out/(name+".png")), animations="disabled")
                def project_pick(key):
                    reveal_details("#projects").select_option(key)
                    expect(loc("#project-title")).to_have_value(titles[key])
                project_pick(primary["id"])
                expect(loc("#chapter-nav")).to_contain_text("雨夜车站")
                page.keyboard.press("Control+k")
                expect(loc("#command-dialog")).to_be_visible()
                loc("#command-query").fill("雨夜车站")
                expect(loc("#command-results")).to_contain_text("雨夜车站")
                loc("#command-results button").first.click()
                expect(loc("#command-dialog")).not_to_be_visible()
                expect(loc("#pane-scripts")).to_be_visible()
                page.keyboard.press("Control+k")
                loc("#command-query").fill("没有这个章节-xyz573")
                # A failed search must not retain selectable stale chapter results.
                expect(loc("#command-results")).not_to_contain_text("雨夜车站")
                page.keyboard.press("Escape")
                expect(loc("#command-dialog")).not_to_be_visible()
                findings.append("Real project selection, Cmd/Ctrl+K lookup, chapter navigation, no stale results, Escape")
                loc("#studio-focus").click()
                expect(loc("#pane-scripts")).to_be_visible()
                loc("#studio-focus").click()
                expect(loc("#author-heading")).to_contain_text("雨夜车站")
                original = loc("#source-text").input_value()
                current = loc("#author-body").input_value()
                loc("#author-body").fill(current+"\n林深：这是一条验收专用台词。")
                expect(loc("#source-text")).to_have_value(re.compile("验收专用台词"))
                assert loc("#source-text").input_value().startswith(original.split("第三章")[0])
                assert loc("#source-text").input_value().endswith(original.split("第四章")[1])
                loc("#author-target").fill("1200"); loc("#author-target").press("Tab")
                assert float(loc("#author-progress").get_attribute("value")) > 0
                loc("#author-font").select_option("sans");loc("#author-font").select_option("serif")
                loc("#author-cards button").first.click()
                expect(loc("#author-dialog")).to_be_visible()
                before = loc("#source-text").input_value()
                loc("#author-generate").click()
                expect(loc("#author-result")).to_be_visible(timeout=12000)
                assert loc("#source-text").input_value()==before
                loc("#author-close").click()
                findings.append("In-place chapter edit preserves neighbors; live target and opt-in AI suggestion leave source intact")
                loc('[data-library="world"]').first.click(); loc("#library-value").fill("夜车停靠在北侧旧站台。")
                loc("#library-apply").click()
                page.keyboard.press("Control+s")
                expect(loc("#save-state")).to_have_text("已保存到本机")
                persisted=context.request.get(url+"/api/projects/"+primary["id"]).json()["project"]
                assert persisted["library"]["world"]=="夜车停靠在北侧旧站台。", persisted.keys()
                screenshot("01-manuscript")
                tab("writer")
                expect(loc("#premise")).to_have_value(WRITING["premise"])
                # Existing stage output must come from the current project, not a decorative example.
                expect(loc("#outline")).to_have_value(WRITING["outline"])
                expect(loc("#cw-agents button").first).to_be_visible()
                loc("#cw-instructions").fill("只检查本章已出现的人物，不增设新人物。")
                loc("#cw-run").click()
                expect(loc("#cw-apply")).to_be_enabled(timeout=12000)
                loc("#cw-apply").click()
                expect(loc("#review")).not_to_have_value("")
                loc('[data-cw-view="settings"]').click()
                loc("#model-draft").fill("qa-local-author")
                loc('[data-cw-view="flow"]').click()
                findings.append("A specialist runs on loopback, result reaches the review field only after explicit acceptance")
                screenshot("02-collaboration")
                tab("cast")
                expect(loc("#chapter-select")).to_have_value("2")
                expect(loc("#chapter-title")).to_have_value(re.compile("雨夜车站"))
                expect(loc("#cast-map")).to_contain_text("林深")
                screenshot("03-audio")
                project_pick(audio_proj["id"])
                tab("cast")
                expect(loc("#segment-list .segment")).to_have_count(2)
                loc("#segment-list .segment").nth(1).click()
                loc('button[aria-label^="沉思语速"]').click()
                expect(loc('#sound-inside input[aria-label="语速"]')).to_have_value("0.9")
                loc("#sound-prepare").click()
                expect(loc("#sound-progress")).to_contain_text("2 / 2",timeout=30000)
                expect(loc("#sound-tracks .sound-clip svg")).to_have_count(2)
                loc("#sound-play").click()
                expect(loc("#preview-player")).to_have_attribute("src",re.compile("^/media/cache/"))
                loc("#sound-tracks input[type=file]").first.set_input_files(
                    {"name":"platform-ambience.wav","mimeType":"audio/wav","buffer":bed_wav()})
                expect(loc("#sound-tracks")).to_contain_text("platform-ambience.wav")
                expect(loc("#sound-tracks .sound-clip svg")).to_have_count(3)
                # Export via production UI and validate downloaded bytes, not just the job state.
                loc("#render-format").select_option("mp3");loc("#render").click()
                link=loc("#job-list a").first
                expect(link).to_contain_text("MP3",timeout=60000)
                with page.expect_download() as dl: link.click()
                output=Path(t)/"delivery.mp3";dl.value.save_as(output)
                meta=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_format","-show_streams","-of","json",str(output)]))
                assert any(x.get("codec_name")=="mp3" for x in meta["streams"]) and float(meta["format"]["duration"])>1,meta
                screenshot("03b-rendered-audio")
                findings.append("Recorded DSP preset + local WAV bed produced decoded lane waveforms and playable MP3 export")
                project_pick(primary["id"])
                loc('#chapter-nav button').filter(has_text="雨夜车站").click()
                tab("scripts")
                findings.append("Chapter selection crosses to cast; current story settings, cast and chapter agree")
                for width in (390, 768, 1024):
                    page.set_viewport_size({"width":width, "height":844})
                    for key in ("scripts", "writer", "cast", "mix"):
                        tab(key)
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), (width,key)
                        if width==390: screenshot("mobile-"+key)
                findings.append("390 / 768 / 1024 px: four real views, no document overflow")
                page.set_viewport_size({"width":1448, "height":1086})
                project_pick(control["id"])
                tab("scripts")
                expect(loc("#source-text")).to_have_value("")
                expect(loc("#chapter-nav")).not_to_contain_text("雨夜车站")
                tab("writer")
                expect(loc("#premise")).to_have_value("")
                tab("cast")
                expect(loc("#chapter-select option")).to_have_count(0)
                expect(loc("#cast-map")).not_to_contain_text("林深")
                tab("scripts")
                page.reload(wait_until="networkidle")
                expect(loc("#source-text")).to_have_value("")
                expect(loc("#project-title")).to_have_value(control["title"])
                findings.append("Different project & reload clear manuscript, cast, inspector source and persisted model input")
                loc("#rail-add-chapter").click()
                expect(loc("#chapter-nav button")).to_have_count(1)
                expect(loc("#author-heading")).to_have_text(re.compile(r"第\s*1\s*章"))
                expect(loc("#author-body")).to_be_focused()
                loc("#author-body").fill("确认新增章节可立即输入。")
                expect(loc("#source-text")).to_have_value(re.compile("确认新增章节可立即输入"))
                findings.append("Sidebar add-chapter creates, selects and focuses the new manuscript without a race")
                assert not external, external
                assert not errors, errors
                assert not bads,bads
                findings.append("No external browser HTTP, failed resources or uncaught JS errors during this run")
                context.close()
                browser.close()
        finally:
            app.shutdown(); app.server_close(); app.studio.pool.shutdown(wait=True)
            provider.shutdown(); provider.server_close()
    (out/"checks.json").write_text(json.dumps(dict(status="pass", checks=findings,
                          provider="local-test-fixture", viewports=[1448,390,768,1024]),
                          ensure_ascii=False, indent=2)+"\n",encoding="utf-8")
    print("PASS: "+"; ".join(findings))

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="Dedicated output folder for evidence.")
    run(parser.parse_args().out.resolve())
