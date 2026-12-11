'use strict';
(() => {
  const get = id => document.getElementById(id);
  const cmd = get('command-dialog'), query = get('command-query'), results = get('command-results');
  const focus = get('studio-focus');
  let selected = 0, available = [], lastPath = '';
  const entries = [
    ['小说创作', '工作区', () => setTab('scripts'), '章节 原文 编辑 manuscript'],
    ['协作中心', '工作区', () => setTab('writer'), 'AI 多智能体 Agent 审稿 写作'],
    ['音频工作台', '工作区', () => setTab('cast'), '配音 试听 声线 制作 音色'],
    ['装订与导出', '工作区', () => setTab('mix'), '导出 音频 装订 WAV M4B'],
    ['保存项目', '操作', () => get('save').click(), '保存 存档'],
    ['打开版本历史', '操作', () => {const details=get('history-box');details.open=true;details.querySelector('summary').focus();}, '版本 历史 恢复'],
    ['添加章节', '操作', () => get('rail-add-chapter').click(), '章节 新建'],
    ['导入文稿', '操作', () => {setTab('scripts');get('source-file').click();}, '导入 TXT MD EPUB'],
    ...['world','people','outline','assets','notes'].map((k,i)=>[
      ['世界观','人物设定','大纲','素材备忘','项目批注'][i],'项目档案',()=>openLibrary(k),'项目 档案 设定 评论'
    ])
  ];
  const tab = () => location.hash.slice(1) || 'scripts';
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
    const path = JSON.stringify([tab(), chapterNo, project.chapters.map(c => [c.id,c.title])]);
    if (lastPath === path) return;
    lastPath = path;
    const focused = nav.contains(document.activeElement) ? document.activeElement?.dataset.chapterIndex : null;
    if (!project.chapters.length) {
      nav.replaceChildren(el('p','导入文稿并拆章，或新建一章。','hint'));
      return;
    }
    const fragment = document.createDocumentFragment();
    project.chapters.forEach((c,i) => {
      const b = el('button','','chapter-link'); b.type = 'button'; b.dataset.chapterIndex = i; b.title = c.title;
      if (i === chapterNo) b.setAttribute('aria-current','true');
      b.append(el('span',String(i+1).padStart(2,'0'),'chapter-order'),el('span',c.title,'chapter-label'));
      b.addEventListener('click',() => openChapter(i)); fragment.append(b);
    });
    nav.replaceChildren(fragment);
    if (focused != null) nav.querySelector('[data-chapter-index="'+Number(focused)+'"]')?.focus({preventScroll:true});
  }
  function focusMode(on) {
    document.body.classList.toggle('focus-mode',on);focus.setAttribute('aria-pressed',String(on));
    focus.title = on ? '退出专注模式' : '专注模式';
    focus.querySelector('span').textContent = on ? '退出专注' : '专注';
  }
  focus.addEventListener('click', () => focusMode(focus.getAttribute('aria-pressed') !== 'true'));
  const lib = get('library-dialog'), libValue = get('library-value');
  let editing = null, editingOwner = null;
  const library = {
    world:['世界观','保存故事的时代、地点、规则与时间线。'],
    people:['人物设定','记录人物动机、外貌、关系和说话方式。此处不改已分配的配音声线。'],
    outline:['大纲','这里和协作中心使用同一份大纲，修改后可直接运行后续写作步骤。'],
    assets:['素材备忘','保存研究链接、参考来源和使用授权笔记；录音文件从音频工作台或装订工作区上传。'],
    notes:['项目批注','记录本项目待检查的内容。批注只保存在本机，不会自动发给 AI。']
  };
  function openLibrary(key) {
    if (!Object.hasOwn(library,key) || lib.open) return;
    editing=key;editingOwner=project;
    get('library-title').textContent=library[key][0];get('library-description').textContent=library[key][1];
    get('library-status').textContent='';
    libValue.value=key==='outline'?get('outline').value:project.library?.[key]||'';
    lib.showModal();
  }
  for (const b of document.querySelectorAll('[data-library]')) b.addEventListener('click',()=>openLibrary(b.dataset.library));
  get('library-apply').addEventListener('click',()=>{
    if (editingOwner!==project) {get('library-status').textContent='项目已经切换，内容没有覆盖。';return;}
    if(editing==='outline'){get('outline').value=libValue.value;get('outline').dispatchEvent(new Event('input',{bubbles:true}));}
    else {project.library={...project.library,[editing]:libValue.value};changed();}
    lib.close();note('项目档案已更新。点击「保存项目」可写入本机工程。');
  });
  get('studio-help').addEventListener('click',()=>get('help-dialog').showModal());
  get('rail-add-chapter').addEventListener('click',e=>run(()=>{
    const before = tab();
    if (before==='scripts' && typeof window.absAuthor?.createChapter==='function') window.absAuthor.createChapter();
    else {addChapter();setTab('cast');}
    sync();
  },e.currentTarget));
  const mixFormat = get('mix-format'), mixHints = {
    m4b:'保留章节导航，适合在有声书播放器里按章收听。',
    wav:'无损 PCM，无章节标签，适合留作后期编辑。',
    mp3:'单个 MP3 文件，便于分享和播放；不附章节导航。'
  };
  function updateMixSummary() {
    get('mix-chapter-count').textContent = mix.length + ' 章';
    get('mix-format-hint').textContent = mixHints[mixFormat.value] || '';
  }
  new MutationObserver(updateMixSummary).observe(get('recordings'),{childList:true});
  mixFormat.addEventListener('change',updateMixSummary);updateMixSummary();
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
      if (matches(c.title)||line) matchingChapters.push([c.title, line && !matches(c.title) ? '文稿匹配' : '章节',()=>openChapter(i,'scripts')]);
      if (matchingChapters.length>=20) break;
    }
    available = [...entries.filter(e=>matches(e[0]+' '+e[3])),...matchingChapters].slice(0,24);
    results.replaceChildren();
    if (!available.length) results.append(el('p','没有匹配的章节或操作。','empty'));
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
