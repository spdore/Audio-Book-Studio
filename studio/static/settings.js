'use strict';
(() => {
  const id = s => document.getElementById(s), dlg = id('model-settings'), form = id('model-form'),
    base = id('model-base-url'), model = id('model-name'), key = id('model-key'),
    save = id('model-save'), test = id('model-test'), reset = id('model-reset'), status = id('model-status');
  let saved, busy = false, revision = 0;
  const msg = (text, error=false) => { status.textContent = text; status.classList.toggle('model-error',error); };
  async function request(suffix='', data){
    let r;try { r = await fetch('/api/settings/writing'+suffix, data === undefined ? {cache:'no-store'} :
      {method:'POST',headers:{'Content-Type':'application/json','X-Studio-Settings':'1'},body:JSON.stringify(data),cache:'no-store'}); }
    catch {throw Error('无法连接本机工作台，请确认服务仍在运行。');}
    const val = await r.json(); if (!r.ok) throw Error(val.error||'设置操作失败。'); return val;
  }
  function controls() {
    const edited = !!saved && (base.value.trim()!==saved.base_url || model.value.trim()!==saved.model || !!key.value);
    for(const f of [base,model,key]) f.disabled = busy;
    save.disabled = busy || !saved || !edited; test.disabled = busy || !saved?.ready || edited;
    reset.disabled = busy; reset.hidden = saved?.source!=='local';
    id('model-close').disabled=busy;
    if(saved)key.placeholder=saved.source==='local'&&saved.has_key&&base.value.trim()===saved.base_url?'留空保留已有密钥':'本机服务可留空；远程服务必填';
  }
  function populate(state) {
    saved=state; base.value=state.base_url||''; model.value=state.model||'';key.value='';
    config.writing=state.ready;
    id('provider-state').textContent=state.ready?'写作模型已配置':'未配置写作模型';
    id('model-source').textContent= state.source==='local'?'当前使用：本机保存的设置。':state.source==='environment'?'当前使用：启动环境变量。若改用界面设置，请重新输入远程服务密钥。':'尚未配置写作模型。导入、编辑、离线配音仍可使用。';
    id('model-route').textContent=state.base_url||'尚未设置';
    if(id('author-result-state')?.closest('dialog')?.open){
      id('author-model-link').hidden=state.ready;
      id('author-generate').disabled=!state.ready||!id('source-text').value.trim();
      if(state.ready) id('author-result-state').textContent='模型已配置。点击生成后才会向服务发送正文。';
    }
    controls();
  }
  async function open(){
    if(dlg.open)return;
    const token=++revision; busy=true;saved=null;base.value=model.value=key.value='';id('model-source').textContent='';id('model-route').textContent='正在读取…';
    msg('正在读取本机配置…');dlg.showModal();controls();
    try{const state=await request();if(token!==revision)return;populate(state);msg('');}
    catch(e){if(token===revision)msg(e.message,true);}
    finally{if(token===revision){busy=false;controls();base.focus();}}
  }
  async function action(fn){
    if(busy)return;busy=true;controls();
    try{await fn();}catch(e){msg(e.message,true);}finally{busy=false;controls();}
  }
  for(const b of document.querySelectorAll('[data-model-settings]'))b.addEventListener('click',open);
  id('model-close').onclick=()=>dlg.close();
  dlg.addEventListener('close',()=>{++revision;key.value='';saved=null;});
  dlg.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
  for(const f of [base,model,key])f.addEventListener('input',()=>{controls();msg('修改后先保存，再测试连接。');});
  form.addEventListener('submit',e=>{e.preventDefault();if(!form.reportValidity()||save.disabled)return;action(async()=>{
    const data={base_url:base.value.trim(),model:model.value.trim()};if(key.value)data.api_key=key.value;
    populate(await request('',data));msg('已保存，尚未测试。保存没有调用模型。');
  });});
  test.onclick=()=>action(async()=>{msg('正在测试已保存的配置…');await request('/test',{});msg('连接成功：模型返回了有效响应。没有发送任何文稿。');});
  reset.onclick=()=>{if(!confirm('移除本机保存的地址、模型与密钥，并恢复使用启动环境变量？不会删除项目。'))return;
    action(async()=>{populate(await request('',{reset:true}));msg('已移除本机设置。');});};
  window.absModelSettings={open};
})();
