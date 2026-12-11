/* Chapter views are *slices of the exact source*. Editing never silently
   regenerates the separately-cast script, nor rewrites an adjacent chapter. */
(() => {
  'use strict';
  const pane = document.getElementById('pane-scripts');
  if (!document.getElementById('author-cards')) return;
  const g = id => document.getElementById(id);
  const raw=g('source-text'), body=g('author-body'), dialog=g('author-dialog');
  const tasks=[
    ['剧情建议','review','基于正文提出三条不同的剧情发展建议，每条解释如何回应已有线索。不要改写正文。','M3 7 12 2l9 5-9 5z M3 12l9 5 9-5 M3 17l9 5 9-5'],
    ['人物一致性','review','检查本章人物的行为、动机和语言是否自洽。仅列出有文本依据的问题与改善建议。','M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0 M4 21v-2a8 6 0 0 1 16 0v2z'],
    ['语气优化','revise','在不改变事实、人物和叙事视角的前提下，优化本章的节奏和表达。只输出修订后的正文。','M4 21l4-10L20 3l-2 10-9 5z M4 21l10-10'],
    ['续写','draft','紧接给出的最后一段自然续写，不复述前文，不要标题。只输出新增段落。','M3 20l5-1L21 6l-4-4L4 15z M13 6l4 4 M3 22h17'],
    ['改写','revise','保持本章人物与事件不变，改写叙述，使场景更有画面感。只输出替代正文。','M21 4v6h-6 M3 20v-6h6 M20 9a8 8 0 0 0-14-4 M4 15a8 8 0 0 0 14 4'],
    ['下一步建议','review','指出本章最值得推进的一条悬念，列出下一章的三个具体场景。不要替换正文。','M8 15a7 7 0 1 1 8 0c-1 1-1 2-1 3H9c0-1 0-2-1-3 M9 21h6']
  ];
  // Captions on the six reference cards; no separate walkthrough or marketing copy.
  const captions=['后续发展、冲突升级与情节转折。','核对人物性格、动机与既有设定。','调整节奏与表达，保留作品基调。','延展当前情节，保持风格与逻辑。','调整段落表达，保留核心内容。','梳理尚未回收的线索和伏笔。'];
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
    if(a.length&&source.slice(0,a[0].head).trim())a.unshift({title:'正文',head:0,start:0,end:source.slice(0,a[0].head).trimEnd().length});
    return a;
  }
  const paper=pane.querySelector('.author-paper'), sheet=pane.querySelector('.author-sheet'), toolbar=pane.querySelector('.author-type');
  // Keep manuscript import, scope, and export actions reachable from the editor toolbar.
  // The originals are also available after the complete desktop workspace.
  const statsBar=pane.querySelector('.author-stats'), foot=pane.querySelector('.author-paper-foot');
  statsBar.after(foot);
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
  displayTool('正文显示：两端对齐','☰','justify');displayTool('正文显示：加粗','B','bold');displayTool('正文显示：斜体','I','italic');displayTool('正文显示：下划线','U','underline');
  const more=node('button','···','author-more-trigger');more.type='button';more.title='文稿工具';more.setAttribute('aria-label','文稿工具菜单');more.setAttribute('aria-haspopup','dialog');toolbar.append(more);
  const menu=node('dialog','','author-menu');menu.setAttribute('aria-label','文稿工具');pane.append(menu);
  const actions=[['导入文稿','source-file'],['编辑全文','author-scope-toggle'],['识别章节与段落','split'],['进入角色与配音','to-cast'],['导出原文','save-text']];
  for(const [label,id] of actions){const b=node('button',label);b.type='button';b.dataset.target=id;b.onclick=()=>{menu.close();g(id).click();};menu.append(b);}
  const done=node('button','关闭');done.type='button';done.onclick=()=>menu.close();menu.append(done);
  more.onclick=()=>{for(const b of menu.querySelectorAll('[data-target]')){const a=g(b.dataset.target);b.disabled=a.disabled||a.hidden;if(b.dataset.target==='author-scope-toggle')b.textContent=a.textContent;}menu.showModal();};
  menu.onclick=e=>{if(e.target===menu){const r=menu.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)menu.close();}};
  const settings=node('button','', 'author-configure');settings.type='button';settings.title='配置写作模型';settings.setAttribute('aria-label','设置 AI 创作助手');
  const icon=document.createElementNS(svgNS,'svg');icon.setAttribute('viewBox','0 0 24 24');icon.setAttribute('aria-hidden','true');
  const lines=document.createElementNS(svgNS,'path');lines.setAttribute('d','M2 6h4m4 0h12M2 17h11m4 0h5 M10 6a2 2 0 1 1-4 0 2 2 0 0 1 4 0 M17 17a2 2 0 1 1-4 0 2 2 0 0 1 4 0');icon.append(lines);settings.append(icon);settings.onclick=()=>g('open-model-settings').click();pane.querySelector('.author-assistant-title').append(settings);
  g('author-font').options[0].text='正文';g('author-font').options[1].text='无衬线';
  function scope(){return !whole&&ranges.length?ranges[selected]:null;}
  const textCount=s=>s.replace(/\s/g,'').length;
  const chartBox=pane.querySelector('.author-rhythm'),chartSwitch=node('button','∿　情绪曲线','author-chart-toggle');chartSwitch.type='button';chartSwitch.title='按段落中的情绪词估计，不是模型判断；点击查看段落长度';chartSwitch.setAttribute('aria-label','切换情绪线索和段落长度');chartBox.querySelector('small').replaceWith(chartSwitch);
  let chartMode='emotion', day='',today=0;
  function dayKey(){const d=new Date();return 'abs:author:daily:'+d.getFullYear()+'-'+(d.getMonth()+1)+'-'+d.getDate();}
  function daily(delta=0){const key=dayKey();if(key!==day){day=key;today=0;}try{today=Math.max(0,Number(localStorage.getItem(key))||0);}catch{}
    if(delta){today=Math.max(0,today+delta);try{localStorage.setItem(key,String(today));}catch{}}return today;}
  function manualDelta(now,before){daily(textCount(now)-textCount(before));}
  function wordsScore(s){let up=(s.match(/微笑|欢喜|放心|希望|欣喜|欣慰|愉快|快乐|明朗|安心|轻松|高兴|开怀|平静|喜悦|熟悉|桂花香|等我回来|微光|暖黄|决定|smil(?:e|ed)|hope|joy|relief/gi)||[]).length;
    let down=(s.match(/不安|难过|忧虑|哭泣|沉重|悲伤|绝望|害怕|愤怒|焦虑|孤独|紧张|担心|恐惧|失落|忧伤|雾气|陌生|没有回来|逼近|不安|fear|afraid|grief|sorrow|anger/gi)||[]).length;return (up-down)/(1+up+down);}
  const goalLbl=pane.querySelector('.author-goal label');goalLbl.firstChild.textContent='今日进度 ';goalLbl.title='在这个浏览器中手动输入的净字数；导入文稿与 AI 应用不计入。目标可点击修改。';
  g('author-target').setAttribute('aria-label','每日写作目标字数');
  const doneCount=node('span','0 /','author-today-count');g('author-target').before(doneCount);
  goalLbl.prepend(document.createTextNode('◎　'));
  chartSwitch.onclick=()=>{chartMode=chartMode==='emotion'?'length':'emotion';chartSwitch.textContent=(chartMode==='emotion'?'∿　情绪曲线':'∿　段落长度');stats(snapshot);};
  function stats(txt){
    const count=textCount(txt),target=Math.max(1,Math.min(Number(g('author-target').value)||3000,1000000)),written=daily(),r=Math.round(written/target*100);
    g('author-charstat').textContent=count.toLocaleString()+' 字';g('author-duration').textContent=count?'约 '+Math.ceil(count/240)+' 分钟':'0 分钟';
    doneCount.textContent=written.toLocaleString()+' /';g('author-ratio').textContent=r+'%';g('author-progress').value=Math.min(r,100);
    const svg=g('author-rhythm'), lines=txt.split(/\n+/).filter(x=>x.trim()), samples=[];
    svg.setAttribute('aria-label',chartMode==='emotion'?'各段情绪词倾向估计，无命中时为中性；非模型判断':'各段落平均字数');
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
    startTitle.textContent=hasBook?'原文':'新文稿';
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
    const title=c?.title||((g('project-title').value!=='未命名有声书'&&g('project-title').value)||'新文稿');
    g('author-heading').textContent=title;g('author-breadcrumb').textContent=c?c.title:'小说创作';
    g('author-scope').textContent=c?'／ 第 '+(selected+1)+' 章':'／ 全文';
    g('author-prev').disabled=!ranges.length||(!whole&&selected===0);g('author-next').disabled=!ranges.length||(!whole&&selected>=ranges.length-1);
    g('author-scope-toggle').hidden=!ranges.length;g('author-scope-toggle').textContent=whole?'回到章节':'编辑全文';
    prose(t);stats(t);startCard(Boolean(s.trim()));
  }
  function openChapter(ix,fromProject=true){
    if(!Number.isInteger(ix)||ix<0)return;
    refresh();
    const ch=project.chapters[ix], target=fromProject&&ch ? (ranges[ix]?.title===ch.title ? ix : ranges.findIndex(r=>r.title===ch.title)) : ix;
    if(fromProject&&ch&&target<0&&(ranges.length||ch.title!=='正文')){
      // An imported cast-only chapter or renamed script may have no source.
      chapterNo=ix;page=0;renderEditor();setTab('cast');note('此章没有同名的源文稿，已打开独立配音脚本。');return;
    }
    setTab('scripts');whole=false;selected=Math.max(0,target);refresh();
    const match=fromProject&&ch ? ix : project.chapters.findIndex((c,i)=>c.title===ranges[target]?.title&&i===target);
    if(match>=0){chapterNo=match;page=0;renderEditor();}body.scrollTop=0;reading.scrollTop=0;
    document.dispatchEvent(new CustomEvent('abs:author-chapter',{detail:{index:selected}}));
  }
  function createChapter(){
    refresh();
    const names=new Set([...ranges.map(r=>r.title),...project.chapters.map(c=>c.title)]);let n=Math.max(ranges.length,project.chapters.length)+1;
    let title='第 '+n+' 章';while(names.has(title))title='第 '+(++n)+' 章';
    raw.value+=(raw.value.trim()?'\n\n':'')+title+'\n';
    project.chapters.push({id:uid(),title,segments:[]});
    chapterNo=project.chapters.length-1;page=0;raw.dispatchEvent(new Event('input',{bubbles:true}));renderEditor();renderToc();updateCounts();openChapter(chapterNo);
    body.focus();note('新章已建立。填写正文后，可通过「识别章节与段落」更新配音脚本。');
  }
  function commitText(next){
    const c=scope(),src=raw.value;
    if(c){if(lastSource!==src||src.slice(c.start,c.end)!==snapshot){refresh();note('原文已变动，已刷新章节。请重新编辑。',true);return false;}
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
    function change(){if(k==='target'){let v=Number(n.value);if(!Number.isFinite(v)||v<1||v>1000000){n.value=3000;}stats(snapshot);}else if(k==='size')pane.style.setProperty('--author-size',n.value+'px');else pane.style.setProperty('--au-font',n.value==='sans'?'system-ui,sans-serif':'"Songti SC","Noto Serif CJK SC","Noto Serif CJK JP","SimSun",Georgia,serif');try{localStorage.setItem(key,n.value);}catch{}}
    n.addEventListener('change',change);change();
  });
  for(const task of tasks){
    const b=node('button','','author-tool');b.type='button';b.setAttribute('aria-haspopup','dialog');const ico=document.createElementNS(svgNS,'svg');ico.setAttribute('viewBox','0 0 24 24');ico.setAttribute('aria-hidden','true');const p=document.createElementNS(svgNS,'path');p.setAttribute('d',task[3]);ico.append(p);
    const label=node('span');label.append(node('b',task[0]),node('span',captions[tasks.indexOf(task)],'author-tool-caption'));b.append(ico,label,node('i','›'));b.onclick=()=>{
      active=task;basis=null;result='';serial++;g('author-result-title').textContent=task[0];g('author-instructions').value=task[2];
      const s=scope();g('author-result-info').textContent='范围：'+(s?s.title:'全文')+' · 生成会发送正文，远程服务可能收费。';g('author-result-state').textContent=!snapshot.trim()?'请先写入或导入正文。':config.writing?'':'未配置写作模型。';
      g('author-result').hidden=g('author-apply').hidden=g('author-take').hidden=true;g('author-generate').disabled=!snapshot.trim()||!config.writing;g('author-model-link').hidden=!!config.writing;dialog.showModal();
    };g('author-cards').append(b);
  }
  g('author-close').onclick=()=>dialog.close();dialog.addEventListener('close',()=>{serial++;});
  g('author-generate').onclick=async()=>{
    refresh();const input=snapshot,task=active,token=++serial,curr=project,chapter=scope()?.head??-1,criteria=g('author-instructions').value.trim();
    if(!input.trim()||!criteria){g('author-result-state').textContent='请先填写正文和本次要求。';return;}
    const stage=task[1], models=readWriter().models, role=task===tasks[1]?'character':'planner';
    const req=stage==='review' ? {stage:'specialist',specialist:role,draft:input,constraints:criteria,model:models[role==='character'?'review':'outline']||undefined}
      : {stage,draft:stage==='draft'?'':input,outline:stage==='draft'?input:'',constraints:criteria,review:stage==='revise'?criteria:'',models,length:'short'};
    const submit=g('author-generate');submit.disabled=true;g('author-result-state').textContent='正在等待模型返回…';result='';g('author-apply').hidden=g('author-take').hidden=g('author-result').hidden=true;
    try{const response=await api('/api/write',req);if(token!==serial)return;result=String(response.text||'').trim();if(!result)throw Error('模型没有返回文本。');
      basis={owner:curr,chapter,input};g('author-result').textContent=result;g('author-result').hidden=g('author-take').hidden=false;
      g('author-apply').hidden=stage==='review';g('author-apply').textContent=stage==='draft'?'追加到本章':'替换本章正文';g('author-result-state').textContent=stage==='review'?'建议已生成，原文未修改。':'待确认';
    }catch(e){if(token===serial)g('author-result-state').textContent=e.message||'请求失败，请重试。';}finally{if(token===serial)submit.disabled=false;}
  };
  g('author-take').onclick=()=>{if(result)download(active[0]+'.txt',result,'text/plain;charset=utf-8');};
  g('author-apply').onclick=()=>{refresh();if(!basis||basis.owner!==project||basis.chapter!==(scope()?.head??-1)||basis.input!==snapshot){g('author-result-state').textContent='文稿或所选章节已经变化。可以导出建议，但不会覆盖新内容。';g('author-apply').hidden=true;return;}
    if(commitText(active[1]==='draft'?snapshot+'\n\n'+result:result)){dialog.close();note('原文已更新，配音脚本未改动。');}};
  window.absAuthor={openChapter,createChapter,refresh,focus,sourceReplaced};refresh();
})();
