"""Fresh-profile UX audit; only uses controls a normal user can operate.

No injected project data, application API writes from the test, or paid services.
Choose files via the browser picker, and verify downloaded chapter headers with FFprobe.
"""
from pathlib import Path
import subprocess, os, sys, tempfile, threading, json, re, wave, struct, math
from playwright.sync_api import sync_playwright, expect
REPO=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(REPO))
from studio.server import serve
from contextlib import contextmanager
out=Path(sys.argv[1]) if len(sys.argv)>1 else Path('/tmp/studio-first-run');out.mkdir(parents=True,exist_ok=True)
for k in list(os.environ):
    if k.startswith(('STORY_','AUDIOBOOK_TTS_')): del os.environ[k]
os.environ['AUDIOBOOK_TTS_PROVIDER']='flite'
with tempfile.TemporaryDirectory() as d, sync_playwright() as pw:
    d=Path(d)
    (d/'The Lantern.txt').write_text('Chapter 1 The Pier\nThe lantern was still burning.\nMira: Keep the light on until I return.\n\nChapter 2 The Bell\nA boat answered the bell at dawn.\nJon: I heard you from the far shore.\n',encoding='utf-8')
    for fname,sec,hz in [('02-Arrive.wav',.4,220),('01-Departure.wav',.3,330)]:
        with wave.open(str(d/fname),'wb') as w:
            w.setparams((1,2,16000,0,'NONE','not compressed'))
            w.writeframes(b''.join(struct.pack('<h',int(3400*math.sin(2*math.pi*hz*i/16000))) for i in range(int(16000*sec))))
    app=serve(d/'project',0)
    threading.Thread(target=app.serve_forever,daemon=True).start()
    base=f'http://127.0.0.1:{app.server_port}'
    opts={'args':['--no-sandbox','--disable-dev-shm-usage']}
    if os.environ.get('BROWSER_BIN'):opts['executable_path']=os.environ['BROWSER_BIN']
    browser=pw.chromium.launch(**opts)
    def session(mobile=False):
        c=browser.new_context(accept_downloads=True,viewport={'width':390 if mobile else 1440,'height':844 if mobile else 900},has_touch=mobile,device_scale_factor=1)
        p=c.new_page();p.set_default_timeout(6000);errs=[]
        p.on('pageerror',lambda e:errs.append(str(e)));p.goto(base)
        return c,p,errs
    def screen(p,name):p.screenshot(path=str(out/(name+'.png')),animations='disabled')
    def click(p,name):p.get_by_role('button',name=name,exact=True).click()
    def pending(p,name,choice=True):
        p.once('dialog',lambda v:v.accept() if choice else v.dismiss())
        click(p,name)
    def pick(p, label, file):
        with p.expect_file_chooser() as c:
            if label=="添加章节录音":p.get_by_label("选择章节录音").tap()
            else:p.get_by_text(label,exact=True).click()
        c.value.set_files(file)
    def feedback(p,text):expect(p.locator('#feedback')).to_contain_text(text)
    def snap_top(p,name):
        p.get_by_role('button',name=re.compile('搜索与跳转')).scroll_into_view_if_needed()
        screen(p,name)
    c,p,err=session()
    screen(p,'01-first-open')
    visible=p.get_by_role('button',name='导入小说',exact=True).bounding_box()
    assert visible['y']+visible['height']<p.viewport_size['height'],visible
    print('FIRST: import element y=%.1f vs viewport height %s'%(visible['y'],p.viewport_size['height']),flush=True)
    click(p,'音频工作台')
    expect(p.get_by_text('请导入文稿或新建章节。', exact=True)).to_be_visible()
    click(p,'小说创作')
    with p.expect_file_chooser() as chooser:click(p,'导入小说')
    chooser.value.set_files(d/'The Lantern.txt')
    expect(p.get_by_role('heading',name='Chapter 1 The Pier')).to_be_visible()
    print('AFTER IMPORT heading:',p.locator('#author-heading').inner_text(),flush=True)
    feedback(p,'原文已导入')
    expect(p.get_by_role('button', name='整理成配音脚本', exact=True)).to_be_visible()
    expect(p.locator('#author-start p, #author-cards small')).to_have_count(0)
    count=p.get_by_text(re.compile(r'^0 章 · 0 段$')).is_visible()
    print('IMPORT chapter visible but sidebar zero:',count,flush=True)
    snap_top(p,'02-import')
    pending(p,'整理成配音脚本')
    feedback(p,'已整理 2 个章节')
    click(p,'进入角色与配音 →')
    expect(p.locator('.sound-line')).to_have_count(2)
    print('CAST via normal button, first chapter clips:',p.locator('.sound-line').count(),flush=True)
    voice=p.get_by_role('combobox',name='旁白默认声线')
    voice.select_option(label='SLT (Flite) · en-US')
    p.get_by_role('button',name='试听此段').first.click()
    expect(p.get_by_text('片段试听',exact=True)).to_be_visible(timeout=12000)
    p.get_by_role('button',name='生成并试听本章完整混音').click()
    feedback(p,'本章混音已就绪')
    print('PREVIEW and full chapter AUDIO visible:',p.get_by_text(re.compile('完整章节混音')).is_visible(),flush=True)
    screen(p,'03-chapter-mix')
    click(p,'渲染并导出全书')
    m4b=p.get_by_role('link',name='下载 M4B')
    expect(m4b).to_be_visible(timeout=44000)
    jump=p.get_by_role('button',name=re.compile('查看制作任务.*可下载'))
    expect(jump).to_be_visible()
    jump.click()
    print('DOWNLOAD shortcut:',jump.inner_text(), 'link y:',m4b.bounding_box()['y'],flush=True)
    with p.expect_download() as event:m4b.click()
    target=d/'finished.m4b';event.value.save_as(target)
    chapters=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_chapters','-of','json',str(target)]))['chapters']
    assert [x['tags']['title'] for x in chapters]==['Chapter 1 The Pier','Chapter 2 The Bell']
    screen(p,'04-download')
    # Open a fresh browser context, like a visitor whose tab storage is empty.
    c.close();c,p,merr=session()
    p.get_by_role('combobox',name='打开项目').select_option(label='The Lantern')
    expect(p.get_by_role('heading',name='Chapter 1 The Pier')).to_be_visible()
    print('REOPEN saved book:',p.get_by_role('textbox',name='当前项目名称').input_value(),'output links:',p.get_by_role('link',name='下载 M4B').count(),flush=True)
    click(p,'协作中心')
    click(p,'运行创作流程')
    feedback(p,'尚未配置写作模型')
    click(p,'协作设置')
    print('AI setup message:',p.get_by_text(re.compile('尚未配置写作模型')).is_visible(),'setup/base-url fields:',len(p.get_by_role('textbox', name=re.compile('URL|密钥|API')).all()),flush=True)
    screen(p,'05-ai-not-configured')
    # Cast-only Chinese sample, without accidentally substituting English audio.
    click(p,'小说创作')
    pending(p,'载入原创示例')
    pending(p,'全书使用旁白')
    expect(p.get_by_role('heading',name='有声书制作',level=2)).to_be_visible()
    print('READ-ALL after one click:', 'preview has started' if p.get_by_text('片段试听',exact=True).is_visible() else 'navigates only, no audio',flush=True)
    p.get_by_role('button',name='试听此段').first.click()
    feedback(p,'当前 Flite 声线只支持英文。')
    print('CHINESE preview with English-only backend:',p.locator('#feedback').inner_text(),flush=True)
    c.close()
    # Fresh mobile-sized visitor with only existing recordings; no manuscript or models required.
    c,p,m2err=session(True)
    click(p,'装订与导出')
    pick(p,'添加章节录音',[d/'02-Arrive.wav',d/'01-Departure.wav'])
    expect(p.get_by_text('2 章',exact=True)).to_be_visible()
    p.get_by_role('button',name='上移',exact=True).last.click()
    p.get_by_role('textbox',name='书名').fill('手机装订试跑')
    p.get_by_role('combobox',name='文件格式').select_option(label='M4B · 分章有声书')
    click(p,'装订并导出')
    link=p.get_by_role('link',name='下载 M4B')
    expect(link).to_be_visible(timeout=35000)
    with p.expect_download() as event:link.click()
    target=d/'mobile.m4b';event.value.save_as(target)
    data=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_chapters','-of','json',str(target)]))['chapters']
    assert [x['tags']['title'] for x in data]==['01-Departure','02-Arrive']
    screen(p,'06-mobile-standalone')
    print('MOBILE real re-order to chaptered export:',[x['tags']['title'] for x in data],flush=True)
    assert not (err+merr+m2err),err+merr+m2err
    browser.close();app.shutdown();app.studio.pool.shutdown(wait=True);app.server_close()
