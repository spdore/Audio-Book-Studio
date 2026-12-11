'use strict';
// Server truth is scoped to the selected book or to the independent recording bindery.
// A request issued from a previous view must not populate the current view.
const studioJobHistory = (() => {
  let scope=null, version=0, timer=0, legacy=false, status='';
  const isMix=()=>location.hash==='#mix';
  const selected=()=>isMix()?(legacy?'legacy':'standalone'):(project.id||'');
  function controls(){
    if(document.getElementById('job-scope'))return;
    const holder=el('div','','job-scope'), caption=el('p','','hint'); caption.id='job-scope';
    const toggle=btn('其他旧任务',()=>{legacy=!legacy;return sync();},'quiet');toggle.id='job-legacy';
    holder.append(caption,toggle);$('job-list').before(holder);
  }
  function describe(){
    controls();
    const text=scope==='legacy'?'旧版未归类任务：旧记录没有项目编号，不会自动归到某本书。':
      scope==='standalone'?'独立录音装订：这些任务不属于任何小说项目。':
      scope?'当前项目的制作任务 · 自动从本机读取。':'保存项目后，制作结果会随项目保留在本机。';
    $('job-scope').textContent=text+(status?' '+status:'');
    $('job-legacy').hidden=!isMix();$('job-legacy').textContent=legacy?'返回录音装订任务':'查看未归类的旧任务';
  }
  const endpoint=s=>s==='standalone'||s==='legacy'?'/api/job-history/'+s:'/api/projects/'+encodeURIComponent(s)+'/jobs';
  async function sync(force=false){
    if(!isMix())legacy=false;
    const next=selected();
    if(scope===next&&!force)return;
    const changed=scope!==next, token=++version;
    clearTimeout(timer);scope=next;status=scope?'正在读取…':'';
    if(changed){jobs=[];renderJobs();}describe();
    if(!scope)return;
    try{
      const {jobs:records}=await api(endpoint(next));
      if(token!==version||next!==selected())return;
      jobs=records;status='';renderJobs();describe();
      if(jobs.some(j=>['queued','running'].includes(j.status)))timer=setTimeout(()=>sync(true),900);
    }catch(e){
      if(token!==version||next!==selected())return;
      status='暂时无法读取，稍后重试。';describe();timer=setTimeout(()=>sync(true),4000);
    }
  }
  function added(job){
    if(!job?.id)throw Error('没有取得任务编号。');
    if(job.scope==='standalone'&&isMix())legacy=false;
    const source=job.scope==='standalone'?'standalone':job.project_id;
    if(!source||source!==selected())return;
    sync(true);note('制作任务已加入队列，完成后可在页面下方下载。');
  }
  async function hide(job){
    const before=version;
    await api('/api/jobs/'+encodeURIComponent(job.id)+'/hide',{});
    if(before===version||scope===selected())await sync(true);
  }
  return {sync,added,hide};
})();
