"""Bilingual layout gate: checks text inside controls, not only document width."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import threading
from playwright.sync_api import expect, sync_playwright

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from capture_pro import sample_track
from studio.server import serve

SCAN=r"""() => {
 const selectors=['button','summary','.author-stats>div','.author-stats strong',
   '.author-assistant-title','.author-tool','.cw-step','.cw-agent-title','.cw-views',
   '.cw-context-line','.cw-log-text','.voice-tile .snd-voice-title','.sound-track-label',
   '.snd-status-item','.snd-seg-stamp','.sound-deliver .sound-help','.sound-tabs',
   '.rail-heading','.top-actions','.jobs .detail','.recording .hint',
   '.dialog-head h2','.panel-head h2','.drop strong','.drop span'];
 const ignore='.sr,[hidden],.chapter-label,.sound-copy,.sound-clip,.chapter-link[title],.cw-heading p,.snd-voice-title small,textarea,[contenteditable=true],#window-project,.crumb';
 const target=selectors.join(',');
 const allowed=(el)=>el.closest(ignore);
 const shown=e=>e.getClientRects().length&&getComputedStyle(e).visibility==='visible'&&!e.closest('[hidden]')&&!['inset(50%)','inset(50% 50% 50% 50%)'].includes(getComputedStyle(e).clipPath);
 const list=[],bad=new Set();
 function add(kind,e,s) {
   const key=[kind,e.id||String(e.className).slice(0,40)||e.tagName,s.trim().slice(0,72)].join('|');
   if(!bad.has(key)){bad.add(key);list.push(key);}
 }
 for(const e of document.querySelectorAll(target)) {
   if(!shown(e)||allowed(e))continue;
   if(e.clientWidth && e.scrollWidth-e.clientWidth>3 && !e.matches('.cw-step') &&
      !['auto','scroll'].includes(getComputedStyle(e).overflowX)) add('box-x',e,e.innerText||'');
   if(e.clientHeight && e.scrollHeight-e.clientHeight>3 &&
      !['auto','scroll'].includes(getComputedStyle(e).overflowY)) add('box-y',e,e.innerText||'');
 }
 // Text can extend into siblings while scrollWidth of the page is still unchanged.
 // Bound each line to the closest control/card, not to a clipping ancestor viewport.
 const walk=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
 while(walk.nextNode()) {
   const n=walk.currentNode, p=n.parentElement;
   if(!p||!n.textContent.trim()||!shown(p)||allowed(p))continue;
   const e=p.closest(target);if(!e||!shown(e))continue;
   const owner=e.getBoundingClientRect();
   if(owner.width<5||owner.height<5)continue;
   const range=document.createRange();range.selectNodeContents(n);
   for(const b of range.getClientRects()){
     if(b.width<0.5||b.height<0.5)continue;
     if(b.left<owner.left-3||b.right>owner.right+3||b.top<owner.top-3||b.bottom>owner.bottom+3)
       add('line',e,n.textContent);
   }
 }
 // Protected lanes must also fit together; wrapping a sibling must not create a collision.
 const top=document.querySelector('.top'),search=document.querySelector('#studio-search'),actions=document.querySelector('.top-actions');
 const parent=top.getBoundingClientRect(),sr=search.getBoundingClientRect(), ar=actions.getBoundingClientRect();
 if(ar.right>parent.right+2||ar.left<sr.right-2) add('toolbar-overlap',actions,actions.innerText);
 if(document.documentElement.scrollWidth>innerWidth+1) add('document',document.body,'viewport');
 return list;
}"""
NAMES={"zh-CN":{"import":"导入小说","settings":"语言与外观"},
       "en-US":{"import":"Import Novel","settings":"Language & Appearance"}}
STORY=("Chapter 1 A Very Long Chapter Title for Testing Compact Screen Layouts and Project Navigation\n"
       "The lighthouse stayed lit.\nAnastasia Moonriver: Wait until the ferry returns.\n"
       "李长川：别把门关上，灯塔还在发信号。\nNarrator: The last train was late.\n"
       "\nChapter 2 Earliest Train\nThe station was almost empty.")
CASES=("scripts","writer","cast","mix")
SIZES=((1448,1086),(1280,900),(1024,900),(768,844),(390,844))


def run(root,out,only=None):
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as d, sync_playwright() as pw:
        app=serve(Path(d),0)
        threading.Thread(target=app.serve_forever,daemon=True).start()
        base=f"http://127.0.0.1:{app.server_port}"
        config={"args":["--no-sandbox","--disable-dev-shm-usage"]}
        if os.getenv("BROWSER_BIN"):config["executable_path"]=os.environ["BROWSER_BIN"]
        browser=pw.chromium.launch(**config)
        failures={}
        def screen(p,case,loc,w):
            p.screenshot(path=str(out/f"{loc}-{w}-{case}.png"), full_page=w==390)
        try:
            for loc in NAMES:
                if only and loc not in only:continue
                ctx=browser.new_context(locale=loc,viewport={"width":1448,"height":1086})
                p=ctx.new_page(); p.set_default_timeout(10000)
                p.on("dialog",lambda x:x.accept())
                p.goto(base)
                with p.expect_file_chooser() as chosen:
                    p.get_by_role("button",name=NAMES[loc]["import"],exact=True).click()
                chosen.value.set_files({"name":"The Very Long Project Title Across Languages 有声书长标题.txt","mimeType":"text/plain","buffer":STORY.encode()})
                p.locator("#start-prepare").click()
                expect(p.locator(".chapter-link")).to_have_count(2)
                p.locator(".chapter-link").first.click()
                p.locator("#save").click()
                expect(p.locator("#feedback")).to_be_hidden(timeout=7200)
                p.locator(".window-nav [data-tab=mix]").click()
                p.locator("#audio-files").set_input_files([{"name":"An_independent_recording_with_a_very_long_file_name_that_must_wrap_around_at_phone_width_现成录音.wav","mimeType":"audio/wav","buffer":sample_track()}])
                expect(p.locator(".recording")).to_have_count(1)
                for w,h in SIZES:
                    p.set_viewport_size({"width":w,"height":h})
                    for case in CASES+("preferences","model"):
                        if case in CASES:
                            p.locator(f".window-nav [data-tab={case}]").click()
                            expect(p.locator(f"#pane-{case}")).to_be_visible()
                        elif case=="preferences":
                            p.get_by_role("button",name=NAMES[loc]["settings"],exact=True).first.click()
                            expect(p.locator("#locale-dialog")).to_be_visible()
                        else:
                            p.locator("#open-model-settings").click()
                            expect(p.locator("#model-settings")).to_be_visible()
                        p.evaluate("""async () => {await document.fonts.ready; window.scrollTo(0,0);
                            document.querySelector('#workspace').scrollTop=0;}""")
                        bad=p.evaluate(SCAN)
                        if bad:failures[f"{loc}/{w}/{case}"]=bad
                        if w in (1448,390):screen(p,case,loc,w)
                        if case not in CASES:p.keyboard.press("Escape")
                ctx.close()
        finally:
            browser.close();app.shutdown();app.studio.pool.shutdown(wait=True);app.server_close()
        (out/"fit.json").write_text(json.dumps(failures,ensure_ascii=False,indent=2))
        if failures:
            print(json.dumps(failures,ensure_ascii=False,indent=2))
            raise SystemExit(f"Text fit failed in {len(failures)} cases.")
        print("PASS: control-local text boxes fit across editor, collaboration, audio studio, bindery and two dialogs (2 locales × 5 viewports); screenshots recorded.")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("output",type=Path,nargs="?",default=Path("/tmp/studio-text-fit"))
    parser.add_argument("--locale",action="append")
    a=parser.parse_args()
    run(ROOT,a.output,a.locale)
