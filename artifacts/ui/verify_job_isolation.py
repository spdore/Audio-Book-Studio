"""Browser acceptance: books, recorder, fresh user data, delayed and obsolete results.

No remote API calls. Test normal controls first; separately inject an intentionally
stale localStorage jobs entry and hold one HTTP response to verify race handling.
"""
import hashlib
import os
import sys
import tempfile
import threading
import wave
from contextlib import contextmanager
from pathlib import Path
from playwright.sync_api import expect, sync_playwright
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from studio.server import serve
from studio import job_history
from unittest.mock import patch


@contextmanager
def server_at(data):
    s=serve(data,0)
    t=threading.Thread(target=s.serve_forever,daemon=True)
    t.start()
    try:
        yield f"http://127.0.0.1:{s.server_port}"
    finally:
        s.shutdown();s.studio.pool.shutdown(wait=True);s.server_close();t.join()


def run(out):
    out.mkdir(parents=True,exist_ok=True)
    for k in list(os.environ):
        if k.startswith(("STORY_","AUDIOBOOK_TTS_")):del os.environ[k]
    os.environ["AUDIOBOOK_TTS_PROVIDER"]="flite"
    with tempfile.TemporaryDirectory() as tmp,sync_playwright() as pw:
        d=Path(tmp)
        sample=d/"Rain Train.txt"
        sample.write_text("Chapter 1 Arrival\nThe train was early.\n\nChapter 2 Departure\nIt left the station.")
        wav=d/"Bell.wav"
        with wave.open(str(wav),"wb") as w:
            w.setparams((1,2,16000,0,"NONE",""));w.writeframes(b'\x01\x00'*8000)
        args={"args":["--no-sandbox","--disable-dev-shm-usage"]}
        if os.environ.get("BROWSER_BIN"):args["executable_path"]=os.environ["BROWSER_BIN"]
        browser=pw.chromium.launch(**args)
        errors=[]
        def fresh(base,mobile=False):
            ctx=browser.new_context(locale="zh-CN", accept_downloads=True,viewport={"width":390 if mobile else 1420,"height":844 if mobile else 960})
            p=ctx.new_page();p.on("pageerror",lambda e:errors.append(str(e)))
            p.on("dialog",lambda e:e.accept());p.goto(base);return ctx,p
        def button(p,label):p.get_by_role("button",name=label,exact=True).click()
        def book(p,title):
            p.get_by_role("combobox",name="打开项目").select_option(label=title)
            expect(p.get_by_role("textbox",name="当前项目名称")).to_have_value(title)
        def dl(p,format,file):
            link=p.get_by_role("link",name="下载 "+format)
            expect(link).to_be_visible(timeout=45000)
            with p.expect_download() as event:link.click()
            event.value.save_as(file);return hashlib.sha256(file.read_bytes()).hexdigest()
        with server_at(d/"db") as base:
            ctx,p=fresh(base)
            with p.expect_file_chooser() as picker:button(p,"导入小说")
            picker.value.set_files(sample)
            expect(p.get_by_role("heading",name="Chapter 1 Arrival")).to_be_visible()
            button(p,"整理成配音脚本");button(p,"音频工作台");button(p,"渲染并导出全书")
            first=dl(p,"M4B",d/"first.m4b")
            aid=p.get_by_role("combobox",name="打开项目").get_by_text("Rain Train").get_attribute("value")
            button(p,"新建项目");p.get_by_role("textbox",name="当前项目名称").fill("Second Book")
            button(p,"保存项目");expect(p.locator("#save-state")).to_have_text("已保存到本机")
            expect(p.locator("#job-list a")).to_have_count(0)
            button(p,"装订与导出");p.locator("#audio-files").set_input_files(wav)
            expect(p.locator(".recording")).to_have_count(1);p.locator("#mix-format").select_option("wav")
            button(p,"装订并导出");separate=dl(p,"WAV",d/"assembly.wav")
            ctx.close()
        with server_at(d/"db") as base:
            ctx,p=fresh(base,True);book(p,"Rain Train")
            assert first==dl(p,"M4B",d/"reopened.m4b")
            p.locator("#job-scope").scroll_into_view_if_needed()
            p.screenshot(path=str(out/"restored-project-mobile.png"),animations="disabled")
            book(p,"Second Book");expect(p.locator("#job-list a")).to_have_count(0)
            # Even a valid-looking old local browser queue must not become part of this book.
            p.add_init_script("""(() => { const key='audio-book-studio:workspace:1';
              const x=JSON.parse(localStorage.getItem(key));x.jobs=[{id:'a'.repeat(32),
                title:'WRONG BOOK HISTORY',status:'complete',url:'/media/exports/'+'a'.repeat(32)+'.m4b'}];
              localStorage.setItem(key,JSON.stringify(x));window.jobLegacyFixtureInjected=true;})()""")
            p.reload();assert p.evaluate("window.jobLegacyFixtureInjected")
            expect(p.get_by_text("WRONG BOOK HISTORY")).to_have_count(0)
            # Deliver A's *valid* job collection only AFTER opening B.
            started,release=threading.Event(),threading.Event()
            listing=job_history.list_jobs
            def delayed(studio,scope,project_id=None):
                result=listing(studio,scope,project_id)
                if project_id==aid:
                    started.set()
                    assert release.wait(15)
                return result
            with patch.object(job_history,"list_jobs",delayed):
                book(p,"Rain Train")
                assert started.wait(3)
                try:
                    book(p,"Second Book")
                    expect(p.locator("#job-scope")).not_to_contain_text("正在读取")
                    with p.expect_response(lambda r:r.url.endswith("/"+aid+"/jobs")):
                        release.set()
                finally:
                    release.set()
            p.wait_for_timeout(150)
            expect(p.locator("#job-list a")).to_have_count(0)
            button(p,"装订与导出");assert separate==dl(p,"WAV",d/"again.wav")
            expect(p.get_by_role("link",name="下载 M4B")).to_have_count(0)
            button(p,"查看未归类的旧任务");expect(p.locator("#job-list a")).to_have_count(0)
            button(p,"返回录音装订任务");expect(p.get_by_role("link",name="下载 WAV")).to_be_visible()
            button(p,"从列表移除");expect(p.locator("#job-list a")).to_have_count(0)
            ctx.close()
            ctx,p=fresh(base);button(p,"装订与导出");expect(p.locator("#job-scope")).not_to_contain_text("正在读取")
            expect(p.locator("#job-list a")).to_have_count(0);ctx.close()
        assert not errors,errors
        browser.close()
        print("PASS: independent M4B/WAV export; restart + fresh mobile profile recovers both byte-identically; stale local queue and delayed A response cannot leak into B; hide persists.")

if __name__=="__main__":run(Path(sys.argv[1]) if len(sys.argv)>1 else Path("/tmp/book-job-recovery"))
