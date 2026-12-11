'use strict';
// Server truth is scoped to the selected book or to the independent recording bindery.
// A request issued from a previous view must not populate the current view.
const studioJobHistory = (() => {
  const T = (zh, en) => window.studioT ? window.studioT(zh, en) : zh;
  let scope=null, version=0, timer=0, legacy=false, status='';
  const isMix=()=>location.hash==='#mix';
  const selected=()=>isMix()?(legacy?'legacy':'standalone'):(project.id||'');
  function controls(){
    if(document.getElementById('job-scope'))return;
    const holder=el('div','','job-scope'), caption=el('p','','hint'); caption.id='job-scope';
    const toggle=btn(T('其他旧任务',"Other past jobs"),()=>{legacy=!legacy;return sync();},'quiet');toggle.id='job-legacy';
    holder.append(caption,toggle);$('job-list').before(holder);
  }
  function describe(){
    controls();
    const text=scope==='legacy'?T('未归类的旧任务',"Uncategorized past jobs"):
      scope==='standalone'?T('独立装订任务',"Standalone binding jobs"):
      scope?T('当前项目',"Current project"):T('项目未保存',"Project not saved");
    $('job-scope').textContent=text+(status?' '+status:'');
    $('job-legacy').hidden=!isMix();$('job-legacy').textContent=legacy?T('返回录音装订任务',"Back to recording jobs"):T('查看未归类的旧任务',"View uncategorized past jobs");
  }
  const endpoint=s=>s==='standalone'||s==='legacy'?'/api/job-history/'+s:'/api/projects/'+encodeURIComponent(s)+'/jobs';
  async function sync(force=false){
    if(!isMix())legacy=false;
    const next=selected();
    if(scope===next&&!force)return;
    const changed=scope!==next, token=++version;
    clearTimeout(timer);scope=next;status=scope?T('正在读取…',"Loading…"):'';
    if(changed){jobs=[];renderJobs();}describe();
    if(!scope)return;
    try{
      const {jobs:records}=await api(endpoint(next));
      if(token!==version||next!==selected())return;
      jobs=records;status='';renderJobs();describe();
      if(jobs.some(j=>['queued','running'].includes(j.status)))timer=setTimeout(()=>sync(true),900);
    }catch(e){
      if(token!==version||next!==selected())return;
      status=T('暂时无法读取，稍后重试。',"Could not load jobs. Retrying shortly.");describe();timer=setTimeout(()=>sync(true),4000);
    }
  }
  function added(job){
    if(!job?.id)throw Error(T('没有取得任务编号。',"No job ID was returned."));
    if(job.scope==='standalone'&&isMix())legacy=false;
    const source=job.scope==='standalone'?'standalone':job.project_id;
    if(!source||source!==selected())return;
    sync(true);note(T('任务已加入队列。',"Job queued."));
  }
  async function hide(job){
    const before=version;
    await api('/api/jobs/'+encodeURIComponent(job.id)+'/hide',{});
    if(before===version||scope===selected())await sync(true);
  }
  return {sync,added,hide};
})();
