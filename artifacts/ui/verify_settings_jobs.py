"""Combined fresh-user walkthrough: configuration, real export and reopened jobs.

No seeded database, no direct application API writes, no external provider.
Use a temporary loopback fixture and actual export/download through visible controls.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from contextlib import contextmanager

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from studio.server import serve

BOOK = """Chapter 1 Station
The light in the station was still on.
Nell: We have time to catch the last train.

Chapter 2 River
The fog lifted just before dawn.
Nell: We made it.
"""
SYNOPSIS = "An unpublished fixture about a night train, this passage is not for the connection test."
class Model(BaseHTTPRequestHandler):
    calls = []
    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.calls.append((self.path, self.headers.get("Authorization"), payload))
        body = json.dumps({"choices":[{"message":{"content":"Chapter 1 Station\nThe fog was finally lifting."},"finish_reason":"stop"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *_): pass

@contextmanager
def running(data):
    server = serve(data,0)
    t = threading.Thread(target=server.serve_forever,daemon=True)
    t.start()
    try:
        yield "http://127.0.0.1:" + str(server.server_port)
    finally:
        server.shutdown()
        server.studio.pool.shutdown(wait=True)
        server.server_close()
        t.join(timeout=3)

def click(page, name):
    page.get_by_role("button",name=name,exact=True).click()
def save(page):
    click(page,"保存项目")
    expect(page.get_by_text("已保存到本机",exact=True)).to_be_visible()
def import_book(page, path):
    with page.expect_file_chooser() as chosen:
        click(page,"导入小说")
    chosen.value.set_files(path)
    expect(page.get_by_role("heading",name="Chapter 1 Station")).to_be_visible()
    click(page,"整理成配音脚本")
    expect(page.get_by_text("2 章 · 4 段",exact=True)).to_be_visible()
def save_to(page, link, target):
    expect(link).to_be_visible(timeout=45000)
    with page.expect_download() as event:
        link.click()
    event.value.save_as(target)
    return hashlib.sha256(target.read_bytes()).hexdigest()

def config_in_ui(page,origin,out):
    click(page,"模型设置")
    d=page.get_by_role("dialog")
    d.get_by_label("服务地址").fill(origin+"/v1")
    d.get_by_label("模型名称").fill("fixture-model")
    d.get_by_label("API 密钥").fill("unit-run-key")
    d.get_by_role("button",name="保存设置",exact=True).click()
    expect(d.get_by_role("button",name="测试连接",exact=True)).to_be_enabled()
    expect(d.get_by_text(re.compile("已保存"))).to_be_visible()
    assert not Model.calls,Model.calls
    d.get_by_role("button",name="测试连接",exact=True).click()
    expect(d.get_by_text(re.compile("连接成功|测试通过"))).to_be_visible(timeout=16000)
    expect(d.get_by_label("API 密钥")).to_have_value("")
    page.screenshot(path=str(out/"01-model-settings.png"),animations="disabled")
    d.get_by_role("button",name="关闭",exact=True).click()
def reopened_in_ui(page):
    click(page,"模型设置")
    d=page.get_by_role("dialog")
    expect(d.get_by_label("模型名称")).to_have_value("fixture-model")
    expect(d.get_by_label("API 密钥")).to_have_value("")
    d.get_by_role("button",name="关闭",exact=True).click()
def run():
    out = Path(sys.argv[1]) if len(sys.argv)>1 else Path("/tmp/studio-settings-jobs")
    out.mkdir(parents=True, exist_ok=True)
    for k in list(os.environ):
        if k.startswith(("STORY_","AUDIOBOOK_TTS_")): del os.environ[k]
    os.environ["AUDIOBOOK_TTS_PROVIDER"]="flite"
    provider = ThreadingHTTPServer(("127.0.0.1",0),Model)
    th = threading.Thread(target=provider.serve_forever, daemon=True); th.start()
    origin = "http://127.0.0.1:" + str(provider.server_port)
    with tempfile.TemporaryDirectory(prefix="studio-settings-jobs-") as tmp, sync_playwright() as pw:
        work = Path(tmp)
        sample = work/"Night Train.txt"; sample.write_text(BOOK)
        args={"args":["--no-sandbox","--disable-dev-shm-usage"]}
        if os.environ.get("BROWSER_BIN"): args["executable_path"]=os.environ["BROWSER_BIN"]
        browser=pw.chromium.launch(**args)
        def session(base,mobile=False):
            c=browser.new_context(locale="zh-CN", accept_downloads=True,viewport={"width":390 if mobile else 1440,"height":844 if mobile else 900},has_touch=mobile)
            p=c.new_page(); p.set_default_timeout(9000)
            p.on("pageerror",lambda e:errors.append(str(e)))
            p.on("dialog",lambda dialog:dialog.accept())
            p.goto(base)
            return c,p
        errors=[]
        with running(work/"data") as base:
            c,p=session(base)
            import_book(p,sample); save(p)
            click(p,"协作中心")
            p.get_by_role("textbox",name="创作目标").fill(SYNOPSIS)
            config_in_ui(p,origin,out)
            assert len(Model.calls)==1,Model.calls
            assert SYNOPSIS not in json.dumps(Model.calls)
            assert "unit-run-key" in str(Model.calls[0][1])
            click(p,"任务文档")
            click(p,"生成大纲")
            expect(p.get_by_role("textbox",name="章节大纲")).to_have_value(re.compile("fog was finally lifting"))
            assert len(Model.calls)==2
            assert SYNOPSIS in json.dumps(Model.calls[1],ensure_ascii=False)
            click(p,"小说创作")
            save(p)
            click(p,"音频工作台")
            click(p,"渲染并导出全书")
            m4b=p.get_by_role("link",name="下载 M4B")
            first_hash=save_to(p,m4b,work/"first.m4b")
            chapters=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_chapters","-of","json",str(work/"first.m4b")]))["chapters"]
            assert [ch["tags"]["title"] for ch in chapters]==["Chapter 1 Station","Chapter 2 River"]
            click(p,"新建项目")
            p.get_by_role("textbox",name="当前项目名称").fill("Another Project")
            save(p)
            c.close()
        with running(work/"data") as base:
            c,p=session(base,True)
            projects=p.get_by_role("combobox",name="打开项目")
            projects.select_option(label="Night Train")
            expect(p.get_by_role("textbox",name="当前项目名称")).to_have_value("Night Train")
            link=p.get_by_role("link",name="下载 M4B")
            assert save_to(p,link,work/"restored.m4b")==first_hash
            p.screenshot(path=str(out/"02-fresh-browser-job.png"),animations="disabled")
            projects.select_option(label="Another Project")
            expect(p.get_by_role("textbox",name="当前项目名称")).to_have_value("Another Project")
            expect(link).to_have_count(0)
            click(p,"协作中心")
            reopened_in_ui(p)
            assert not errors,errors
            c.close()
        browser.close()
    provider.shutdown();provider.server_close();th.join(timeout=3)
    print("PASS: UI saves model without request, explicitly tests only a fixture, actual two-chapter M4B, server restart + fresh narrow browser restores same download, other project stays separate.")

if __name__ == "__main__":
    run()
