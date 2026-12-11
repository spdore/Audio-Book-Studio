/* Chapter views are *slices of the exact source*. Editing never silently
   regenerates the separately-cast script, nor rewrites an adjacent chapter. */
(() => {
  const trUI=window.studioT || ((zh,en)=>zh);
  'use strict';
  const pane = document.getElementById('pane-scripts');
  if (!document.getElementById('author-cards')) return;
  const g = id => document.getElementById(id);
  const raw=g('source-text'), body=g('author-body'), dialog=g('author-dialog');
  const tasks=[
    [trUI('剧情建议',"Plot ideas"),'review','基于正文提出三条不同的剧情发展建议，每条解释如何回应已有线索。不要改写正文。','M3 7 12 2l9 5-9 5z M3 12l9 5 9-5 M3 17l9 5 9-5'],
    [trUI('人物一致性',"Character consistency"),'review','检查本章人物的行为、动机和语言是否自洽。仅列出有文本依据的问题与改善建议。','M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0 M4 21v-2a8 6 0 0 1 16 0v2z'],
    [trUI('语气优化',"Refine tone"),'revise','在不改变事实、人物和叙事视角的前提下，优化本章的节奏和表达。只输出修订后的正文。','M4 21l4-10L20 3l-2 10-9 5z M4 21l10-10'],
    [trUI('续写',"Continue writing"),'draft','紧接给出的最后一段自然续写，不复述前文，不要标题。只输出新增段落。','M3 20l5-1L21 6l-4-4L4 15z M13 6l4 4 M3 22h17'],
    [trUI('改写',"Rewrite"),'revise','保持本章人物与事件不变，改写叙述，使场景更有画面感。只输出替代正文。','M21 4v6h-6 M3 20v-6h6 M20 9a8 8 0 0 0-14-4 M4 15a8 8 0 0 0 14 4'],
    [trUI('下一步建议',"Next steps"),'review','指出本章最值得推进的一条悬念，列出下一章的三个具体场景。不要替换正文。','M8 15a7 7 0 1 1 8 0c-1 1-1 2-1 3H9c0-1 0-2-1-3 M9 21h6']
  ];
  // Localized presentation of the preset; unedited requests retain the original
  // model instructions regardless of the UI language. Custom instructions are verbatim.
  const promptsEn=[
    'Suggest three distinct ways the plot could develop. Explain how each follows an existing clue. Do not rewrite the manuscript.',
    'Check whether character actions, motives, and dialogue are consistent. List only text-supported issues and suggestions.',
    'Refine the pacing and language without changing facts, characters, or narrative perspective. Return only the revised prose.',
    'Continue from the final paragraph. Do not repeat earlier text or add a heading. Return only the new paragraphs.',
    'Rewrite the narration to make the scene more vivid without changing characters or events. Return only the replacement text.',
    'Identify the most promising unresolved thread and propose three scenes for the next chapter. Do not replace the prose.'
  ];
  const displayPrompt=task=>trUI(task[2],promptsEn[tasks.indexOf(task)]);
  // Captions on the six reference cards; no separate walkthrough or marketing copy.
  const captions=[trUI('后续发展、冲突升级与情节转折。',"Explore conflicts and plot turns."),trUI('核对人物性格、动机与既有设定。',"Check motives against established traits."),trUI('调整节奏与表达，保留作品基调。',"Tighten pacing without changing the tone."),trUI('延展当前情节，保持风格与逻辑。',"Extend the scene in the same voice."),trUI('调整段落表达，保留核心内容。',"Rework the prose, keep the meaning."),trUI('梳理尚未回收的线索和伏笔。',"Find unresolved threads.")];
  const svgNS='http://www.w3.org/2000/svg';
  const node=(tag,txt,cls)=>{const n=document.createElement(tag);if(txt)n.textContent=txt;if(cls)n.className=cls;return n;};
  const cn=/^第\s*[零〇○一二两三四五六七八九十百千万亿壹贰叁肆伍陆柒捌玖拾佰仟0-9０-９]+\s*[章回卷节部篇集幕](?:\s|[:：、.．·—–-]|$)/;
  const en=/^(?:chapter|book|part|section)\s+(?:\d+|[ivxlcdm]+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty)(?=$|[\s.:—–-])/i;
  const named=/^(?:序章|序言|楔子|引子|尾声|后记|终章|prologue|epilogue)(?:$|[\s:：—–-].*)/i;
  let ranges=[], lastSource=null, owner=null, selected=0, whole=false, snapshot='', active=null, result='', basis=null, serial=0;
  function parse(source) {
    const a=[]; let start=0;
    while(start<source.length){
      const ix=source.indexOf('\n',start), end=ix<0?source.length:ix, line=source.slice(start,end).trim();
      if(line.length<=140){
        const md=line.match(/^#{1,3}\s+(.+?)\s*#*\s*$/), heading=md?md[1]:(cn.test(line)||en.test(line)||named.test(line)?line:null);
        if(heading) a.push({title:heading,head:start,start:Math.min(end+1,source.length),end:source.length});
      }
      if(ix<0)break;start=end+1;
    }
    for(let i=0;i<a.length;i++){
      let end=i+1<a.length?a[i+1].head:source.length;
      // Preserve the exact separator including blank lines.
      while(end>a[i].start&&source[end-1]==='\n')end--;
      a[i].end=end;
    }
    if(a.length&&source.slice(0,a[0].head).trim())a.unshift({title:'正文',synthetic:true,head:0,start:0,end:source.slice(0,a[0].head).trimEnd().length});
    return a;
  }
  const paper=pane.querySelector('.author-paper'), sheet=pane.querySelector('.author-sheet'), toolbar=pane.querySelector('.author-type');
  // Keep manuscript import, scope, and export actions reachable from the editor toolbar.
  // The originals are also available after the complete desktop workspace.
  const statsBar=pane.querySelector('.author-stats'), foot=pane.querySelector('.author-paper-foot');
  statsBar.after(foot);
  // Name the unit once; a translated unit in the value line used to spill
  // under the desktop panel, even on a two-digit count.
  const charCount=g('author-charstat');
  charCount.previousElementSibling.textContent=trUI('✎　正文字数','✎ Characters');
  const reading=node('div','','author-reading');reading.setAttribute('aria-hidden','true');
  const field=node('div','','author-body-wrap');raw.before(field);field.append(raw,body,reading);
  let shownText=null;
  function prose(s){
    if(s===shownText)return;
    shownText=s;reading.replaceChildren();
    // Keep the live editable source exact; format paragraphs only on the reading surface.
    if(!s.trim()||s.length>80000){field.classList.remove('has-prose');return;}
    field.classList.add('has-prose');
    for(const m of s.matchAll(/[^\r\n]+/g)){
      const para=node('p',m[0]);para.dataset.offset=String(m.index);reading.append(para);
    }
  }
  reading.addEventListener('mousedown',e=>{
    if(e.button!==0)return;
    const dest=raw.hidden?body:raw, clicked=e.target.closest('p');
    if(!clicked)return;
    let caret=0;
    if(document.caretPositionFromPoint){const c=document.caretPositionFromPoint(e.clientX,e.clientY);if(c&&clicked.contains(c.offsetNode))caret=c.offset;}
    else if(document.caretRangeFromPoint){const r=document.caretRangeFromPoint(e.clientX,e.clientY);if(r&&clicked.contains(r.startContainer))caret=r.startOffset;}
    const pos=Number(clicked.dataset.offset)+caret,ratio=reading.scrollTop/Math.max(1,reading.scrollHeight-reading.clientHeight);
    e.preventDefault();dest.focus();dest.setSelectionRange(pos,pos);dest.scrollTop=ratio*Math.max(0,dest.scrollHeight-dest.clientHeight);
  });
  for(const input of [raw,body])input.addEventListener('blur',()=>{const ratio=input.scrollTop/Math.max(1,input.scrollHeight-input.clientHeight);requestAnimationFrame(()=>{reading.scrollTop=ratio*Math.max(0,reading.scrollHeight-reading.clientHeight);});});
  const textStyle = {};
  try{Object.assign(textStyle,JSON.parse(localStorage.getItem('abs:author:reader-style')||'{}'));}catch{}
  const storeStyle=()=>{try{localStorage.setItem('abs:author:reader-style',JSON.stringify(textStyle));}catch{}};
  function displayTool(label,glyph,key){const b=node('button',glyph,'author-display-control author-'+key);b.type='button';b.setAttribute('aria-label',label);b.title=label;
    const apply=()=>{sheet.classList.toggle('view-'+key,!!textStyle[key]);b.setAttribute('aria-pressed',String(!!textStyle[key]));};
    b.onclick=()=>{textStyle[key]=!textStyle[key];apply();storeStyle();};apply();toolbar.append(b);return b;}
  displayTool(trUI('正文显示：两端对齐',"Justify manuscript text"),'☰','justify');displayTool(trUI('正文显示：加粗',"Bold manuscript text"),'B','bold');displayTool(trUI('正文显示：斜体',"Italicize manuscript text"),'I','italic');displayTool(trUI('正文显示：下划线',"Underline manuscript text"),'U','underline');
  const more=node('button','···','author-more-trigger');more.type='button';more.title=trUI('文稿工具',"Manuscript tools");more.setAttribute('aria-label',trUI('文稿工具菜单',"Manuscript tools menu"));more.setAttribute('aria-haspopup','dialog');toolbar.append(more);
  const menu=node('dialog','','author-menu');menu.setAttribute('aria-label',trUI('文稿工具',"Manuscript tools"));pane.append(menu);
  const actions=[[trUI('导入文稿',"Import manuscript"),'source-file'],[trUI('编辑全文',"Edit full manuscript"),'author-scope-toggle'],[trUI('识别章节与段落',"Detect chapters and paragraphs"),'split'],[trUI('进入角色与配音',"Open cast and voices"),'to-cast'],[trUI('导出原文',"Export source text"),'save-text']];
  for(const [label,id] of actions){const b=node('button',label);b.type='button';b.dataset.target=id;b.onclick=()=>{menu.close();g(id).click();};menu.append(b);}
  const done=node('button',trUI('关闭',"Close"));done.type='button';done.onclick=()=>menu.close();menu.append(done);
  more.onclick=()=>{for(const b of menu.querySelectorAll('[data-target]')){const a=g(b.dataset.target);b.disabled=a.disabled||a.hidden;if(b.dataset.target==='author-scope-toggle')b.textContent=a.textContent;}menu.showModal();};
  menu.onclick=e=>{if(e.target===menu){const r=menu.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)menu.close();}};
  const settings=node('button','', 'author-configure');settings.type='button';settings.title=trUI('配置写作模型',"Configure writing model");settings.setAttribute('aria-label',trUI('设置 AI 创作助手',"Writing assistant settings"));
  const icon=document.createElementNS(svgNS,'svg');icon.setAttribute('viewBox','0 0 24 24');icon.setAttribute('aria-hidden','true');
  const lines=document.createElementNS(svgNS,'path');lines.setAttribute('d','M2 6h4m4 0h12M2 17h11m4 0h5 M10 6a2 2 0 1 1-4 0 2 2 0 0 1 4 0 M17 17a2 2 0 1 1-4 0 2 2 0 0 1 4 0');icon.append(lines);settings.append(icon);settings.onclick=()=>g('open-model-settings').click();pane.querySelector('.author-assistant-title').append(settings);
  g('author-font').options[0].text=trUI('正文','Serif');g('author-font').options[1].text=trUI('无衬线',"Sans serif");
  function scope(){return !whole&&ranges.length?ranges[selected]:null;}
  const textCount=s=>s.replace(/\s/g,'').length;
  const chartBox=pane.querySelector('.author-rhythm'),chartSwitch=node('button',trUI('∿　情绪曲线',"∿  Mood"),'author-chart-toggle');chartSwitch.type='button';chartSwitch.title=trUI('按段落中的情绪词估计，不是模型判断；点击查看段落长度',"Estimated from mood words, not a model. Click for paragraph lengths.");chartSwitch.setAttribute('aria-label',trUI('切换情绪线索和段落长度',"Switch between mood and paragraph length"));chartBox.querySelector('small').replaceWith(chartSwitch);
  let chartMode='emotion', day='',today=0;
  function dayKey(){const d=new Date();return 'abs:author:daily:'+d.getFullYear()+'-'+(d.getMonth()+1)+'-'+d.getDate();}
  function daily(delta=0){const key=dayKey();if(key!==day){day=key;today=0;}try{today=Math.max(0,Number(localStorage.getItem(key))||0);}catch{}
    if(delta){today=Math.max(0,today+delta);try{localStorage.setItem(key,String(today));}catch{}}return today;}
  function manualDelta(now,before){daily(textCount(now)-textCount(before));}
  function wordsScore(s){let up=(s.match(/微笑|欢喜|放心|希望|欣喜|欣慰|愉快|快乐|明朗|安心|轻松|高兴|开怀|平静|喜悦|熟悉|桂花香|等我回来|微光|暖黄|决定|smil(?:e|ed)|hope|joy|relief/gi)||[]).length;
    let down=(s.match(/不安|难过|忧虑|哭泣|沉重|悲伤|绝望|害怕|愤怒|焦虑|孤独|紧张|担心|恐惧|失落|忧伤|雾气|陌生|没有回来|逼近|不安|fear|afraid|grief|sorrow|anger/gi)||[]).length;return (up-down)/(1+up+down);}
  const goalLbl=pane.querySelector('.author-goal label');goalLbl.firstChild.textContent=trUI('今日进度 ',"Daily goal ");goalLbl.title=trUI('在这个浏览器中手动输入的净字数；导入文稿与 AI 应用不计入。目标可点击修改。',"Net characters typed in this browser. Imports and AI edits are excluded. Click to edit the goal.");
  g('author-target').setAttribute('aria-label',trUI('每日写作目标字数',"Daily writing goal in characters"));
  const doneCount=node('span','0 /','author-today-count');g('author-target').before(doneCount);
  goalLbl.prepend(document.createTextNode('◎　'));
  chartSwitch.onclick=()=>{chartMode=chartMode==='emotion'?'length':'emotion';chartSwitch.textContent=(chartMode==='emotion'?trUI('∿　情绪曲线',"∿  Mood"):trUI('∿　段落长度',"∿  Paragraph length"));stats(snapshot);};
  function stats(txt){
    const count=textCount(txt),target=Math.max(1,Math.min(Number(g('author-target').value)||3000,1000000)),written=daily(),r=Math.round(written/target*100);
    charCount.textContent=count.toLocaleString()+trUI(' 字','');g('author-duration').textContent=count?trUI('约 ',"≈ ")+Math.ceil(count/240)+trUI(' 分钟'," min"):trUI('0 分钟',"0 min");
    g('author-target').style.setProperty('--target-digits',String(target).length);
    doneCount.textContent=written.toLocaleString()+' /';g('author-ratio').textContent=r+'%';g('author-progress').value=Math.min(r,100);
    const svg=g('author-rhythm'), lines=txt.split(/\n+/).filter(x=>x.trim()), samples=[];
    svg.setAttribute('aria-label',chartMode==='emotion'?trUI('各段情绪词倾向估计，无命中时为中性；非模型判断',"Mood estimated from each paragraph’s words; neutral when no words match."):trUI('各段落平均字数',"Average characters per paragraph"));
    // Reduce a long book to at most 25 buckets; avoid spreading a huge array.
    for(let i=0,n=Math.min(25,lines.length);i<n;i++){let sum=0,first=Math.floor(i*lines.length/n),last=Math.floor((i+1)*lines.length/n);for(let j=first;j<last;j++)sum+=chartMode==='emotion'?wordsScore(lines[j]):textCount(lines[j]);samples.push(sum/(last-first));}
    const high=Math.max(1,...samples),y=n=>chartMode==='emotion'?13-n*11:24-n*20/high;svg.replaceChildren();
    // A soft filled curve made from this manuscript's real paragraph samples.
    svg.setAttribute('preserveAspectRatio','none');
    const pts=samples.map((v,i)=>[3+124*i/Math.max(1,samples.length-1),y(v)]);
    if(pts.length>1){
      const make=(tag,attrs)=>{const n=document.createElementNS(svgNS,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));return n;};
      const defs=make('defs',{}),grad=make('linearGradient',{id:'author-chart-fade',x1:0,x2:0,y1:0,y2:1,gradientUnits:'objectBoundingBox'});
      grad.setAttribute('y2','100%');grad.append(make('stop',{offset:'0%','stop-color':'#85b4d7','stop-opacity':.42}),make('stop',{offset:'100%','stop-color':'#85b4d7','stop-opacity':0}));defs.append(grad);svg.append(defs);
      let line='M'+pts[0][0]+','+pts[0][1];for(let i=1;i<pts.length;i++){const [ax,ay]=pts[i-1],[bx,by]=pts[i],m=(ax+bx)/2;line+=' C'+m+','+ay+' '+m+','+by+' '+bx+','+by;}
      svg.append(make('path',{d:line+' V26 H3 Z',fill:'url(#author-chart-fade)'}),make('path',{d:line,stroke:'#74a8cf','stroke-width':1.6,fill:'none','vector-effect':'non-scaling-stroke'}));
    }
    const path=document.createElementNS(svgNS,'polyline');path.setAttribute('points',samples.map((n,i)=>(3+124*i/Math.max(1,samples.length-1)).toFixed(1)+','+y(n).toFixed(1)).join(' '));path.setAttribute('fill','none');path.setAttribute('stroke','#73a1cc');path.setAttribute('stroke-width','1.8');path.setAttribute('stroke-linejoin','round');if(samples.length<2)svg.append(path);
    if(samples.length){const c=document.createElementNS(svgNS,'circle');c.setAttribute('cx',samples.length===1?'3':'127');c.setAttribute('cy',String(y(samples.at(-1))));c.setAttribute('r','2.6');c.setAttribute('fill','#5086b9');svg.append(c);}
  }
  const start=g('author-start'), startTitle=g('author-start-title');
  function startCard(hasBook){
    const hasScript=project.chapters.some(c=>c.segments.length);
    start.hidden=hasScript;
    if(hasScript)return;
    startTitle.textContent=hasBook?trUI('原文',"Manuscript"):trUI('新文稿',"New manuscript");
    g('start-import').hidden=hasBook;
    g('start-prepare').hidden=!hasBook;
    g('start-recordings').hidden=hasBook;
  }
  g('start-import').addEventListener('click',()=>g('source-file').click());
  g('start-prepare').addEventListener('click',()=>g('split').click());
  g('start-recordings').addEventListener('click',()=>setTab('mix'));
  function sourceReplaced(){selected=0;whole=false;refresh();}
  function refresh(){
    if(owner!==project){whole=false;selected=chapterNo||0;owner=project;}
    const s=raw.value;
    if(s!==lastSource){ranges=parse(s);lastSource=s;}
    selected=Math.max(0,Math.min(selected,ranges.length-1));
    const c=scope(),t=c?s.slice(c.start,c.end):s; snapshot=t;
    raw.hidden=!!c;body.hidden=!c;if(c&&body.value!==t)body.value=t;
    const title=c?.title||((!isUntitled(g('project-title').value)&&g('project-title').value)||trUI('新文稿',"New manuscript"));
    const displayTitle=c?.synthetic?trUI('正文','Main text'):title;g('author-heading').textContent=displayTitle;g('author-breadcrumb').textContent=c?displayTitle:trUI('小说创作',"Writing studio");
    g('author-scope').textContent=c?trUI('／ 第 '+(selected+1)+' 章','/ Chapter '+(selected+1)):trUI('／ 全文',"/ Full manuscript");
    g('author-prev').disabled=!ranges.length||(!whole&&selected===0);g('author-next').disabled=!ranges.length||(!whole&&selected>=ranges.length-1);
    g('author-scope-toggle').hidden=!ranges.length;g('author-scope-toggle').textContent=whole?trUI('回到章节',"Back to chapter"):trUI('编辑全文',"Edit full manuscript");
    prose(t);stats(t);startCard(Boolean(s.trim()));
  }
  function openChapter(ix,fromProject=true){
    if(!Number.isInteger(ix)||ix<0)return;
    refresh();
    const ch=project.chapters[ix], target=fromProject&&ch ? (ranges[ix]?.title===ch.title ? ix : ranges.findIndex(r=>r.title===ch.title)) : ix;
    if(fromProject&&ch&&target<0&&(ranges.length||ch.title!=='正文')){
      // An imported cast-only chapter or renamed script may have no source.
      chapterNo=ix;page=0;renderEditor();setTab('cast');note(trUI('此章没有同名的源文稿，已打开独立配音脚本。',"No matching source chapter. Its separate voice script is open."));return;
    }
    setTab('scripts');whole=false;selected=Math.max(0,target);refresh();
    const match=fromProject&&ch ? ix : project.chapters.findIndex((c,i)=>c.title===ranges[target]?.title&&i===target);
    if(match>=0){chapterNo=match;page=0;renderEditor();}body.scrollTop=0;reading.scrollTop=0;
    document.dispatchEvent(new CustomEvent('abs:author-chapter',{detail:{index:selected}}));
  }
  function createChapter(){
    refresh();
    const names=new Set([...ranges.map(r=>r.title),...project.chapters.map(c=>c.title)]);let n=Math.max(ranges.length,project.chapters.length)+1;
    const defaultTitle=n=>trUI('第 '+n+' 章','Chapter '+n);let title=defaultTitle(n);while(names.has(title))title=defaultTitle(++n);
    raw.value+=(raw.value.trim()?'\n\n':'')+title+'\n';
    project.chapters.push({id:uid(),title,segments:[]});
    chapterNo=project.chapters.length-1;page=0;raw.dispatchEvent(new Event('input',{bubbles:true}));renderEditor();renderToc();updateCounts();openChapter(chapterNo);
    body.focus();note(trUI('新章已建立。填写正文后，可通过「识别章节与段落」更新配音脚本。',"Chapter created. Write the text, then detect chapters and paragraphs to update the voice script."));
  }
  function commitText(next){
    const c=scope(),src=raw.value;
    if(c){if(lastSource!==src||src.slice(c.start,c.end)!==snapshot){refresh();note(trUI('原文已变动，已刷新章节。请重新编辑。',"The manuscript changed. The chapter was refreshed; edit it again."),true);return false;}
      // Empty chapter headings at EOF may have no line break after the title.
      const separator=c.start>0&&src[c.start-1]!=='\n'&&next?'\n':'';
      const after=src.slice(c.end); const trail=after&&!after.startsWith('\n')&&next&&!next.endsWith('\n')?'\n':'';
      raw.value=src.slice(0,c.start)+separator+next+trail+after;
    }else raw.value=next;
    raw.dispatchEvent(new Event('input',{bubbles:true}));refresh();return true;
  }
  body.addEventListener('input',e=>{if(e.isTrusted)manualDelta(body.value,snapshot);commitText(body.value);});
  raw.addEventListener('input',e=>{if(e.isTrusted){manualDelta(raw.value,lastSource||'');whole=true;}refresh();});g('project-title').addEventListener('input',refresh);
  const observe=new MutationObserver(refresh);for(const id of ['counts','toc'])observe.observe(g(id),{childList:true});
  g('author-prev').onclick=()=>openChapter(whole?0:selected-1,false);g('author-next').onclick=()=>openChapter(whole?0:selected+1,false);g('author-scope-toggle').onclick=()=>{whole=!whole;refresh();(whole?raw:body).focus();};
  function focus(on){const paper=pane.querySelector('.author-paper'),enabled=on===undefined?!paper.classList.contains('is-focused'):!!on;paper.classList.toggle('is-focused',enabled);g('author-focus').setAttribute('aria-pressed',String(enabled));if(enabled)(raw.hidden?body:raw).focus();}
  g('author-focus').onclick=()=>focus();document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!dialog.open)focus(false);});
  ['font','size','target'].forEach(k=>{
    const n=g('author-'+k),key='abs:author:pref:'+k;try{const v=localStorage.getItem(key);if(v&&(k==='target'?/^\d{1,7}$/.test(v):Array.from(n.options).some(o=>o.value===v)))n.value=v;}catch{}
    function change(){if(k==='target'){let v=Number(n.value);if(!Number.isFinite(v)||v<1||v>1000000){n.value=3000;}stats(snapshot);}else if(k==='size')pane.style.setProperty('--author-size',n.value+'px');else pane.style.setProperty('--au-font',n.value==='sans'?'var(--studio-font-sans,system-ui,sans-serif)':'var(--studio-font-serif,"Noto Serif CJK SC",Georgia,serif)');try{localStorage.setItem(key,n.value);}catch{}}
    n.addEventListener('change',change);change();
  });
  for(const task of tasks){
    const b=node('button','','author-tool');b.type='button';b.setAttribute('aria-haspopup','dialog');const ico=document.createElementNS(svgNS,'svg');ico.setAttribute('viewBox','0 0 24 24');ico.setAttribute('aria-hidden','true');const p=document.createElementNS(svgNS,'path');p.setAttribute('d',task[3]);ico.append(p);
    const label=node('span');label.append(node('b',task[0]),node('span',captions[tasks.indexOf(task)],'author-tool-caption'));b.append(ico,label,node('i','›'));b.onclick=()=>{
      active=task;basis=null;result='';serial++;g('author-result-title').textContent=task[0];g('author-instructions').value=displayPrompt(task);
      const s=scope();g('author-result-info').textContent=trUI('范围：',"Scope: ")+(s?(s.synthetic?trUI('正文','Main text'):s.title):trUI('全文',"Full manuscript"))+trUI(' · 生成会发送正文，远程服务可能收费。'," · Generating sends the text to the provider. Charges may apply.");g('author-result-state').textContent=!snapshot.trim()?trUI('请先写入或导入正文。',"Write or import text first."):config.writing?'':trUI('未配置写作模型。',"No writing model configured.");
      g('author-result').hidden=g('author-apply').hidden=g('author-take').hidden=true;g('author-generate').disabled=!snapshot.trim()||!config.writing;g('author-model-link').hidden=!!config.writing;dialog.showModal();
    };g('author-cards').append(b);
  }
  g('author-close').onclick=()=>dialog.close();dialog.addEventListener('close',()=>{serial++;});
  g('author-generate').onclick=async()=>{
    refresh();const input=snapshot,task=active,token=++serial,curr=project,chapter=scope()?.head??-1,entered=g('author-instructions').value.trim(),criteria=entered===displayPrompt(task)?task[2]:entered;
    if(!input.trim()||!criteria){g('author-result-state').textContent=trUI('请先填写正文和本次要求。',"Enter manuscript text and instructions first.");return;}
    const stage=task[1], models=readWriter().models, role=task===tasks[1]?'character':'planner';
    const req=stage==='review' ? {stage:'specialist',specialist:role,draft:input,constraints:criteria,model:models[role==='character'?'review':'outline']||undefined}
      : {stage,draft:stage==='draft'?'':input,outline:stage==='draft'?input:'',constraints:criteria,review:stage==='revise'?criteria:'',models,length:'short'};
    const submit=g('author-generate');submit.disabled=true;g('author-result-state').textContent=trUI('正在等待模型返回…',"Waiting for the model…");result='';g('author-apply').hidden=g('author-take').hidden=g('author-result').hidden=true;
    try{const response=await api('/api/write',req);if(token!==serial)return;result=String(response.text||'').trim();if(!result)throw Error(trUI('模型没有返回文本。',"The model returned no text."));
      basis={owner:curr,chapter,input};g('author-result').textContent=result;g('author-result').hidden=g('author-take').hidden=false;
      g('author-apply').hidden=stage==='review';g('author-apply').textContent=stage==='draft'?trUI('追加到本章',"Append to chapter"):trUI('替换本章正文',"Replace chapter text");g('author-result-state').textContent=stage==='review'?trUI('建议已生成，原文未修改。',"Suggestions ready. The manuscript is unchanged."):trUI('待确认',"Awaiting approval");
    }catch(e){if(token===serial)g('author-result-state').textContent=e.message||trUI('请求失败，请重试。',"Request failed. Try again.");}finally{if(token===serial)submit.disabled=false;}
  };
  g('author-take').onclick=()=>{if(result)download(active[0]+'.txt',result,'text/plain;charset=utf-8');};
  g('author-apply').onclick=()=>{refresh();if(!basis||basis.owner!==project||basis.chapter!==(scope()?.head??-1)||basis.input!==snapshot){g('author-result-state').textContent=trUI('文稿或所选章节已经变化。可以导出建议，但不会覆盖新内容。',"The manuscript or chapter changed. You can export the suggestion; your edits won’t be overwritten.");g('author-apply').hidden=true;return;}
    if(commitText(active[1]==='draft'?snapshot+'\n\n'+result:result)){dialog.close();note(trUI('原文已更新，配音脚本未改动。',"Manuscript updated. The voice script is unchanged."));}};
  window.absAuthor={openChapter,createChapter,refresh,focus,sourceReplaced};refresh();
})();
