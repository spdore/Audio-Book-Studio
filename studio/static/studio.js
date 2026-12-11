'use strict';
(() => {
  const shellText=(zh,en)=>window.studioT ? window.studioT(zh,en) : zh;
  const get = id => document.getElementById(id);
  const cmd = get('command-dialog'), query = get('command-query'), results = get('command-results');
  const focus = get('studio-focus');
  let selected = 0, available = [], lastPath = '';
  const entries = [
    [shellText("小说创作","Manuscript"), shellText("工作区","Workspace"), () => setTab('scripts'), shellText("章节 原文 编辑 manuscript","chapter source editor manuscript")],
    [shellText("协作中心","Collaboration"), shellText("工作区","Workspace"), () => setTab('writer'), shellText("AI 多智能体 Agent 审稿 写作","AI multi-agent review writing")],
    [shellText("音频工作台","Voice studio"), shellText("工作区","Workspace"), () => setTab('cast'), shellText("配音 试听 声线 制作 音色","audio narration preview production casting voices")],
    [shellText("装订与导出","Assembly & export"), shellText("工作区","Workspace"), () => setTab('mix'), shellText("导出 音频 装订 WAV M4B","export audio assembly WAV M4B")],
    [shellText("保存项目","Save project"), shellText("操作","Action"), () => get('save').click(), shellText("保存 存档","save archive")],
    [shellText("打开版本历史","Open version history"), shellText("操作","Action"), () => {const details=get('history-box');details.open=true;details.querySelector('summary').focus();}, shellText("版本 历史 恢复","version history restore")],
    [shellText("添加章节","Add chapter"), shellText("操作","Action"), () => get('rail-add-chapter').click(), shellText("章节 新建","chapter new create")],
    [shellText("导入文稿","Import manuscript"), shellText("操作","Action"), () => {setTab('scripts');get('source-file').click();}, shellText("导入 TXT MD EPUB","import TXT MD EPUB")],
    ...['world','people','outline','assets','notes'].map((k,i)=>[
      [shellText("世界观","Worldbuilding"),shellText("人物设定","Characters"),shellText("大纲","Outline"),shellText("素材备忘","Research notes"),shellText("项目批注","Project comments")][i],shellText("项目档案","Project library"),()=>openLibrary(k),shellText("项目 档案 设定 评论","project library notes settings comments")
    ])
  ];
  const tab = () => document.body.dataset.workspace || 'scripts';
  function shellIcon(name) {
    const ns='http://www.w3.org/2000/svg',i=document.createElementNS(ns,'svg'),u=document.createElementNS(ns,'use');
    i.classList.add('icon');i.setAttribute('aria-hidden','true');u.setAttribute('href','/static/studio-icons.svg#'+name);i.append(u);return i;
  }
  get('rail-project').addEventListener('click',()=>{const selector=get('projects');selector.focus();try{selector.showPicker?.();}catch{}});
  get('studio-preview').addEventListener('click',()=>get('sound-play').click());
  get('studio-render').addEventListener('click',()=>get('render').click());
  get('studio-export').addEventListener('click',()=>{
    const t=tab();
    if(t==='scripts')get('save-text').click();
    else if(t==='writer')get('export-writing').click();
    else {const jobs=get('job-list');jobs.closest('.jobs').scrollIntoView({block:'start'});jobs.focus({preventScroll:true});}
  });
  document.querySelectorAll('[data-window-action]').forEach(b=>b.addEventListener('click',()=>{
    b.closest('details').open=false;
    if(b.dataset.windowAction==='help')get('studio-help').click();else setTab(b.dataset.windowAction);
  }));
  document.querySelector('[data-script-jump]').addEventListener('click',()=>{setTab('cast');document.querySelector('[data-sview=lines]').click();document.querySelector('.sound-script').scrollIntoView({block:'nearest'});});
  document.querySelector('[data-cast-jump]').addEventListener('click',()=>{setTab('cast');document.querySelector('.sound-library').scrollIntoView({block:'nearest'});document.querySelector('#cast-map select')?.focus({preventScroll:true});});
  const collapsedGroups=new Set();
  let groupProject=null;
  const volumeTitle=title=>/^Volume\s+[0-9ivxlcdm]+(?:[:\s]|$)/i.test(title)||/^第[零一二三四五六七八九十百千万0-9]+[卷部](?:[：:\s]|$)/u.test(title);
  function openChapter(i, target = tab()) {
    if (target === 'scripts' && window.absAuthor?.openChapter) {
      window.absAuthor.openChapter(i);
    } else {
      chapterNo = i;
      page = 0;
      renderEditor();
      if (target === 'mix') target = 'cast';
      setTab(target);
    }
    sync();
  }
  function sync() {
    const nav = get('chapter-nav');
    if(groupProject!==project){collapsedGroups.clear();groupProject=project;lastPath='';}
    const path = JSON.stringify([tab(), chapterNo, project.chapters.map(c => [c.id,c.title])]);
    if (lastPath === path) return;
    lastPath = path;
    const focused = nav.contains(document.activeElement) ? document.activeElement?.dataset.chapterIndex : null;
    if (!project.chapters.length) {
      nav.replaceChildren(el('p',shellText("导入文稿并拆章，或新建一章。","Import and split a manuscript, or create a chapter."),'hint'));
      return;
    }
    const fragment = document.createDocumentFragment();
    let group=null;
    function makeGroup(label,key){
      const d=el('details','','chapter-group'),head=el('summary');
      const arrow=shellIcon('right');arrow.classList.add('group-arrow');
      head.append(arrow,shellIcon('folder'),document.createTextNode(label));
      d.append(head);d.open=!collapsedGroups.has(key);
      head.addEventListener('click',()=>{if(d.open)collapsedGroups.add(key);else collapsedGroups.delete(key);});
      fragment.append(d);return d;
    }
    project.chapters.forEach((c,i) => {
      const b = el('button','','chapter-link'); b.type = 'button'; b.dataset.chapterIndex = i; b.title = c.title;
      if (i === chapterNo) b.setAttribute('aria-current','true');
      if(!group||volumeTitle(c.title))group=makeGroup(volumeTitle(c.title)?c.title:shellText("正文","Manuscript"), volumeTitle(c.title)?c.id:'root');
      b.append(shellIcon('file'),el('span',c.title,'chapter-label'));
      b.addEventListener('click',() => openChapter(i)); group.append(b);
    });
    nav.replaceChildren(fragment);
    if (focused != null) nav.querySelector('[data-chapter-index="'+Number(focused)+'"]')?.focus({preventScroll:true});
  }
  function focusMode(on) {
    document.body.classList.toggle('focus-mode',on);focus.setAttribute('aria-pressed',String(on));
    focus.title = on ? shellText("退出专注模式","Exit focus mode") : shellText("专注模式","Focus mode");
    focus.querySelector('span').textContent = on ? shellText("退出专注","Exit focus") : shellText("专注模式","Focus mode");
  }
  focus.addEventListener('click', () => focusMode(focus.getAttribute('aria-pressed') !== 'true'));
  const lib = get('library-dialog'), libValue = get('library-value');
  let editing = null, editingOwner = null;
  const library = {
    world:[shellText("世界观","Worldbuilding"),shellText("保存故事的时代、地点、规则与时间线。","Record the setting, places, rules, and timeline.")],
    people:[shellText("人物设定","Characters"),shellText("记录人物动机、外貌、关系和说话方式。此处不改已分配的配音声线。","Record character motivations, appearances, relationships, and speech. Assigned voices remain unchanged.")],
    outline:[shellText("大纲","Outline"),shellText("这里和协作中心使用同一份大纲，修改后可直接运行后续写作步骤。","This outline is shared with the writing room. Edits apply to subsequent writing steps.")],
    assets:[shellText("素材备忘","Research notes"),shellText("保存研究链接、参考来源和使用授权笔记；录音文件从音频工作台或装订工作区上传。","Save references, research links, and license notes. Upload recordings from the voice studio or assembly workspace.")],
    notes:[shellText("项目批注","Project comments"),''],settings:[shellText("设定库","Story bible"),'']
  };
  function openLibrary(key) {
    if (!Object.hasOwn(library,key) || lib.open) return;
    editing=key;editingOwner=project;
    get('library-title').textContent=library[key][0];get('library-description').textContent=library[key][1];get('library-description').hidden=!library[key][1];
    get('library-status').textContent='';
    libValue.value=key==='outline'?get('outline').value:project.library?.[key]||'';
    lib.showModal();
  }
  for (const b of document.querySelectorAll('[data-library]')) b.addEventListener('click',()=>openLibrary(b.dataset.library));
  get('library-apply').addEventListener('click',()=>{
    if (editingOwner!==project) {get('library-status').textContent=shellText("项目已经切换，内容没有覆盖。","Project changed. No content was overwritten.");return;}
    if(editing==='outline'){get('outline').value=libValue.value;get('outline').dispatchEvent(new Event('input',{bubbles:true}));}
    else {project.library={...project.library,[editing]:libValue.value};changed();}
    lib.close();note(shellText("项目档案已更新。点击「保存项目」可写入本机工程。","Project notes updated. Save the project to write them locally."));
  });
  get('studio-help').addEventListener('click',()=>get('help-dialog').showModal());
  get('rail-add-chapter').addEventListener('click',e=>run(()=>{
    const before = tab();
    if (before==='scripts' && typeof window.absAuthor?.createChapter==='function') window.absAuthor.createChapter();
    else {addChapter();setTab('cast');}
    sync();
  },e.currentTarget));

  function updateMixSummary() {
    get('mix-chapter-count').textContent = shellText(mix.length+' 章',mix.length+(mix.length===1?' chapter':' chapters'));
  }
  new MutationObserver(updateMixSummary).observe(get('recordings'),{childList:true});
  updateMixSummary();
  const observer = new MutationObserver(sync);
  for(const id of ['toc','segment-list','crumb']) observer.observe(get(id),{childList:true,subtree:id==='toc'});
  sync();
  function select(index) {
    selected = Math.max(0,Math.min(available.length-1,index));
    results.querySelectorAll('.command-result').forEach((b,i)=>{b.classList.toggle('active',i===selected);if(i===selected)b.setAttribute('aria-current','true');else b.removeAttribute('aria-current');});
  }
  function choose(i) {
    if (!available[i]) return;
    cmd.close(); available[i][2]();
  }
  function populate() {
    const q = query.value.trim().toLocaleLowerCase();
    const qs = q.split(/\s+/).filter(Boolean);
    const matches = text => qs.every(t=>text.toLocaleLowerCase().includes(t));
    const matchingChapters = [];
    for (const [i,c] of project.chapters.entries()) {
      const line = q ? c.segments.find(x=>matches(x.text+' '+speakerName(x.speaker))) : null;
      if (matches(c.title)||line) matchingChapters.push([c.title, line && !matches(c.title) ? shellText("文稿匹配","Text match") : shellText("章节","Chapter"),()=>openChapter(i,'scripts')]);
      if (matchingChapters.length>=20) break;
    }
    available = [...entries.filter(e=>matches(e[0]+' '+e[3])),...matchingChapters].slice(0,24);
    results.replaceChildren();
    if (!available.length) results.append(el('p',shellText("没有匹配的章节或操作。","No matching chapters or actions."),'empty'));
    available.forEach(([title,group],i)=>{
      const b = el('button','','command-result');b.type='button';
      b.append(el('span',title),el('small',group));
      b.addEventListener('click',()=>choose(i)); results.append(b);
    });
    select(0);
  }
  function openSearch() {
    if (cmd.open) return;
    query.value='';populate();cmd.showModal();query.focus();
  }
  get('studio-search').addEventListener('click',openSearch);
  query.addEventListener('input',populate);
  cmd.addEventListener('keydown',e=>{
    if(e.isComposing) return;
    if(e.key==='Escape'){e.preventDefault();e.stopPropagation();cmd.close();return;}
    if(e.key==='ArrowDown'||e.key==='ArrowUp'){
      e.preventDefault();select(selected+(e.key==='ArrowDown'?1:-1));
      results.querySelectorAll('button')[selected]?.scrollIntoView({block:'nearest'});
    }
    if(e.key==='Enter'&&e.target===query){e.preventDefault();choose(selected);}
  });
  document.addEventListener('keydown',e=>{
    if (e.isComposing) return;
    if ((e.metaKey||e.ctrlKey)&&!e.altKey) {
      const key=e.key.toLowerCase();
      if (key==='k') {e.preventDefault();if(!get('help-dialog').open)openSearch();}
      if (key==='s') {e.preventDefault();if(!document.querySelector('dialog[open]'))get('save').click();}
    } else if(e.key==='Escape'&&!document.querySelector('dialog[open]')&&document.body.classList.contains('focus-mode')) {
      focusMode(false);
    }
  });
  if (typeof window.absAuthor?.refresh==='function') window.absAuthor.refresh();
})();
