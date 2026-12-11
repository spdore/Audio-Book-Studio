'use strict';
/* Self-contained workspace over the existing local project's writing API.
   No timers, telemetry, external resources, or unattended specialist calls. */
(() => {
 const E = id => document.getElementById(id), root = E('pane-writer'); if (!root) return;
 const make = (tag, text, cls) => {const node=document.createElement(tag); if(text!==undefined)node.textContent=text; if(cls)node.className=cls;return node;};
 const paths={flow:'M4 7h13l-3-3 M20 17H7l3 3 M16 4l3 3-3 3 M8 14l-3 3 3 3', team:'M12 3a2 2 0 1 0 .01 0 M5 17a2 2 0 1 0 .01 0 M19 17a2 2 0 1 0 .01 0 M12 8v4 M5 15v-3h14v3',log:'M4 4h16v12H9l-5 4z M8 8h8 M8 12h5',files:'M5 3h10l4 4v14H5z M14 3v5h5 M8 12h8 M8 16h6',sliders:'M3 6h7m4 0h7M3 12h12m4 0h2M3 18h3m4 0h11 M10 3v6m5 0v6M6 15v6',layers:'M12 3 3 8l9 5 9-5z M3 12l9 5 9-5 M3 16l9 5 9-5',user:'M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0 M4 21v-2a8 6 0 0 1 16 0v2z',edit:'m4 17 11-12 4 4L8 20l-5 1z M13 7l4 4',text:'M4 5h16M4 10h16M4 15h12M4 20h8',play:'m8 4 12 8-12 8z',check:'m3 12 6 6L21 6',world:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M2 12h20 M12 2a19 19 0 0 1 0 20 19 19 0 0 1 0-20',shield:'m12 2 8 3v7c0 5-4 8-8 10-4-2-8-5-8-10V5z M8 12l3 3 5-6',archive:'M4 6c0-4 16-4 16 0s-16 4-16 0v12c0 4 16 4 16 0V6 M4 12c0 4 16 4 16 0',voice:'M3 9v6 M7 5v14 M11 2v20 M15 7v10 M19 4v16 M22 10v4',flag:'M4 22V3h15l-3 4 3 4H4',goal:'M20 12a8 8 0 1 1-8-8 M16 12a4 4 0 1 1-4-4 M12 12l8-8',clock:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M12 6v6l4 2'};
 function icon(k){const svg=document.createElementNS('http://www.w3.org/2000/svg','svg'),p=document.createElementNS(svg.namespaceURI,'path');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');p.setAttribute('d',paths[k]||paths.files);svg.append(p);return svg;}
 root.querySelectorAll('[data-cw-icon]').forEach(n=>n.replaceChildren(icon(n.dataset.cwIcon)));
 const roles={
  planner:['大纲助手','layers','设计章节大纲与关键情节转折。','根据故事目标整理章节结构，明确冲突、伏笔和转折。','outline'],
  world:['世界观编辑','world','检查世界规则与已有设定。','梳理设定冲突，区分已有证据与尚待补全的世界规则。','review'],
  character:['人物塑造师','user','深化人物动机、性格与关系。','聚焦角色动机、成长轨迹与关系。结合原句定位人物行为的矛盾。','review'],
  stylist:['文风润色师','edit','调整语言节奏与叙事视角。','提出可比较的局部改写，保持情节与人称视角不变。','revise'],
  continuity:['连贯性审校','shield','核对情节、时序和伏笔回收。','检查段落衔接、时间线和因果关系，标出需要作者确认之处。','review'],
  facts:['事实校验','archive','比对正文与设定，不联网核查。','仅比对输入材料中的事实；需外部资料的问题标为待查，不声称查证。','review'],
  audio_script:['配音脚本助手','voice','按角色拆分对白与旁白。','把选中章节整理成逐行脚本，保持原文次序，不擅自添加对白。','draft']
 };
 const steps=[['用户目标','goal','premise'],['大纲生成','layers','outline'],['章节草稿','files','draft'],['审校优化','edit','review'],['定稿输出','flag','revision']];
 const stateMap=new WeakMap(), busy=new WeakMap(), extraCtx=new WeakMap(); let selected='character', view='flow', side='details', raf=0, lastProject=null;
 function getState(p=project){if(stateMap.has(p))return stateMap.get(p);let raw={};try{raw=JSON.parse(p?.writing?.collaboration||'{}')||{};}catch{}const d={notes:{},outputs:{},events:[],controls:{}};
  for(const k of Object.keys(roles)){const v=raw.controls?.[k];if(v&&Array.isArray(v)&&v.length===3&&v.every(n=>Number.isInteger(n)&&n>=0&&n<=100)) d.controls[k]=v.slice();}
  for(const k of Object.keys(roles)){if(typeof raw.notes?.[k]==='string')d.notes[k]=raw.notes[k].slice(0,4000);const s=raw.outputs?.[k];if(s&&typeof s.text==='string'&&typeof s.model==='string')d.outputs[k]={text:s.text.slice(0,120000),model:s.model.slice(0,200),at:Number(s.at)||0,applied:s.applied===true,stamp:String(s.stamp||'').slice(0,60)};}
  if(Array.isArray(raw.events))d.events=raw.events.filter(x=>x&&['result','apply','error'].includes(x.kind)&&typeof x.label==='string').slice(0,40).map(x=>({kind:x.kind,label:x.label.slice(0,200),at:Number(x.at)||0,role:String(x.role||'').slice(0,50)}));
  stateMap.set(p,d);return d;
 }
 const serialize = ()=>JSON.stringify(getState());
 function add(p,kind,label,role=''){const d=getState(p);d.events.unshift({kind,label,role,at:Date.now()});d.events.length=Math.min(d.events.length,40);}
 function value(id){return (E(id)?.value||'').trim();}
 function context(){
   const c=project.chapters?.[chapterNo], segments=c?.segments||[], manuscript=segments.map(s=>s.speaker&&s.speaker!=='narrator'?s.speaker+'：'+s.text:s.text).join('\n').trim();
   const draft=manuscript||value('draft')||value('source-text');
   const include=extraCtx.get(project)||{};
   return {synopsis:value('premise'),outline:value('outline'),draft,world:include.world?String(project.library?.world||''):'',people:include.people?String(project.library?.people||''):'',source:manuscript?c.title:value('draft')?'正文草稿':'原始文稿'};
 }
 function stamp(c){let h=2166136261;for(const s of [c.synopsis,c.outline,c.draft,c.source,c.world,c.people]){for(let i=0;i<s.length;i++)h=Math.imul(h^s.charCodeAt(i),16777619);h=Math.imul(h^65535,16777619);}return String(h>>>0);}
 function label(kind){return kind==='apply'?'已采纳':kind==='result'?'待审阅':kind==='active'?'运行中':kind==='error'?'未完成':kind==='queued'?'已排队':'待运行';}
 function tone(kind){return {apply:'done',result:'review',active:'active',error:'error'}[kind]||'idle';}
 function status(k){const out=getState().outputs[k],job=busy.get(project);return job?.key===k||job?.active?.has(k)?'active':job?.queued?.has(k)?'queued':out?(out.applied?'apply':'result'):'idle';}
 function badge(kind){const n=make('span',label(kind),'cw-tag cw-agent-tag');n.dataset.tone=tone(kind);return n;}
 function setView(v){view=v;['flow','files','settings'].forEach(x=>E('cw-'+x).hidden=v!==x);root.querySelectorAll('[data-cw-view]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.cwView===v)));}
 function setSide(v){side=v;['details','history','output'].forEach(x=>E('cw-'+x).hidden=v!==x);root.querySelectorAll('[data-cw-side]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.cwSide===v)));}
 function list(target,rows,empty){target.replaceChildren();if(!rows.length){target.append(make('p',empty,'cw-subtle'));return;}rows.forEach(r=>{const line=make('div',undefined,'cw-log-row');line.append(icon(r.kind==='apply'?'check':r.kind==='error'?'flag':'log'),make('span',r.label),make('small',new Date(r.at).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'})));target.append(line);});}
 // Keep controls connected to the actual manuscript and role request; the diagram
 // is an interaction surface, not a baked-in prototype image.
 const flowCard=E('cw-flow').querySelector('.cw-flow-card'), teamCard=E('cw-flow').querySelector('.cw-team-card');
 const summaryLine=root.querySelector('.cw-heading');summaryLine.append(flowCard.querySelector('.cw-brief'));
 const bar=flowCard.querySelector('.cw-runbar'),flowTitle=flowCard.querySelector('.cw-card-title');
 flowTitle.append(bar);bar.querySelector('#write-full').textContent='运行';bar.querySelector('#write-full').setAttribute('aria-label','运行创作流程');bar.querySelector('#write-book').textContent='有声书';bar.querySelector('#write-book').title='生成有声书';bar.querySelector('#write-book').setAttribute('aria-label','生成有声书');
 root.querySelector('.cw-top>strong').textContent='协作中心 · 多智能体协同';
 for(const b of root.querySelectorAll('.cw-top [data-cw-view]')) b.prepend(icon(({flow:'team',files:'text',settings:'sliders'})[b.dataset.cwView]));
 const teamLink=make('button','智能体管理');teamLink.type='button';teamLink.prepend(icon('user'));teamLink.title='跳到协作智能体';root.querySelector('.cw-top [data-cw-view="settings"]').before(teamLink);
 teamLink.onclick=()=>{setView('flow');teamCard.scrollIntoView({block:'nearest'});E('cw-agents').querySelector('[aria-pressed="true"]')?.focus({preventScroll:true});};
 flowTitle.querySelector('h3').replaceChildren(icon('flow'),document.createTextNode('当前协作流程：章节创作'));
 teamCard.querySelector('.cw-card-title>.cw-subtle').remove();
 const stageNet=make('div',undefined,'cw-network');E('cw-agents').before(stageNet);
 const wires=document.createElementNS('http://www.w3.org/2000/svg','svg');wires.classList.add('cw-wires');wires.setAttribute('aria-hidden','true');stageNet.append(wires,E('cw-agents'));
 function drawWires(){const box=stageNet.getBoundingClientRect();if(box.width<1||!matchMedia('(min-width:700px)').matches)return;
  const nodes=Array.from(E('cw-agents').children,n=>{const a=n.getBoundingClientRect();return {x:a.left-box.left,y:a.top-box.top,w:a.width,h:a.height};});
  const pth=(path)=>{const n=document.createElementNS(wires.namespaceURI,'path');n.setAttribute('d',path);return n;};const dot=(x,y)=>{const n=document.createElementNS(wires.namespaceURI,'circle');n.setAttribute('cx',x);n.setAttribute('cy',y);n.setAttribute('r','1.8');return n;};
  const ds=[];for(const [i,j] of [[0,1],[1,2],[3,4],[4,5]]){const a=nodes[i],b=nodes[j],x=a.x+a.w,y=a.y+a.h/2;ds.push(pth('M'+x+' '+y+'H'+b.x),dot(x,y),dot(b.x,y));}
  for(const [i,j] of [[0,3],[1,4],[2,5]]){const a=nodes[i],b=nodes[j],x=a.x+a.w/2,y=a.y+a.h;ds.push(pth('M'+x+' '+y+'V'+b.y),dot(x,y),dot(x,b.y));}
  const last=nodes[6];for(const [i,side] of [[3,'left'],[5,'right']]){const a=nodes[i],x=a.x+a.w/2,y=a.y+a.h,end=side==='left'?last.x:last.x+last.w,target=last.y+last.h/2,r=side==='left'?16:-16;ds.push(pth('M'+x+' '+y+'V'+(target-16)+'q0 16 '+r+' 16H'+end),dot(end,target));}
  wires.setAttribute('viewBox','0 0 '+box.width+' '+box.height);wires.replaceChildren(...ds);
 }
 const observed=new ResizeObserver(drawWires);observed.observe(stageNet);
 const logCard=root.querySelector('.cw-log-card'),logTitle=logCard.querySelector('.cw-card-title');logTitle.querySelector('h3').replaceChildren(icon('log'),document.createTextNode('协作动态 · 最近记录'));
 const live=make('span','实时更新','cw-live'),filterBar=make('div',undefined,'cw-filterbar'),filterOptions=[['all','全部'],['result','结果'],['apply','采纳'],['error','异常']];
 filterBar.setAttribute('role','group');filterBar.setAttribute('aria-label','动态分类');const originalFilter=E('cw-filter');
 // Keep native keyboard selection; the segmented shortcuts share the same value.
 originalFilter.options[0].text='全部';originalFilter.setAttribute('aria-label','筛选协作动态');filterBar.append(originalFilter);
 for(const [key,label] of filterOptions.slice(1)){const b=make('button',label);b.type='button';b.dataset.logKind=key;b.onclick=()=>{originalFilter.value=key;render();};filterBar.append(b);}
 logTitle.append(filterBar,live);
 const inspector=E('cw-details'),configPanel=E('cw-model').closest('.cw-info'),params=make('div',undefined,'cw-card cw-info cw-tuning');
 const tuningTitle=make('h4','参数设置');tuningTitle.prepend(icon('sliders'));params.append(tuningTitle);
 const paramNames=['创作深度','风格贴合度','创新程度'],defaults=[80,90,60];
 const sliders=paramNames.map((name,i)=>{const l=make('label'),span=make('span',name),r=make('input'),o=make('output');r.type='range';r.min='0';r.max='100';r.step='5';r.setAttribute('aria-label',name);l.append(span,r,o);params.append(l);
  r.addEventListener('input',()=>{const d=getState(),v=(d.controls[selected]||defaults).slice();v[i]=Number(r.value);d.controls[selected]=v;o.textContent=v[i]+'%';changed();});return [r,o];});
 configPanel.before(params);E('cw-settings').append(configPanel);
 function instructions(d,k){const text=d.notes[k]||'',v=d.controls[k]||defaults;return v ? (text.slice(0,3850)+(text?'\n':'')+paramNames.map((n,i)=>n+'：'+v[i]+'%').join('；')) : text;}
 const estimate=make('div',undefined,'cw-card cw-info cw-meter');const meterTitle=make('h4','本次调用');meterTitle.prepend(icon('clock'));const meterValue=make('p',undefined,'cw-subtle');estimate.append(meterTitle,meterValue);inspector.append(estimate);
 const outputLink=make('button','查看完整输出 →','cw-view-output');outputLink.type='button';outputLink.onclick=()=>{setSide('output');render();};E('cw-snippet').after(outputLink);
 function goField(id){if(id==='premise')setView('flow');else setView('files');const n=E(id);n.focus();n.scrollIntoView({block:'nearest'});}
 function choose(k){if(!roles[k])return;selected=k;setSide('details');render();if(matchMedia('(max-width:960px)').matches)E('cw-role-name').scrollIntoView({block:'start'});}
 for(const [k,[name,glyph,summary]] of Object.entries(roles)){const b=make('button');b.type='button';b.dataset.cwRole=k;b.setAttribute('aria-label',name);b.setAttribute('aria-pressed','false');const t=make('span',name,'cw-agent-title');b.append(icon(glyph),t,make('span',summary,'cw-agent-copy'));b.onclick=()=>choose(k);E('cw-agents').append(b);}
 for(const [name,glyph,id] of steps){const b=make('button',undefined,'cw-step');b.type='button';b.dataset.cwField=id;const t=make('span',undefined,'cw-step-title');t.append(icon(glyph),make('span',name));b.append(t,make('small','待输入'));b.onclick=()=>goField(id);E('cw-pipeline').append(b);}
 function render(){
  if(root.hidden)return;if(lastProject!==project){lastProject=project;selected='character';setView('flow');setSide('details');}
  const d=getState(),c=context(),rec=d.outputs[selected],info=roles[selected],activity=busy.get(project);
  const stageToField={outline:'outline',outline_review:'outline',outline_revise:'outline',draft:'draft',review:'review',revise:'revision'};
  let filled=0;for(const b of E('cw-pipeline').children){const field=b.dataset.cwField,has=!!value(field),current=activity?.type==='pipeline'&&stageToField[activity.key]===field;const n=b.lastChild;n.textContent=current?'运行中':has?'已有内容':'待输入';n.dataset.tone=current?'active':has?'done':'idle';if(has)filled++;}
  E('cw-pipe-state').textContent=activity?.type==='pipeline'?'流程运行中':filled+' / 5 份文档';E('cw-pipe-state').dataset.tone=activity?.type==='pipeline'?'active':filled===5?'done':'idle';
  for(const b of E('cw-agents').children){const k=b.dataset.cwRole;b.setAttribute('aria-pressed',String(k===selected));const title=b.querySelector('.cw-agent-title');title.replaceChildren(document.createTextNode(roles[k][0]),badge(status(k)));}
  E('cw-role-name').textContent=info[0];E('cw-role-icon').replaceChildren(icon(info[1]));E('cw-role-state').textContent=label(status(selected));E('cw-role-state').dataset.tone=tone(status(selected));E('cw-role-desc').textContent=info[3];
  const ctx=E('cw-context');ctx.replaceChildren();for(const [name,text] of [['故事设定',c.synopsis],['章节大纲',c.outline],[c.source,c.draft]]){const l=make('div',undefined,'cw-context-line');l.append(icon('files'),document.createTextNode(name),make('span',text?text.length.toLocaleString()+' 字符':'未提供'));ctx.append(l);}
  for(const [key,title] of [['world','世界观档案'],['people','人物设定']]){const text=project.library?.[key];if(typeof text!=='string'||!text.trim())continue;
   const l=make('label',undefined,'cw-context-pick'),b=make('input');b.type='checkbox';b.dataset.cwContext=key;b.checked=!!(extraCtx.get(project)||{})[key];
   b.onchange=()=>{extraCtx.set(project,{...(extraCtx.get(project)||{}),[key]:b.checked});schedule();};l.append(b,document.createTextNode('附上'+title),make('span',text.length.toLocaleString()+' 字符'));ctx.append(l);}
  if(document.activeElement!==E('cw-instructions'))E('cw-instructions').value=d.notes[selected]||'';
  E('cw-snippet').textContent=rec?rec.text.slice(0,115)+(rec.text.length>115?'…':''):'暂无输出';
  E('cw-output-text').textContent=rec?.text||'尚无输出文档。';outputLink.hidden=!rec;
  const weights=d.controls[selected]||defaults;sliders.forEach(([r,o],i)=>{if(document.activeElement!==r)r.value=weights[i];o.textContent=weights[i]+'%';});
  const total=[c.synopsis,c.outline,c.draft,c.world,c.people,instructions(d,selected)].reduce((n,v)=>n+Array.from(v||'').length,0);
  meterValue.textContent='输入 '+total.toLocaleString()+' 字符 · 1 次请求';
  E('cw-download').disabled=!rec;E('cw-apply').disabled=!rec||rec.applied||!!activity;E('cw-run').disabled=!!activity;
  E('cw-run').textContent=status(selected)==='active'?'运行中…':rec?'重新运行':'运行此角色';
  E('cw-apply').textContent=rec?.applied?'已采纳':selected==='planner'?'采纳为大纲':selected==='audio_script'?'送入文稿台':'采纳到审稿意见';
  E('cw-model').textContent='模型：'+(value('model-'+info[4])||'服务端默认')+' · 单次手动调用';
  const f=E('cw-filter').value;filterBar.dataset.active=f;for(const b of filterBar.querySelectorAll('button'))b.setAttribute('aria-pressed',String(f===b.dataset.logKind));list(E('cw-log'),d.events.filter(r=>f==='all'||r.kind===f).slice(0,6),f==='all'?'暂无运行记录':'暂无记录');
  list(E('cw-history'),d.events.filter(r=>r.role===selected).slice(0,12),'该角色还没有运行记录。');
 }
 function schedule(){if(raf)return;raf=requestAnimationFrame(()=>{raf=0;render();});}
 async function runRole(){
  if(writing||busy.get(project))throw Error('请等待当前任务结束。');if(!config.writing)throw Error('尚未配置写作模型。请点击顶栏「模型设置」；不会自动调用付费服务。');
  const k=selected,c=context(),owner=project;if(!(c.synopsis||c.outline||c.draft))throw Error('请先填写创作目标，或导入章节、粘贴草稿。');
  if(c.synopsis.length>30000||c.outline.length>100000||c.draft.length>100000)throw Error('所选文稿过长，请先拆分章节或缩短输入。');
  const hasOutput=!!getState(owner).outputs[k];
  if(!confirm('将显示的上下文发送给已配置的写作服务，运行「'+roles[k][0]+'」一次。'+(hasOutput?'本次结果将替换该角色的上次输出。':'')+'继续吗？'))return;
  const request={stage:'specialist',specialist:k,synopsis:c.synopsis,outline:c.outline,draft:c.draft,world:c.world,people:c.people,constraints:instructions(getState(owner),k),model:value('model-'+roles[k][4])};busy.set(owner,{key:k,type:'specialist'});render();note('正在运行'+roles[k][0]+'…');
  try{const out=await api('/api/write',request);if(typeof out.text!=='string'||!out.text)throw Error('没有取得可用的智能体输出。');
    if(owner!==project){download('协作结果-'+roles[k][0]+'.txt',out.text,'text/plain;charset=utf-8');note('项目已切换。结果已单独导出，未写入当前项目。');return;}
    getState(owner).outputs[k]={text:out.text,model:String(out.model||''),at:Date.now(),applied:false,stamp:stamp(c)};add(owner,'result',roles[k][0]+'返回了 '+out.text.length+' 字符，等待审阅。',k);changed();stash();note('专项审阅已完成，尚未改变文稿。');
  }catch(err){if(owner===project){add(owner,'error',roles[k][0]+'：'+err.message,k);changed();}throw err;}finally{busy.delete(owner);render();}
 }
 // Parallel group jobs are always explicitly launched by the operator. A group
 // snapshots the disclosed context once and sends at most two requests at a time.
 const launch=make('button','并行协作');launch.id='cw-batch-open';launch.type='button';launch.setAttribute('aria-haspopup','dialog');teamCard.querySelector('.cw-card-title').append(launch);
 const dialog=make('dialog',undefined,'cw-batch-dialog');dialog.id='cw-batch-dialog';dialog.setAttribute('aria-labelledby','cw-batch-title');
 const heading=make('h3','并行协作');heading.id='cw-batch-title';const description=make('p','选择角色（最多同时运行两项）','cw-subtle');
 const group=make('fieldset');group.append(make('legend','参与角色'));const picks=[];
 for(const [key,info] of Object.entries(roles)){const box=make('input');box.type='checkbox';box.value=key;box.checked=key==='character'||key==='continuity';picks.push(box);const l=make('label');l.append(box,icon(info[1]),document.createTextNode(info[0]));group.append(l);}
 const summary=make('p',undefined,'cw-subtle'), modelNotice=make('p','会替换已有结果。远程调用可能收费。','cw-subtle');summary.id='cw-batch-summary';
 const foot=make('div',undefined,'cw-batch-foot'),cancel=make('button','取消'),start=make('button','开始并行协作','cw-primary');start.id='cw-batch-start';cancel.type=start.type='button';foot.append(cancel,start);dialog.append(heading,description,group,summary,modelNotice,foot);document.body.append(dialog);
 function values(){return picks.filter(b=>b.checked).map(b=>b.value);}
 function updateBatch(){const keys=values(),c=context();start.disabled=!keys.length;summary.textContent='本次 '+keys.length+' 次模型调用 · 输入：'+[c.synopsis&&'创作目标',c.outline&&'大纲',c.draft&&c.source,c.world&&'世界观档案',c.people&&'人物设定'].filter(Boolean).join('、');}
 group.addEventListener('change',updateBatch);let modalOwner;
 launch.onclick=()=>{if(writing||busy.get(project)){note('请等待当前协作任务结束。',true);return;}modalOwner=project;updateBatch();dialog.showModal();};cancel.onclick=()=>dialog.close();
 async function batchRun(keys){
   if(modalOwner!==project)throw Error('项目已切换，请重新选择参与角色。');
   if(!keys.length||writing||busy.get(project))throw Error('请选择角色并等待其他任务结束。');
   if(!config.writing)throw Error('尚未配置写作模型，未运行并行协作。');
   const owner=project,c=context();if(!(c.synopsis||c.outline||c.draft))throw Error('先提供创作目标、章节或已有草稿。');
   if(c.synopsis.length>30000||c.outline.length>100000||c.draft.length>100000)throw Error('文稿过长，请缩短输入或分章处理。');
   const pending=[...keys],results={},job={type:'batch',active:new Set(),queued:new Set(keys)},signature=stamp(c);
   const requests=Object.fromEntries(keys.map(k=>[k,{stage:'specialist',specialist:k,synopsis:c.synopsis,outline:c.outline,draft:c.draft,world:c.world,people:c.people,constraints:instructions(getState(owner),k),model:value('model-'+roles[k][4])}]));
   let successes=0;busy.set(owner,job);render();note('正在并行审阅 '+keys.length+' 项，最多同时运行两项…');
   async function worker(){while(pending.length){
     const k=pending.shift();job.queued.delete(k);job.active.add(k);schedule();
     try{const a=await api('/api/write',requests[k]);if(typeof a.text!=='string'||!a.text)throw Error('未返回有效文本。');
       const res={text:a.text,model:String(a.model||''),at:Date.now(),applied:false,stamp:signature};results[k]=res;successes++;
       if(project===owner){getState(owner).outputs[k]=res;add(owner,'result',roles[k][0]+'完成并行审阅，等待采纳。',k);changed();stash();}}
     catch(err){results[k]={error:err.message};if(project===owner){add(owner,'error',roles[k][0]+'：'+err.message,k);changed();stash();}}
     finally{job.active.delete(k);schedule();}
   }}
   try{await Promise.all(Array.from({length:Math.min(2,keys.length)},worker));if(owner!==project){download('并行协作结果.json',JSON.stringify(results,null,2),'application/json');note('项目已切换，刚才整组结果已单独导出。');return;}
     note('并行协作完成：'+successes+' 项返回结果，'+(keys.length-successes)+' 项未完成。结果尚未写入原稿。',successes!==keys.length);}
   finally{busy.delete(owner);render();}
 }
 start.onclick=()=>{const keys=values();dialog.close();run(()=>batchRun(keys));};
 function adopt(){
  const k=selected,rec=getState().outputs[k];if(!rec||rec.applied)return;
  if(rec.stamp!==stamp(context())&&!confirm('此结果生成后，输入文稿已变化。仍要使用这一旧结果吗？'))return;
  if(k==='planner'){if(value('outline')&&!confirm('用该角色的结果替换当前大纲？'))return;E('outline').value=rec.text;}
  else if(k==='audio_script'){if(!canReplaceSource())return;E('source-text').value=rec.text;updateCounts();}
  else{const old=value('review');E('review').value=[old,'【'+roles[k][0]+'】\n'+rec.text].filter(Boolean).join('\n\n');}
  rec.applied=true;add(project,'apply','已采纳「'+roles[k][0]+'」的结果。',k);changed();stash();render();if(k==='audio_script')setTab('scripts');note(k==='audio_script'?'配音脚本已送入文稿台，尚未重新拆章。':'已采纳，原始稿件保持不变。');
 }
 root.querySelectorAll('[data-cw-view]').forEach(b=>b.onclick=()=>{setView(b.dataset.cwView);render();});
 root.querySelectorAll('[data-cw-side]').forEach(b=>b.onclick=()=>{setSide(b.dataset.cwSide);render();});
 E('cw-filter').onchange=render;E('cw-run').onclick=()=>run(runRole);E('cw-apply').onclick=()=>run(adopt);
 E('cw-download').onclick=()=>{const r=getState().outputs[selected];if(r)download(roles[selected][0]+'.txt',r.text,'text/plain;charset=utf-8');};
 E('cw-instructions').oninput=()=>{getState().notes[selected]=E('cw-instructions').value;changed();};
 root.addEventListener('input',schedule);new MutationObserver(schedule).observe(root,{attributes:true,attributeFilter:['hidden']});
 ['save-state','provider-state','feedback','segment-list'].forEach(id=>{if(E(id))new MutationObserver(schedule).observe(E(id),{subtree:true,characterData:true,childList:true});});
 window.absCollab={serialize,refresh:schedule,openRole(k){setTab('writer');render();choose(k);},isRunning(){return !!busy.get(project);},
 begin(owner,stage){busy.set(owner,{type:'pipeline',key:stage});schedule();},
 returned(owner,response){if(owner!==project)return;for(const h of Array.isArray(response.history)?response.history:[]){add(owner,'result',(stageNames[h.stage]||h.stage)+(h.chapter?' · 第 '+h.chapter+' 章':'')+' · '+(h.model||'默认模型'));}if(response.partial)add(owner,'error','流程中断：'+(stageNames[response.failed_stage]||response.failed_stage||'未知步骤'));schedule();},
 failed(owner,stage){if(owner===project){add(owner,'error',(stageNames[stage]||'完整流程')+'未完成。');changed();schedule();}},
 end(owner){if(busy.get(owner)?.type==='pipeline')busy.delete(owner);schedule();}};
 render();
})();
