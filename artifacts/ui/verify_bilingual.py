"""System locale, persisted locale/font settings, real form labels, no project rewrite."""
from pathlib import Path
import os
import sys
import tempfile
import threading
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from studio.server import serve


def main():
    images = Path(sys.argv[1]) if len(sys.argv)>1 else Path("/tmp/studio-bilingual")
    images.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as d, sync_playwright() as pw:
        app = serve(Path(d), 0)
        threading.Thread(target=app.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{app.server_port}"
        opt = {"args":["--no-sandbox","--disable-dev-shm-usage"]}
        if os.environ.get("BROWSER_BIN"): opt["executable_path"] = os.environ["BROWSER_BIN"]
        browser = pw.chromium.launch(**opt)
        failed=[]
        external=[]
        try:
            context = browser.new_context(locale="en-US",viewport={"width":1448,"height":1086},accept_downloads=True)
            def route(r):
                if r.request.url.startswith(base+"/"):
                    r.continue_()
                else:
                    external.append(r.request.url)
                    r.abort()
            context.route("**/*",route)
            p=context.new_page()
            p.on("pageerror",lambda x: failed.append(str(x)))
            p.on("response",lambda x: failed.append(f"{x.status} {x.url}") if x.status>=400 and '/static/' in x.url else None)
            p.goto(base)
            expect(p.locator("html")).to_have_attribute("lang","en")
            expect(p.get_by_role("button",name="Import Novel",exact=True)).to_be_visible()
            def change_language(language,font=None,english=True):
                title="Language & Appearance" if english else "语言与外观"
                p.get_by_role("button",name=title,exact=True).first.click()
                dialog=p.get_by_role("dialog",name=title,exact=True)
                expect(dialog).to_be_visible()
                dialog.locator("#ui-language").select_option(language)
                if font:dialog.locator("#ui-font").select_option(font)
                with p.expect_navigation():
                    dialog.get_by_role("button",name="Apply" if english else "应用",exact=True).click()
                expect(p.locator("html")).to_have_attribute("lang",{"system":"en","en":"en","zh-CN":"zh-CN"}[language])
            story="Chapter 1 The Pier\nA light was waiting at the pier.\nMira: That is our lamp.\n\nChapter 2 The Bell\nA bell rang in the fog."
            with p.expect_file_chooser() as files:
                p.get_by_role("button",name="Import Novel",exact=True).click()
            files.value.set_files({"name":"雾潮.txt","mimeType":"text/plain","buffer":story.encode()})
            expect(p.locator("#source-text")).to_have_value(story)
            p.locator("#start-prepare").click()
            expect(p.locator(".chapter-link")).to_have_count(2)
            p.locator(".chapter-link").first.click()
            p.locator("#save").click()
            expect(p.locator("#save-state")).to_contain_text("Saved")
            expect(p.locator("#feedback")).to_be_hidden(timeout=7500)
            p.evaluate("() => document.fonts.ready")
            # Noto is bundled. This catches missing routes / silent platform-font fallback.
            assert p.evaluate("() => [...document.fonts].some(f=>f.status==='loaded' && /Studio UI Sans/i.test(f.family))")
            assert p.evaluate("() => performance.getEntriesByType('resource').some(r=>r.name.includes('.woff2'))")
            p.screenshot(path=str(images/"01-English-Novel-Editor.png"))
            change_language("zh-CN","noto")
            expect(p.locator("html")).to_have_attribute("data-ui-font","noto")
            expect(p.locator("#source-text")).to_have_value(story)
            expect(p.locator("#project-title")).to_have_value("雾潮")
            expect(p.get_by_role("button",name="协作中心",exact=True).first).to_be_visible()
            p.reload()
            expect(p.locator("html")).to_have_attribute("lang","zh-CN")
            expect(p.locator("html")).to_have_attribute("data-ui-font","noto")
            change_language("system",english=False)
            expect(p.locator("#source-text")).to_have_value(story)
            p.get_by_role("button",name="Collaboration",exact=True).first.click()
            expect(p.get_by_role("heading",name="Agent Collaboration",exact=True)).to_be_visible()
            expect(p.locator("#cw-pipeline button")).to_have_count(5)
            p.screenshot(path=str(images/"02-English-Collaboration.png"))
            p.get_by_role("button",name="Audio Studio",exact=True).first.click()
            expect(p.get_by_role("heading",name="Voice Library",exact=True)).to_be_visible()
            expect(p.locator("#sound-tracks").get_by_text("Narration",exact=False).first).to_be_visible()
            p.screenshot(path=str(images/"03-English-Audio-Studio.png"))
            for width in (390,768,1024):
                p.set_viewport_size({"width":width,"height":844})
                assert p.evaluate("document.documentElement.scrollWidth<=innerWidth"),width
            expect(p.get_by_role("button",name="Language & Appearance",exact=True).first).to_be_visible()
            p.get_by_role("button",name="Bindery & Export",exact=True).first.click()
            expect(p.get_by_role("heading",name="Chapter Recordings",exact=True)).to_be_visible()
            z=browser.new_context(locale="zh-CN").new_page()
            z.goto(base)
            expect(z.locator("html")).to_have_attribute("lang","zh-CN")
            expect(z.get_by_role("button",name="导入小说",exact=True)).to_be_visible()
            assert not failed and not external,(failed,external)
            print("PASS: system en/zh, explicit override across reload, on-device font selection, unchanged manuscript and project title, four workspaces and narrow layouts; all assets served locally.")
        finally:
            browser.close()
            app.shutdown()
            app.studio.pool.shutdown(wait=True)
            app.server_close()


if __name__=="__main__":
    main()
