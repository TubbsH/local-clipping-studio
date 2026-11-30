let clipProject=null,selectedClipId=null,activeCardVideo=null,clipLimit=12;
function appendViralityReport(card,report,original){
  const details=document.createElement('details');details.className='virality-report';
  const summary=document.createElement('summary');summary.textContent='Repository score breakdown';details.append(summary);
  const paragraph=text=>{const p=document.createElement('p');p.textContent=text;details.append(p)};
  paragraph(`${report.score}/100 · text-coverage assumption range ${report.score_range[0]}–${report.score_range[1]}`);
  paragraph(report.notice);
  paragraph(`Analysis snapshot for source ${studioTime(original.start)}–${studioTime(original.end)}. Later trim, caption or framing edits do not recalculate this score.`);
  const fields=[['hook_motion_intensity','Opening motion index'],['scene_cut_rate','Estimated cuts / minute'],['audio_rms_energy','Audio RMS (0–1)'],['transcript_wpm','Transcript words / minute'],['text_overlay_ratio','Text coverage'],['color_vibrancy','Average color saturation (%)'],['resolution_aspect','Source width / height']];
  const list=document.createElement('dl');for(const [key,label] of fields){const term=document.createElement('dt'),value=document.createElement('dd');term.textContent=label;value.textContent=report.features[key]==null?'Not measured':String(report.features[key]);list.append(term,value)}details.append(list);
  for(const assumption of report.assumptions)paragraph(assumption);
  if(report.out_of_training_range.length)paragraph(`Outside synthetic training ranges: ${report.out_of_training_range.join(', ')}. Interpret this score cautiously.`);
  paragraph(`Model: ${report.model}. Dataset: ${report.dataset}.`);
  const link=document.createElement('a');link.href='https://github.com/123angmish/ai-virality-predictor';link.textContent='Scoring source · ai-virality-predictor · MIT';link.target='_blank';link.rel='noopener noreferrer';details.append(link);card.append(details);
}
window.currentClipId=()=>selectedClipId;
let searchProject=null,searchWords=[],searchWordSpan=0,clipTextCache=new Map();
function savedClipTranscript(clip){
  if(searchProject!==clipProject){searchProject=clipProject;searchWords=[...(clipProject.words||[])].sort((a,b)=>a.start-b.start);searchWordSpan=searchWords.reduce((n,w)=>Math.max(n,w.end-w.start),0);clipTextCache=new Map()}
  const key=`${clip.id}:${clip.start}:${clip.end}`;if(clipTextCache.has(key))return clipTextCache.get(key);
  let lo=0,hi=searchWords.length;while(lo<hi){const mid=(lo+hi)>>1;if(searchWords[mid].start<clip.start-searchWordSpan)lo=mid+1;else hi=mid}
  const text=[];for(let i=lo;i<searchWords.length&&searchWords[i].start<clip.end;i++){const word=searchWords[i];if(word.end>clip.start)text.push(clipProject.word_edits?.[word.id]??word.text)}
  if(!searchWords.length)for(const segment of clipProject.segments||[])if(segment.end>clip.start&&segment.start<clip.end)text.push(segment.text);
  const value=text.join(' ').toLowerCase();clipTextCache.set(key,value);return value;
}
window.clipDirty=false;
function projectClipDefaults(){return {layout:'vertical',focus_x:.5,focus_y:.5,fit_scale:1,facecam:{x:0,y:0,width:.25,height:.3},gameplay:{x:0,y:0,width:1,height:1},speaker_shots:[],speaker_hold:2,speaker_smooth:.35,...clipProject?.framing}}
function clipOptions(){const start=Number($('start').value),end=Number($('end').value);if(!Number.isFinite(start)||!Number.isFinite(end)||start<0||end<=start)throw Error('Choose an end time after the start time.');if(clipProject?.duration&&end>clipProject.duration+.05)throw Error('The clip must end within the source video.');const framing=validateFraming(),original=framing.layout==='original';
// The source shape can't carry burned-in captions or a headline; the server rejects them, so leave them out.
return {...framing,model:$('model').value,caption_theme:window.captionTheme?.(),start:Number($('start').value),end:Number($('end').value),captions:!original&&$('captions').checked,caption_style:$('caption-style').value,title:$('clip-title').value.trim()||`Clip ${Number($('start').value).toFixed(1)}s`,headline:original?'':$('headline').value.trim(),clip_id:selectedClipId}}
function applyClip(options){
  $('start').value=options.start;$('end').value=options.end;
  $('clip-title').value=options.title||'';$('headline').value=options.headline||'';
  $('captions').checked=options.captions??true;$('caption-style').value=options.caption_style||'karaoke';
  window.applyFraming({...framingOptions(),...options});
  window.applyCaptionTheme?.(options.caption_theme);
  window.clipDirty=false;$('clip-save-status').textContent='';
  $('clip-state').textContent=selectedClipId?'Saved clip · edits stay separate from the suggestion':'New clip';
  window.focusClipWords?.();updateWordPreview();window.syncEditorWorkspace?.();
}
function loadClip(c){
  if(window.commitPendingWord&&!window.commitPendingWord())return false;
  if(window.clipDirty&&!confirm('Discard unsaved clip settings?'))return false;
  selectedClipId=c.id;
  applyClip({...projectClipDefaults(),start:c.start,end:c.end,title:c.title,captions:projectClipDefaults().layout!=='original',headline:'',...(clipProject.clip_edits||{})[c.id]});
  window.showWebcamDetection?.(clipProject,c.id);
  $('video').currentTime=Number($('start').value);$('video').pause();renderClipCards();return true;
}
function renderClipCards(){
  updateProjectMeta(clipProject);
  for(const player of $('clips').querySelectorAll('video')){player.pause();player.removeAttribute('src');player.load()}
  $('clips').replaceChildren();
  if(!clipProject.clips.length){const e=document.createElement('p');e.className='empty';e.textContent='Find clips with the quick activity scan, or create a clip with your own timestamps.';$('clips').append(e)}
  const query=$('clip-search').value.trim().toLowerCase(),filter=$('clip-filter').value,sort=$('clip-sort').value;
  let rows=clipProject.clips.map(original=>({original,clip:{...original,...clipProject.clip_edits?.[original.id]}})).filter(({original,clip})=>{
    if(query&&!`${clip.title||''} ${clip.text||''}`.toLowerCase().includes(query)&&!savedClipTranscript(clip).includes(query))return false;
    return filter==='edited'?!!clipProject.clip_edits?.[original.id]:filter==='preview'?!!clipProject.clip_previews?.[original.id]:true;
  });
  if(sort==='shortest')rows.sort((a,b)=>(a.clip.end-a.clip.start)-(b.clip.end-b.clip.start));
  if(sort==='longest')rows.sort((a,b)=>(b.clip.end-b.clip.start)-(a.clip.end-a.clip.start));
  if(sort==='source')rows.sort((a,b)=>a.clip.start-b.clip.start);
  if(sort==='title')rows.sort((a,b)=>(a.clip.title||'').localeCompare(b.clip.title||''));
  $('clip-results').textContent=rows.length?`Showing ${Math.min(clipLimit,rows.length)} of ${rows.length} ${rows.length===1?'clip':'clips'}${rows.length!==clipProject.clips.length?' matching your filters':''}`:'';
  $('more-clips').hidden=rows.length<=clipLimit;
  if(!rows.length&&clipProject.clips.length){const empty=document.createElement('p');empty.className='empty';empty.textContent='No clips match these filters. ';const reset=document.createElement('button');reset.textContent='Clear filters';reset.onclick=()=>{$('clip-search').value='';$('clip-filter').value='all';renderClipCards()};empty.append(reset);$('clips').append(empty)}
  for(const {original} of rows.slice(0,clipLimit)){
    const c={...original,...(clipProject.clip_edits||{})[original.id]};
    const cached=clipProject.clip_previews?.[original.id];
    const card=document.createElement('article');card.className='clip';card.classList.toggle('selected',selectedClipId===original.id);
    const score=document.createElement('span');score.className='score';score.textContent=c.virality_review?`${c.score}/100 · ${c.start!==original.start||c.end!==original.end?'ORIGINAL RANGE':'REPOSITORY'} BENCHMARK`:c.discovery==='smart_ai'?`${c.score}/100 · AI PICK`:c.discovery==='local_ai'?`${c.score}/100 · AI EDITORIAL POTENTIAL`:c.discovery==='audio_activity'?'ACTIVITY SUGGESTION':c.score==null?'CUSTOM CLIP':`${c.score} · TRANSCRIPT SCORE`;
    const media=document.createElement('div');media.className='clip-media';
    const image=document.createElement('img');image.loading='lazy';image.decoding='async';image.alt=`Thumbnail for ${c.title}`;
    image.src=`/api/projects/${clipProject.id}/clips/${original.id}/thumbnail?v=${encodeURIComponent(JSON.stringify([c.start,c.end,c.layout,c.focus_x,c.focus_y,c.facecam,c.gameplay,clipProject.framing]))}`;
    image.onerror=()=>{image.hidden=true};
    const video=document.createElement('video');video.controls=true;video.preload='none';video.playsInline=true;video.hidden=true;video.setAttribute('aria-label',`${cached?'Styled':'Source'} preview: ${c.title}`);
    const play=document.createElement('button');play.className='clip-play';play.textContent=cached?'▶ Play styled clip':'▶ Play clip';
    play.onclick=()=>{
      activeCardVideo=video;
      $('video').pause();for(const other of $('clips').querySelectorAll('video'))if(other!==video)other.pause();
      if(!video.getAttribute('src'))video.src=cached?`/media/${clipProject.id}/${cached.file}`:`/media/${clipProject.id}/source.mp4#t=${c.start},${c.end}`;
      image.hidden=true;video.hidden=false;play.hidden=true;
      const begin=()=>{if(activeCardVideo!==video)return;video.currentTime=cached?0:c.start;video.play().catch(()=>{})};if(video.readyState>=1)begin();else{video.addEventListener('loadedmetadata',begin,{once:true});video.preload='metadata';video.load();video.play().catch(()=>{})}
    };
    video.addEventListener('play',()=>{activeCardVideo=video;$('video').pause();for(const other of $('clips').querySelectorAll('video'))if(other!==video)other.pause()});
    video.addEventListener('timeupdate',()=>{if(!cached&&video.currentTime>=c.end){video.pause();video.currentTime=c.start}});
    video.addEventListener('seeking',()=>{if(!cached&&(video.currentTime<c.start-.05||video.currentTime>c.end+.05))video.currentTime=c.start});
    media.append(image,video,play);
    const duration=document.createElement('span');duration.className='clip-duration';duration.textContent=studioTime(c.end-c.start);duration.setAttribute('aria-label',`Duration ${studioTime(c.end-c.start)}`);
    const state=document.createElement('span');state.className='clip-badge';state.textContent=cached?'Preview ready':clipProject.clip_edits?.[original.id]?'Edited':'Source';
    media.append(duration,state);
    const title=document.createElement('h2');title.textContent=c.title;
    const desc=document.createElement('p');desc.textContent=`${c.start.toFixed(1)}–${c.end.toFixed(1)}s · ${c.layout||'Project framing'}${clipProject.clip_edits?.[original.id]?' · Saved edits':''}`;
    const note=document.createElement('small');note.textContent=cached?'Styled preview · framing and saved captions':'Source playback · selected time range';
    const b=document.createElement('button');b.textContent='Edit clip';b.onclick=async()=>{await window.flushAutosave?.();if(loadClip(original))window.openClipEditor?.()};
    const transcribe=document.createElement('button');transcribe.className='clip-transcribe';transcribe.textContent='Transcribe clip';transcribe.disabled=busy;
    transcribe.onclick=async()=>{try{await window.flushAutosave?.();if(window.captionDirty||window.clipDirty)throw Error('Save editor changes first.');if(!loadClip(original))return;await post(`/api/projects/${clipProject.id}/transcribe`,{start:c.start,end:c.end,model:$('model').value});poll()}catch(e){status(e.message)}};
    const styled=document.createElement('button');styled.className='clip-transcribe';styled.textContent=(c.layout||clipProject.framing?.layout)==='podcast'&&!c.speaker_shots?.length?'Track speakers & preview':cached?'Refresh styled preview':'Create styled preview';styled.disabled=busy;
    styled.onclick=async()=>{try{
      await window.flushAutosave?.();
      if(window.captionDirty||window.clipDirty)throw Error('Save editor changes first.');
      if(!loadClip(original))return;
      const layout=c.layout||clipProject.framing?.layout||'vertical';
      const options={...clipProject.framing,...c,clip_id:original.id,model:$('model').value,captions:c.captions??layout!=='original'};
      window.previewRequestedFor=clipProject.id;const result=await post(`/api/projects/${clipProject.id}/preview-clip`,options);
      window.pendingSpeakerClip=original.id;
      if(result.file){window.previewRequestedFor=null;window.pendingSpeakerClip=null;window.showRenderedPreview?.(clipProject.id,result.file)}else poll();
    }catch(e){status(e.message)}};
    const actions=document.createElement('div');actions.className='clip-actions';actions.append(b,transcribe,styled);
    card.append(media,note,score,title,desc,actions);$('clips').append(card);
    if(c.virality_review)appendViralityReport(card,c.virality_review,original);
    if(c.ai_review){const review=c.ai_review,details=document.createElement('details'),summary=document.createElement('summary');const smart=review.scope==='full_transcript';summary.textContent=smart?'Why this pick?':c.virality_review?'Conversation & gameplay review':'Why this score?';details.append(summary);for(const text of [...(c.editorial_score!=null?[`Separate editorial assessment: ${c.editorial_score}/100`]:[]),`Hook ${review.hook}/10 · Payoff ${review.payoff}/10 · Clarity ${review.clarity}/10 · Novelty ${review.novelty}/10 · Emotion ${review.emotion}/10`,review.reason,...(smart?[`Picked by ${review.model} after reading the whole transcript. An editorial estimate, not a probability of going viral.`]:[`Visible evidence: ${review.visual_evidence}`,`Improve it: ${review.improvement}`,'Based on the candidate transcript and three sampled frames. Not a probability of going viral.'])]){const p=document.createElement('p');p.textContent=text;details.append(p)}card.append(details)}
  }
}
// Full-quality export → real file download (the server marks it as an attachment).
window.downloadExport=(pid,file)=>{
  const link=document.createElement('a');link.href=`/media/${pid}/${encodeURIComponent(file)}?download=1`;link.download='';
  document.body.append(link);link.click();link.remove();status('Downloading your finished MP4…');
};
// Most recent export made from a given saved clip, or null.
window.latestExportFor=(p,clipId)=>{
  if(!p||!clipId)return null;
  for(const file of [...(p.exports||[])].reverse())if(p.export_details?.[file]?.settings?.clip_id===clipId)return file;
  return null;
};
function renderExportHistory(){
  $('exports').replaceChildren();
  if(!clipProject.exports.length){const empty=document.createElement('p');empty.className='muted';empty.textContent='Exported clips appear here with the settings used to create them.';$('exports').append(empty)}
  for(const file of [...clipProject.exports].reverse()){
    const record=clipProject.export_details?.[file];const row=document.createElement('div');row.className='export-entry';
    const src=`/media/${clipProject.id}/${file}`,name=document.createElement('strong');name.className='export-name';name.textContent=record?.settings.title||'Exported clip';row.append(name);
    const pid=clipProject.id,save=document.createElement('button');save.className='export-download';save.textContent='Download MP4';save.onclick=()=>window.downloadExport(pid,file);row.append(save);
    const play=document.createElement('button');play.textContent='Preview MP4';play.onclick=()=>{$('video').pause();$('export-player').src=src;$('export-player').hidden=false;$('export-player').play().catch(()=>{})};row.append(play);const upload=document.createElement('button');upload.textContent='Upload / publish';upload.onclick=()=>window.preparePublication?.(clipProject.id,file,record?.settings.title||'');row.append(upload);
    const details=document.createElement('small');
    details.textContent=record?`${new Date(record.created_at).toLocaleString()} · ${record.settings.start.toFixed(1)}–${record.settings.end.toFixed(1)}s · ${record.settings.layout} · ${record.settings.captions?record.settings.caption_style:'No captions'}${record.settings.headline?' · Headline':''}`:'Earlier export · settings were not recorded';row.append(details);
    if(record){const button=document.createElement('button');button.textContent='Load export settings';button.onclick=()=>{
      if(window.clipDirty&&!confirm('Discard unsaved clip settings?'))return;
      selectedClipId=null;applyClip({...record.settings,clip_id:null});window.clipDirty=true;
      $('clip-save-status').textContent='Loaded as a new draft. Export uses current saved caption corrections; the earlier MP4 stays unchanged.';renderClipCards();window.openClipEditor?.();
    };row.append(button)}
    $('exports').append(row);
  }
}
window.drawClipProject=p=>{
  const changed=clipProject?.id!==p.id,becameReady=clipProject?.source_ready===false&&p.source_ready!==false;clipProject=p;
  if(changed)window.showWebcamDetection?.(p,null);
  if(changed){clipLimit=12;$('clip-search').value='';$('clip-filter').value='all';$('clip-sort').value='suggested';$('export-player').pause();$('export-player').hidden=true;$('export-player').removeAttribute('src');selectedClipId=null;applyClip({...framingOptions(),start:0,end:Math.min(30,p.duration||30),title:'',headline:'',captions:$('layout').value!=='original',caption_style:'karaoke'})}
  else if(becameReady&&!window.clipDirty&&!selectedClipId){applyClip({...framingOptions(),start:0,end:Math.min(30,p.duration||30),title:'',headline:'',captions:$('layout').value!=='original',caption_style:'karaoke'})}
  if(window.pendingSpeakerClip&&!busy){
    const saved=p.clip_edits?.[window.pendingSpeakerClip];
    if(saved?.speaker_shots?.length){selectedClipId=window.pendingSpeakerClip;applyClip({...framingOptions(),...saved});$('speaker-status').textContent=`${saved.speaker_shots.length} camera points. Review the styled preview and adjust any incorrect switches.`}
    window.pendingSpeakerClip=null;
  }
  window.finishWebcamDetection?.(p);
  renderClipCards();renderExportHistory();window.syncEditorWorkspace?.();if(changed)window.showProjectPage?.('clips',false);
};
window.setClipBusy=value=>{for(const button of $('clips').querySelectorAll('.clip-transcribe'))button.disabled=value};
window.showRenderedPreview=(pid,file)=>{
  $('video').pause();for(const v of $('clips').querySelectorAll('video'))v.pause();
  $('rendered-preview').hidden=false;$('rendered-player').src=`/media/${pid}/${file}`;
  $('rendered-player').play().catch(()=>{});$('rendered-preview').scrollIntoView({behavior:'smooth',block:'center'});
};
window.saveCurrentClip=async()=>{
  if(!current)throw Error('Open a project first');
  if(window.clipSaving)throw Error('A clip save is already in progress.');
  window.clipSaving=true;const savePid=current;$('save-clip').disabled=true;
  try{
  const pid=current,options=clipOptions();
  const result=await post(`/api/projects/${pid}/clips`,options);
  if(pid!==current)throw Error('Project changed while saving. Open the clip again to continue.');
  let unchanged=false;try{unchanged=JSON.stringify(clipOptions())===JSON.stringify(options)}catch{}
  selectedClipId=result.clip_id;window.clipDirty=!unchanged;clipProject=result.project;
  $('clip-state').textContent=unchanged?'Saved clip':'Unsaved clip settings';window.syncEditorWorkspace?.();$('clip-save-status').textContent=unchanged?'Clip settings saved locally.':'Earlier settings saved. Your newer changes are still unsaved.';renderClipCards();
  if(!unchanged)throw Error('Earlier settings saved. Save your newer changes before processing.');
  return {...options,clip_id:selectedClipId};
  }finally{window.clipSaving=false;if(current===savePid)$('save-clip').disabled=busy}
};
$('save-clip').onclick=async()=>{try{await window.saveCurrentClip()}catch(e){$('clip-save-status').textContent=e.message}};
$('new-clip').onclick=()=>{
  if(window.commitPendingWord&&!window.commitPendingWord())return;
  if(window.clipDirty&&!confirm('Discard unsaved clip settings?'))return;
  selectedClipId=null;applyClip({...projectClipDefaults(),start:0,end:Math.min(30,clipProject?.duration||30),title:'',headline:'',captions:$('layout').value!=='original',caption_style:'karaoke'});renderClipCards();
  window.showWebcamDetection?.(clipProject,null);window.openClipEditor?.();
};
for(const id of ['start','end','clip-title','headline','captions','caption-style','layout','focus-x','focus-y','fit-scale','speaker-points','speaker-hold','speaker-smooth',...['facecam','gameplay'].flatMap(p=>['x','y','width','height'].map(k=>p+'-'+k))])$(id).addEventListener('input',()=>{window.clipDirty=true;$('clip-state').textContent='Unsaved clip settings'});
window.addEventListener('beforeunload',e=>{if(window.clipDirty){e.preventDefault();e.returnValue=''}});

let clipFilterTimer=null;
$('clip-search').addEventListener('input',()=>{clearTimeout(clipFilterTimer);clipFilterTimer=setTimeout(()=>{clipLimit=12;if(clipProject)renderClipCards()},150)});
for(const id of ['clip-filter','clip-sort'])$(id).addEventListener('change',()=>{clipLimit=12;if(clipProject)renderClipCards()});
$('more-clips').onclick=()=>{clipLimit+=12;renderClipCards()};
