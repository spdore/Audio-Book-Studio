'use strict';
(() => {
  const T = (zh, en) => window.studioT ? window.studioT(zh, en) : zh;
  const id = s => document.getElementById(s), dlg = id('model-settings'), form = id('model-form'),
    base = id('model-base-url'), model = id('model-name'), key = id('model-key'),
    save = id('model-save'), test = id('model-test'), reset = id('model-reset'), status = id('model-status');
  let saved, busy = false, revision = 0;
  const msg = (text, error=false) => { status.textContent = text; status.classList.toggle('model-error',error); };
  async function request(suffix='', data){
    let r;try { r = await fetch('/api/settings/writing'+suffix, data === undefined ? {cache:'no-store',headers:{'Accept-Language':window.studioLanguage||'zh-CN'}} :
      {method:'POST',headers:{'Content-Type':'application/json','X-Studio-Settings':'1','Accept-Language':window.studioLanguage||'zh-CN'},body:JSON.stringify(data),cache:'no-store'}); }
    catch {throw Error(T('无法连接本机工作台，请确认服务仍在运行。',"Cannot connect to the local studio. Check that the service is running."));}
    const val = await r.json(); if (!r.ok) throw Error(val.error||T('设置操作失败。',"Could not update settings.")); return val;
  }
  function controls() {
    const edited = !!saved && (base.value.trim()!==saved.base_url || model.value.trim()!==saved.model || !!key.value);
    for(const f of [base,model,key]) f.disabled = busy;
    save.disabled = busy || !saved || !edited; test.disabled = busy || !saved?.ready || edited;
    reset.disabled = busy; reset.hidden = saved?.source!=='local';
    id('model-close').disabled=busy;
    if(saved)key.placeholder=saved.source==='local'&&saved.has_key&&base.value.trim()===saved.base_url?T('留空保留已有密钥',"Leave blank to keep the saved key"):T('本机服务可留空；远程服务必填',"Optional for local services; required for remote services");
  }
  function populate(state) {
    saved=state; base.value=state.base_url||''; model.value=state.model||'';key.value='';
    config.writing=state.ready;
    id('provider-state').textContent=state.ready?T('写作模型已配置',"Writing model configured"):T('未配置写作模型',"No writing model configured");
    id('model-source').textContent= state.source==='local'?T('配置来源：本机',"Source: local settings"):state.source==='environment'?T('配置来源：启动环境变量',"Source: environment variables"):T('未配置',"Not configured");
    id('model-route').textContent=state.base_url||T('尚未设置',"Not set");
    if(id('author-result-state')?.closest('dialog')?.open){
      id('author-model-link').hidden=state.ready;
      id('author-generate').disabled=!state.ready||!id('source-text').value.trim();
      if(state.ready) id('author-result-state').textContent='';
    }
    controls();
  }
  async function open(){
    if(dlg.open)return;
    const token=++revision; busy=true;saved=null;base.value=model.value=key.value='';id('model-source').textContent='';id('model-route').textContent=T('正在读取…',"Loading…");
    msg(T('正在读取本机配置…',"Loading local settings…"));dlg.showModal();controls();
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
  for(const f of [base,model,key])f.addEventListener('input',()=>{controls();msg(T('修改后先保存，再测试连接。',"Save your changes before testing the connection."));});
  form.addEventListener('submit',e=>{e.preventDefault();if(!form.reportValidity()||save.disabled)return;action(async()=>{
    const data={base_url:base.value.trim(),model:model.value.trim()};if(key.value)data.api_key=key.value;
    populate(await request('',data));msg(T('已保存 · 未测试',"Saved · Not tested"));
  });});
  test.onclick=()=>action(async()=>{msg(T('正在测试已保存的配置…',"Testing the saved configuration…"));await request('/test',{});msg(T('连接成功',"Connection successful"));});
  reset.onclick=()=>{if(!confirm(T('移除本机保存的地址、模型与密钥，并恢复使用启动环境变量？不会删除项目。',"Remove the locally saved address, model and key, and use the startup environment variables instead? Projects will not be deleted.")))return;
    action(async()=>{populate(await request('',{reset:true}));msg(T('已移除本机设置。',"Local settings removed."));});};
  window.absModelSettings={open};
})();
