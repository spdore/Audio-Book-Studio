"""Browser check of the production desk with actual local speech and a generated test bed."""
import io, json, math, os, re, struct, sys, tempfile, threading, wave
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from studio.server import serve

def main():
    with tempfile.TemporaryDirectory() as td:
        os.environ['AUDIOBOOK_TTS_PROVIDER']='flite'
        server=serve(Path(td)/'db',0); threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as pw:
                opts={'headless':True,'args':['--no-sandbox','--disable-dev-shm-usage']}
                if binary:=os.getenv('BROWSER_BIN'): opts['executable_path']=binary
                browser=pw.chromium.launch(**opts); ctx=browser.new_context(locale="zh-CN", viewport={'width':1440,'height':970});p=ctx.new_page()
                errs=[];p.on('pageerror',lambda e:errs.append(str(e)));p.on('dialog',lambda d:d.accept());p.set_default_timeout(8000)
                p.goto(f'http://127.0.0.1:{server.server_port}');p.locator('#source-file').set_input_files({'name':'Lighthouse.txt','mimeType':'text/plain','buffer':b'Chapter 1 The Rain\nIt was raining on the platform.\nLin: We should go.\nThe train was waiting.'})
                expect(p.locator('#source-text')).to_have_value(re.compile('The Rain'));p.locator('#split').click();expect(p.locator('.toc-list li')).to_have_count(1)
                p.locator('[data-tab="cast"]').click();expect(p.locator('.sound-line')).to_have_count(3);p.locator('.sound-line').nth(1).click()
                p.get_by_role('button',name='沉思语速、音高和句后停顿').click()
                assert float(p.get_by_label('语速',exact=True).input_value())==.9
                p.locator('#sound-prepare').click();expect(p.locator('#sound-progress')).to_have_text('本页波形 3 / 3',timeout=20000);assert p.locator('.sound-lane .sound-clip svg').count()==3
                p.locator('#sound-play').click(); expect(p.locator('#preview-player')).to_have_attribute('src',re.compile('/media/cache'))
                p.locator('#preview-player').evaluate('(a)=>a.pause()')
                p.locator('#sound-scrub').focus();p.locator('#sound-scrub').press('End')
                assert p.locator('#preview-player').evaluate('a=>a.currentTime/a.duration')>.85
                expect(p.locator('.sound-clip.is-playing')).to_have_count(1)
                out=io.BytesIO()
                with wave.open(out,'wb') as w:
                    w.setparams((1,2,24000,0,'NONE','not compressed'));w.writeframes(b''.join(struct.pack('<h',int(7000*math.sin(2*math.pi*330*i/24000))) for i in range(8000)))
                for key in ('环境音轨','音乐轨'):p.get_by_label('添加'+key+'素材').set_input_files({'name':key+'.wav','mimeType':'audio/wav','buffer':out.getvalue()})
                expect(p.locator('.sound-remove-bed')).to_have_count(2)
                p.get_by_role('button',name='音乐轨静音').click();expect(p.get_by_role('button',name='音乐轨静音')).to_have_attribute('aria-pressed','true')
                p.locator('#sound-master').click();expect(p.locator('#preview-caption')).to_contain_text('完整章节混音',timeout=30000)
                expect(p.locator('#preview-player')).to_have_attribute('src',re.compile(r'/media/exports/.+\.wav'))
                p.locator('#render-format').select_option('mp3');p.locator('#render').click();expect(p.locator('#job-list a').first).to_have_text('下载 MP3',timeout=30000)
                p.locator('#save').click();expect(p.locator('#save-state')).to_contain_text('已保存');p.reload()
                p.locator('[data-tab="cast"]').click();expect(p.locator('.sound-remove-bed')).to_have_count(2)
                p.locator('.sound-line').nth(1).click();assert float(p.get_by_label('语速',exact=True).input_value())==.9
                p.set_viewport_size({'width':390,'height':844});assert p.evaluate('document.documentElement.scrollWidth<=innerWidth');assert not errs,errs
                browser.close()
        finally:
            server.shutdown();server.server_close();server.studio.pool.shutdown()
    print('PASS: real clip waveforms, cast selection, pause/pitch/speed preset, both bed uploads, M/S, full MP3 render, settings restored, mobile no overflow.')
if __name__=='__main__':main()
