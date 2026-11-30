let current=null,timer=null,busy=false;
const $=id=>document.getElementById(id);
const status=t=>$('status').textContent=t;
async function api(path,options={}){
  const controller=new AbortController(),timeout=(!options.method||options.method==='GET')?setTimeout(()=>controller.abort(),20000):null;
  try{
    const r=await fetch(path,{...options,signal:controller.signal});
    if(!r.ok){let detail;try{detail=(await r.json()).detail}catch{}const error=Error(typeof detail==='string'?detail:detail?JSON.stringify(detail):`The local service could not complete this request (${r.status}). Please try again.`);error.status=r.status;throw error}
    return await r.json();
  }catch(error){if(error.status)throw error;throw Error(error.name==='AbortError'?'The local service is taking too long to respond. Please try again.':'Cannot reach the local video service. Keep the app open and try again.')}finally{if(timeout)clearTimeout(timeout)}
}
const post=(path,data)=>api(path,{method:'POST',headers:{'Content-Type':'application/json',...(window.publishingHeaders?.()||{})},body:JSON.stringify(data)});
let libraryVersion=0,libraryProjects=[],openVersion=0,editRevision=0,pollFailures=0;
document.addEventListener('input',event=>{if(event.target.closest('#editor,#word-controls'))editRevision++});
function studioTime(seconds){const n=Math.max(0,Math.floor(Number(seconds)||0));return n>=3600?`${Math.floor(n/3600)}:${String(Math.floor(n/60)%60).padStart(2,'0')}:${String(n%60).padStart(2,'0')}`:`${Math.floor(n/60)}:${String(n%60).padStart(2,'0')}`}
function markCurrentProject(){for(const b of $('projects').querySelectorAll('.project')){const selected=b.dataset.projectId===current;b.classList.toggle('is-current',selected);if(selected)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')}}
function updateProjectMeta(p){const clips=p.clips?.length||0,exports=p.exports?.length||0;$('project-summary').textContent=[Number.isFinite(p.duration)?`${studioTime(p.duration)} source video`:null,`${clips} ${clips===1?'clip':'clips'}`,`${exports} ${exports===1?'export':'exports'}`].filter(Boolean).join(' · ');$('clip-count').textContent=clips;$('export-count').textContent=exports}
async function library(){
  const version=++libraryVersion;
  const [ps,deleted]=await Promise.all([api('/api/projects'),api('/api/trash')]);
  if(version!==libraryVersion)return;
  libraryProjects=ps;renderLibraryProjects();
  $('trash-projects').replaceChildren();$('trash-count').textContent=deleted.length;
  if(!deleted.length)$('trash-projects').textContent='No deleted projects.';
  for(const p of deleted){
    const row=document.createElement('div');row.className='trash-row';const name=document.createElement('span');name.textContent=p.name;
    const restore=document.createElement('button');restore.textContent='Restore';restore.setAttribute('aria-label',`Restore ${p.name}`);
    restore.onclick=async()=>{restore.disabled=true;try{await post(`/api/trash/${p.id}/restore`,{});await library();status(`Restored “${p.name}” to your library.`)}catch(e){status(e.message)}finally{restore.disabled=false}};
    const purge=document.createElement('button');purge.textContent='Delete permanently';purge.className='permanent-delete';purge.setAttribute('aria-label',`Permanently delete ${p.name}`);
    purge.onclick=()=>permanentlyDeleteProject(p,purge);
    const actions=document.createElement('div');actions.className='trash-actions';actions.append(restore,purge);
    row.append(name,actions);$('trash-projects').append(row);
  }
}
function renderLibraryProjects(){
  $('projects').replaceChildren();
  $('project-count').textContent=libraryProjects.length;
  const query=$('project-search').value.trim().toLowerCase();
  const ps=libraryProjects.filter(p=>String(p.name||'Untitled project').toLowerCase().includes(query));
  if($('project-sort').value==='name')ps.sort((a,b)=>String(a.name).localeCompare(String(b.name)));
  if(!ps.length)$('projects').textContent=query?'No matching projects.':'No projects yet.';
  for(const p of ps){
    const row=document.createElement('div');row.className='project-row';
    const b=document.createElement('button');b.className='project';const title=document.createElement('span');title.className='project-title';title.textContent=p.name;b.append(title);const meta=document.createElement('span');meta.className='project-meta';meta.textContent=p.metadata_error?'Needs recovery':p.processing?'Processing…':p.source_ready===false?'Import incomplete':`${p.clip_count||0} ${(p.clip_count||0)===1?'clip':'clips'}${p.duration?' · '+studioTime(p.duration):''}`;b.append(meta);b.title=p.name;b.dataset.projectId=p.id;b.onclick=()=>openProject(p.id);
    const del=document.createElement('button');del.className='project-delete';del.textContent='Delete';del.setAttribute('aria-label',`Delete ${p.name}`);
    del.onclick=()=>deleteSavedProject(p,del);row.append(b,del);$('projects').append(row);
  }
  markCurrentProject();
}
let permanentDeleteTarget=null,permanentDeleteBusy=false;
function permanentlyDeleteProject(p,button){
  const dialog=$('permanent-delete-dialog');if(dialog.open)return;
  permanentDeleteTarget={project:p,button};$('permanent-delete-name').textContent=p.name;
  $('permanent-delete-error').textContent='';$('permanent-delete-confirm').disabled=false;
  $('permanent-delete-cancel').disabled=false;dialog.showModal();
}
$('permanent-delete-cancel').onclick=()=>{if(!permanentDeleteBusy)$('permanent-delete-dialog').close()};
$('permanent-delete-dialog').addEventListener('cancel',event=>{if(permanentDeleteBusy)event.preventDefault()});
$('permanent-delete-confirm').onclick=async()=>{
  if(!permanentDeleteTarget||permanentDeleteBusy)return;
  const {project:p,button}=permanentDeleteTarget;permanentDeleteBusy=true;
  button.disabled=true;$('permanent-delete-confirm').disabled=true;$('permanent-delete-cancel').disabled=true;
  $('permanent-delete-error').textContent='Deleting project files…';
  try{
    await api(`/api/trash/${p.id}`,{method:'DELETE',headers:{'Content-Type':'application/json'},body:JSON.stringify({confirmed:true})});
    $('permanent-delete-dialog').close();permanentDeleteTarget=null;
    status(`Permanently deleted “${p.name}” and its local video files.`);await library();
  }catch(e){$('permanent-delete-error').textContent=e.message;status(e.message)}
  finally{permanentDeleteBusy=false;button.disabled=false;$('permanent-delete-confirm').disabled=false;$('permanent-delete-cancel').disabled=false}
};
function showWorkspaceView(view){
  const projectView=view==='project'&&Boolean(current);
  $('create-screen').hidden=projectView;$('project-screen').hidden=!projectView;
  $('return-project').hidden=!current;
  $('create-project').setAttribute('aria-current',projectView?'false':'page');
  if(!projectView)for(const video of document.querySelectorAll('#project-screen video'))video.pause();
  document.querySelector('.workspace-content').scrollIntoView({block:'start'});
}
$('create-project').onclick=()=>showWorkspaceView('create');
$('return-project').onclick=()=>showWorkspaceView('project');
function releaseProjectVideos(){
  for(const v of document.querySelectorAll('video')){v.pause();v.removeAttribute('src');v.load()}
}
function clearProject(){
  clearTimeout(timer);openVersion++;current=null;busy=false;window.clipDirty=false;window.captionDirty=false;window.pendingSpeakerClip=null;window.previewRequestedFor=null;
  releaseProjectVideos();$('discovery-progress').hidden=true;$('editor').hidden=true;$('rendered-preview').hidden=true;
  const empty={id:null,clips:[],exports:[],words:[],segments:[]};
  window.drawFraming?.(empty);window.drawWords?.(empty);window.drawClipProject?.(empty);window.drawPublishingProject?.(empty);
  $('framing-image').hidden=true;$('design-image').hidden=true;
  $('social-video').hidden=true;$('social-auto').checked=false;$('social-consent').checked=false;
  $('caption-preview').replaceChildren();$('transcript').value='';$('name').textContent='';$('source-link').replaceChildren();$('retry-import').hidden=true;
  markCurrentProject();showWorkspaceView('create');
}
async function deleteSavedProject(p,button){
  const dialog=$('delete-project-dialog');if(dialog.open)return;
  $('delete-project-name').textContent=p.name;
  $('delete-unsaved').hidden=!(current===p.id&&(window.captionDirty||window.clipDirty));
  dialog.returnValue='cancel';dialog.showModal();
  const approved=await new Promise(resolve=>dialog.addEventListener('close',()=>resolve(dialog.returnValue==='delete'),{once:true}));
  if(!approved)return;
  button.disabled=true;
  try{
    if(current===p.id)releaseProjectVideos();
    await api(`/api/projects/${p.id}`,{method:'DELETE'});
    if(current===p.id)clearProject();
    await library();status(`Deleted “${p.name}”. You can restore it from Recently deleted.`);
  }catch(e){status(e.message);if(current===p.id){const video=$('video');video.src=`/media/${p.id}/source.mp4`}}
  finally{button.disabled=false}
}
function draw(p){
  window.drawFraming?.(p);window.drawWords?.(p);window.drawClipProject?.(p);window.drawPublishingProject?.(p);
  const source=`/media/${p.id}/source.mp4`;
  if(p.source_ready!==false && $('video').getAttribute('src')!==source)$('video').src=source;
  $('source-link').replaceChildren();
  if(p.source_url){const a=document.createElement('a');a.href=p.source_url;a.textContent='Original video';a.target='_blank';a.rel='noopener noreferrer';$('source-link').append(a)}
  $('retry-import').hidden=!(p.source_ready===false && !['queued','running'].includes(p.job?.status));
  $('name').textContent=p.name;$('editor').hidden=false;
  markCurrentProject();
  $('transcript').value=p.segments.map(s=>`[${s.start.toFixed(1)}] ${s.text}`).join('\n');
}
function showJob(job){
  if(job.status==='error')window.previewRequestedFor=null;
  window.editorJobStatus?.(job);
  const running=['queued','running'].includes(job.status),progress=$('job-progress');progress.hidden=!running;
  const percent=job.message?.match(/(\d+(?:\.\d+)?)%/);if(Number.isFinite(job.progress))progress.value=job.progress;else if(percent)progress.value=Math.min(100,Number(percent[1]));else progress.removeAttribute('value');
  const finding=job.operation==='analyze',panel=$('discovery-progress');panel.hidden=!finding;
  if(finding){
    const value=job.status==='error'?0:Number.isFinite(job.progress)?Math.max(0,Math.min(100,job.progress)):null;
    if(value===null)$('discovery-bar').removeAttribute('value');else $('discovery-bar').value=value;
    $('discovery-percent').textContent=job.status==='error'?'Stopped':value===null?'Working…':`${value}%`;
    $('discovery-progress-title').textContent=job.status==='done'?'Clips ready':job.status==='error'?'Clip discovery stopped':'Finding clips…';
    $('discovery-stage').textContent=job.message;
  }
}
async function openProject(id){
  if(id===current){showWorkspaceView('project');return}
  await window.flushAutosave?.();
  if((window.captionDirty||window.clipDirty)&&!confirm('Discard unsaved edits?'))return;
  const version=++openVersion,revision=editRevision;status('Opening project…');
  try{
    const p=await api('/api/projects/'+id);if(version!==openVersion)return;
    if(revision!==editRevision&&(window.captionDirty||window.clipDirty)&&!confirm('You made more edits while this project was loading. Discard them and switch projects?'))return;
    clearTimeout(timer);releaseProjectVideos();current=id;pollFailures=0;busy=false;window.clipDirty=false;window.captionDirty=false;
    window.previewRequestedFor=null;$('rendered-preview').hidden=true;$('connection-state').hidden=true;$('playback-notice').hidden=true;
    draw(p);showWorkspaceView('project');poll();
  }catch(e){if(version===openVersion)status(e.message)}
}
async function poll(){
  clearTimeout(timer);const id=current;if(!id)return;
  try{
    const job=await api('/api/projects/'+id+'/job');if(id!==current)return;
    pollFailures=0;$('connection-state').hidden=true;const wasBusy=busy;busy=['running','queued'].includes(job.status);
    for(const key of ['analyze','export','save-clip','save-framing','preview-framing','preview-captions','transcribe-clip','track-speakers','detect-webcam','save-words'])$(key).disabled=busy;
    window.setClipBusy?.(busy);showJob(job);status(job.message);
    if(!busy){
      const p=await api('/api/projects/'+id);if(id!==current)return;draw(p);
      if(p.source_ready===false)status(p.job?.message||p.import_error||'Import incomplete. Use Retry import.');
      if(job.preview_file&&(wasBusy||window.previewRequestedFor===id)){window.previewRequestedFor=null;window.showRenderedPreview?.(id,job.preview_file)}
      for(const key of ['analyze','export','save-clip','save-framing','preview-framing','preview-captions','transcribe-clip','track-speakers','detect-webcam'])$(key).disabled=p.source_ready===false;
      window.refreshPublishing?.();await library();
    }else{if(!wasBusy)library().catch(()=>{});timer=setTimeout(poll,1200)}
  }catch(e){if(id===current){pollFailures++;$('connection-state').hidden=false;status(e.message+' Checking again…');timer=setTimeout(poll,Math.min(10000,1500*2**Math.min(pollFailures-1,3)))}}
}
function uploadVideo(form){return new Promise((resolve,reject)=>{
  const xhr=new XMLHttpRequest();xhr.open('POST','/api/projects');
  xhr.upload.onprogress=event=>{if(event.lengthComputable){const percent=Math.round(event.loaded/event.total*100);$('job-progress').hidden=false;$('job-progress').value=percent;status(`Uploading video… ${percent}%`);if(percent===100)status('Receiving upload and queuing video preparation…')}};
  xhr.onerror=()=>reject(Error('Upload connection interrupted. Your existing projects are safe; try importing the file again.'));
  xhr.onload=()=>{let result;try{result=JSON.parse(xhr.responseText)}catch{}if(xhr.status>=200&&xhr.status<300)resolve(result);else reject(Error(typeof result?.detail==='string'?result.detail:'Upload failed. Please try again.'))};xhr.send(form);
})}
$('upload').onsubmit=async e=>{e.preventDefault();const button=e.submitter;button.disabled=true;try{status('Importing video…');const f=new FormData();f.append('file',$('file').files[0]);const p=await uploadVideo(f);await library();await openProject(p.id)}catch(e){status(e.message)}finally{button.disabled=false;if(!busy)$('job-progress').hidden=true}};
$('analyze').onclick=async()=>{try{if(window.captionDirty||window.clipDirty)throw Error('Save your edits before processing.');$('analyze').disabled=true;showJob({operation:'analyze',status:'queued',progress:0,message:'Queuing clip discovery…'});await post(`/api/projects/${current}/analyze`,{model:$('model').value,minimum:+$('minimum').value,maximum:+$('maximum').value,discovery:$('discovery-mode').value,content_type:$('content-type').value,ai_model:$('ai-model').value.trim()});poll()}catch(e){status(e.message);$('analyze').disabled=busy;showJob({operation:'analyze',status:'error',message:e.message})}};
const SMART_HELP='Smart AI transcribes the whole video on this PC, then a local AI model reads the transcript and picks self-contained moments with a strong hook and payoff, cut at sentence boundaries and ranked best first. A 20-minute video takes a few minutes. Captions are ready afterwards.';
const AI_SETUP={smart_ai:'Requires Ollama (ollama.com). One-time setup: run <code>ollama pull gemma3:12b</code> (about 8 GB). Any local Ollama model works; larger models pick better clips. Videos with little speech work better with Quick scan. Scores are editorial estimates, not viral probabilities. Everything stays on this computer.',
  local_ai:'Requires Ollama and a downloaded vision model, e.g. <code>ollama pull gemma3:12b</code>. Reviews up to eight loudness-based candidates (transcript plus three frames each) alongside the repository benchmark; moments outside those candidates may be missed. Scores are estimates, not viral probabilities. Processing stays on this computer.'};
$('discovery-mode').onchange=()=>{const mode=$('discovery-mode').value,smart=mode==='smart_ai',ai=mode==='local_ai'||smart,benchmark=mode==='repo_virality'||mode==='local_ai';$('ai-options').hidden=!ai;$('virality-info').hidden=!benchmark;if(ai)$('ai-help').innerHTML=AI_SETUP[mode];$('ai-status').textContent='';$('discovery-heading').textContent=smart?'Discover highlights · smart AI':mode==='local_ai'?'Discover highlights · benchmark + local AI':benchmark?'Discover highlights · repository benchmark':'Discover highlights · quick scan';$('discovery-help').textContent=smart?SMART_HELP:benchmark?'Find clips transcribes only candidate ranges and ranks them using the repository benchmark. Open “Repository score breakdown” for measurements and assumptions.'+(ai?' The local vision model also adds conversation/gameplay feedback.':' This mode does not require Ollama.'):'Find clips scans audio activity without transcription. Choose a moment below, then Transcribe clip. The speech model is loaded only for selected clips; export with captions also transcribes just that range.'};
$('check-local-ai').onclick=async()=>{const button=$('check-local-ai');button.disabled=true;$('ai-status').textContent='Checking local model…';try{const r=await post('/api/local-ai/check',{model:$('ai-model').value.trim(),vision:$('discovery-mode').value!=='smart_ai'});$('ai-status').textContent=r.message}catch(e){$('ai-status').textContent=e.message}finally{button.disabled=false}};
$('discovery-mode').onchange();
$('export').onclick=async()=>{try{if(window.captionDirty)throw Error('Save caption corrections before exporting.');const options=await window.saveCurrentClip();options.publication=window.exportPublication?.()||null;if(options.layout==='podcast'&&!options.speaker_shots?.length)window.pendingSpeakerClip=options.clip_id;await post(`/api/projects/${current}/export`,options);if(options.publication)$('social-auto').checked=false;poll()}catch(e){status(e.message)}};
$('transcribe-clip').onclick=async()=>{try{if(window.captionDirty)throw Error('Save caption corrections first.');await post(`/api/projects/${current}/transcribe`,{start:+$('start').value,end:+$('end').value,model:$('model').value});poll()}catch(e){status(e.message)}};
$('layout').onchange=()=>{if($('layout').value==='original')$('captions').checked=false};
$('video').ontimeupdate=()=>{if($('video').currentTime>=+$('end').value&&+$('end').value>+$('start').value)$('video').pause()};
library().catch(e=>status(e.message));

$('link-import').onsubmit=async e=>{
  e.preventDefault();
  const button=$('import-link');button.disabled=true;
  try{status('Queuing video import…');const p=await post('/api/import-link',{url:$('video-url').value,quality:Number($('import-quality').value)});await library();await openProject(p.id)}catch(e){status(e.message)}finally{button.disabled=false}
};
$('retry-import').onclick=async()=>{try{await post(`/api/projects/${current}/retry-import`,{});poll()}catch(e){status(e.message)}};

$('project-search').addEventListener('input',renderLibraryProjects);
$('project-sort').addEventListener('change',renderLibraryProjects);
$('reconnect').onclick=()=>poll();
$('rename-project').onclick=()=>{
  if(!current)return;const dialog=$('rename-dialog');dialog.dataset.pid=current;$('project-name-input').value=$('name').textContent;$('rename-error').textContent='';dialog.showModal();$('project-name-input').focus();$('project-name-input').select();
};
$('rename-cancel').onclick=()=>$('rename-dialog').close();
$('rename-form').onsubmit=async event=>{
  event.preventDefault();const button=$('rename-save'),pid=$('rename-dialog').dataset.pid;button.disabled=true;
  try{const result=await api(`/api/projects/${pid}`,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:$('project-name-input').value})});if(current===pid)$('name').textContent=result.name;await library();$('rename-dialog').close();status('Project renamed.')}catch(error){$('rename-error').textContent=error.message}finally{button.disabled=false}
};
window.downloadClipCaptions=async format=>{
  try{
    if(!current)throw Error('Open a project first.');if(busy)throw Error('Wait for processing to finish before downloading captions.');if(window.captionDirty||window.clipDirty)throw Error('Save your clip and caption edits before downloading captions.');
    const query=new URLSearchParams({start:$('start').value,end:$('end').value,format});const clipId=window.currentClipId?.();if(clipId)query.set('clip_id',clipId);
    $('caption-download-status').textContent='Preparing caption download…';status('Preparing caption download…');const response=await fetch(`/api/projects/${current}/captions?${query}`);
    if(!response.ok){const error=await response.json();throw Error(error.detail||'Could not download captions.')}
    const url=URL.createObjectURL(await response.blob()),link=document.createElement('a');link.href=url;link.download=`clip-${$('start').value}-${$('end').value}.${format}`;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);$('caption-download-status').textContent='Caption download ready. Timing starts at the beginning of this clip.';status('Caption download ready. Timing starts at the beginning of this clip.');
  }catch(error){$('caption-download-status').textContent=error.message;status(error.message)}
};
for(const format of ['srt','vtt','txt'])$('download-'+format).onclick=()=>window.downloadClipCaptions(format);
document.addEventListener('keydown',async event=>{
  if(!(event.ctrlKey||event.metaKey)||event.key.toLowerCase()!=='s'||!current||document.querySelector('dialog[open]'))return;
  event.preventDefault();if(window.clipSaving||window.captionSaving){status('A save is already in progress.');return}if(busy){status('Wait for processing to finish before saving edits.');return}
  try{if(window.captionDirty)await window.saveCaptionCorrections?.();if(window.clipDirty)await window.saveCurrentClip();status('Edits saved locally.')}catch(error){status(error.message)}
});

$('video').addEventListener('error',()=>{if(current&&$('video').getAttribute('src'))$('playback-notice').hidden=false});
$('repair-playback').onclick=()=>{$('repair-error').textContent='';$('repair-dialog').showModal()};
$('repair-cancel').onclick=()=>$('repair-dialog').close();
$('repair-confirm').onclick=async()=>{
  const button=$('repair-confirm');button.disabled=true;
  try{if(window.clipDirty||window.captionDirty)throw Error('Save your edits before preparing playback.');releaseProjectVideos();await post(`/api/projects/${current}/repair-playback`,{});$('repair-dialog').close();$('playback-notice').hidden=true;poll()}catch(error){$('repair-error').textContent=error.message}finally{button.disabled=false}
};
