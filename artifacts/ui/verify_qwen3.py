"""Optional real Chromium → offline Qwen3 → M4B check. No model download or paid requests."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from studio import qwen3
from studio.server import serve


def main():
    if not qwen3.ready():
        sys.exit("Install the qwen3 extra and set AUDIOBOOK_QWEN3_MODEL_DIR first.")
    os.environ["AUDIOBOOK_TTS_PROVIDER"] = "qwen3"
    for k in list(os.environ):
        if k.startswith("STORY_"):
            os.environ.pop(k)
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/studio-qwen3-check")
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as d, sync_playwright() as pw:
        app = serve(Path(d), 0)
        threading.Thread(target=app.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{app.server_port}"
        try:
            opts = {"args": ["--no-sandbox", "--disable-dev-shm-usage", "--autoplay-policy=no-user-gesture-required"]}
            if os.environ.get("BROWSER_BIN"):
                opts["executable_path"] = os.environ["BROWSER_BIN"]
            browser = pw.chromium.launch(**opts)
            profile = browser.new_context(locale="zh-CN", accept_downloads=True, viewport={"width":1448,"height":1086})
            errors, requests = [], []
            def route(r):
                if r.request.url == url or r.request.url.startswith(url + "/"):
                    requests.append(r.request.url)
                    r.continue_()
                else:
                    errors.append(r.request.url)
                    r.abort()
            profile.route("**/*", route)
            page = profile.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.set_default_timeout(90000)
            page.goto(url)
            expect(page.locator("#provider-state")).to_contain_text("未配置写作模型")
            story = ("第一章 晚到的信\n天亮以前，许梨从重庆寄来一封信。\n许梨：你听，图书馆的屋顶有声音了。\n"
                     "\n第二章 一场雨\n阿屿：今天是归还日期。\n雨停了，图书馆的灯还亮着。\n")
            with page.expect_file_chooser() as chooser:
                page.get_by_role("button", name="导入小说", exact=True).click()
            chooser.value.set_files({"name":"潮汐图书馆.txt","mimeType":"text/plain","buffer":story.encode()})
            page.get_by_role("button", name="整理成配音脚本", exact=True).click()
            expect(page.locator(".chapter-link")).to_have_count(2)
            page.get_by_role("button", name="进入角色与配音 →", exact=True).click()
            expect(page.locator("#tts-state")).to_contain_text("Qwen3-TTS 0.6B · 离线")
            page.get_by_role("combobox", name="许梨默认声线").select_option("qwen3:vivian")
            page.get_by_role("combobox", name="阿屿默认声线").select_option("qwen3:dylan")
            page.get_by_role("button", name="试听此段", exact=True).first.click()
            page.wait_for_function("() => document.querySelector('#preview-player').currentTime > .15", timeout=90000)
            expect(page.locator("#sound-tracks .sound-clip svg").first).to_be_visible()
            page.locator("#sound-prepare").click()
            expect(page.locator("#sound-progress")).to_have_text("本页波形 2 / 2", timeout=90000)
            page.locator("#save").click()
            expect(page.locator("#save-state")).to_have_text("已保存到本机")
            expect(page.locator("#feedback")).to_be_hidden(timeout=8000)
            page.evaluate("() => document.querySelector('#workspace').scrollTop=0")
            page.screenshot(path=str(out/"Qwen3-TTS-离线配音实测.png"))
            files_before={x.name:hashlib.sha256(x.read_bytes()).digest() for x in (Path(d)/"cache").glob("*.wav")}
            assert len(files_before)==2, files_before
            page.get_by_role("button", name="渲染并导出全书", exact=True).click()
            link=page.get_by_role("link", name="下载 M4B", exact=True)
            expect(link).to_be_visible(timeout=150000)
            with page.expect_download() as received:
                link.click()
            export=out/"潮汐图书馆-Qwen3-TTS.m4b"
            received.value.save_as(export)
            records=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_chapters","-show_streams","-of","json",str(export)]))
            assert [x["tags"]["title"] for x in records["chapters"]]==["第一章 晚到的信","第二章 一场雨"],records
            assert records["streams"][0]["sample_rate"]=="24000"
            subprocess.run(["ffmpeg","-xerror","-v","error","-i",str(export),"-map","0:a:0","-f","null","-"],check=True)
            files_after={x.name:hashlib.sha256(x.read_bytes()).digest() for x in (Path(d)/"cache").glob("*.wav")}
            assert all(files_after[k]==v for k,v in files_before.items()) and len(files_after)==4
            assert not errors,errors
            assert not any(u.endswith(("/api/write","/api/cast")) for u in requests),requests
            browser.close()
            print("PASS: real 24 kHz Qwen3 preview, three voices, four clips, reused preview WAVs, M4B with two Chinese chapter titles; no model writing or external URL.")
        finally:
            app.shutdown()
            app.studio.pool.shutdown(wait=True)
            app.server_close()


if __name__ == "__main__":
    main()
