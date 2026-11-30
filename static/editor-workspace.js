/* Keep existing editing controls and handlers, but give them a focused workspace. */
(()=>{
  const make=(tag,className,html='')=>{const node=document.createElement(tag);node.className=className;node.innerHTML=html;return node};
  const editor=$('editor'),nav=editor.querySelector('.project-nav');
  const source=$('video').closest('.preview'),sourceNote=source.previousElementSibling.previousElementSibling;
  const discovery=$('discovery-heading').closest('.panel'),settings=$('clip-settings').closest('.panel');
  const exportSection=$('exports').closest('.export-section'),transcript=$('transcript').closest('details');
  const pages={clips:make('div','project-page'),edit:make('div','project-page'),exports:make('div','project-page')};
  for(const [key,page] of Object.entries(pages)){page.id=`page-${key}`;editor.append(page)}
  pages.clips.append(discovery,$('clip-gallery'));
  const manual=make('button','secondary','+ Create a clip manually');manual.type='button';manual.onclick=()=>$('new-clip').click();$('clip-gallery').append(manual);
  pages.exports.append(exportSection);
  let pageName='clips',resultAvailable=false,previewPending=false;
  nav.replaceChildren();nav.setAttribute('aria-label','Project views');
  const pageButtons={};
  for(const [key,label] of [['clips','Clips'],['edit','Edit clip'],['exports','Exports']]){
    const button=make('button','secondary',label);button.type='button';button.onclick=()=>window.showProjectPage(key);pageButtons[key]=button;nav.append(button);
  }
  window.showProjectPage=(name,scroll=true)=>{
    pageName=name;for(const [key,page] of Object.entries(pages)){page.hidden=key!==name;pageButtons[key].setAttribute('aria-current',key===name?'page':'false')}
    if(name!=='edit'){$('video').pause();$('rendered-player').pause()}
    if(scroll)pages[name].scrollIntoView({block:'start',behavior:'instant'});
  };
  const editHeader=make('div','edit-workspace-heading','<div><span class="eyebrow">MAKE THIS MOMENT YOURS</span><h2 id="editing-title">New clip</h2><p id="editing-range" class="muted"></p></div><button type="button" id="back-to-clips" class="secondary">← Back to clips</button>');
  pages.edit.append(editHeader);$('back-to-clips').onclick=()=>window.showProjectPage('clips');
  const grid=make('div','edit-workspace-grid'),preview=make('div','edit-preview-column'),controls=make('div','edit-controls-column');pages.edit.append(grid);grid.append(preview,controls);
  const previewSwitch=make('div','preview-switch','<button type="button" id="show-source" class="secondary" aria-pressed="true">Source video</button><button type="button" id="show-result" class="secondary" aria-pressed="false" disabled>Edited preview</button>');
  preview.append(previewSwitch,$('playback-notice'),source,$('rendered-preview'));
  sourceNote.textContent='Source video · use this player to choose your trim. Framing and captions appear in Edited preview.';preview.append(sourceNote);
  $('rendered-preview').querySelector('h2').textContent='Edited preview';
  $('rendered-preview').querySelector('p').textContent='Rendered framing and captions. Refresh the preview after making changes.';
  const previewActions=make('div','preview-actions','<button type="button" id="play-trim" class="secondary">▶ Play selected range</button><button type="button" id="preview-edited">Preview edited clip</button><p id="editor-preview-status" role="status"></p>');preview.append(previewActions);
  const switchPreview=result=>{
    const show=result&&resultAvailable;source.hidden=show;$('rendered-preview').hidden=!show;
    $('show-source').setAttribute('aria-pressed',String(!show));$('show-result').setAttribute('aria-pressed',String(show));
    if(show)$('video').pause();else $('rendered-player').pause();
  };
  $('show-source').onclick=()=>switchPreview(false);$('show-result').onclick=()=>switchPreview(true);
  const controlTabs=make('div','edit-control-tabs');controlTabs.setAttribute('role','tablist');controlTabs.setAttribute('aria-label','Clip settings');controls.append(controlTabs);
  const captionPane=make('div','caption-pane'),panes={trim:settings,framing:$('framing-panel'),captions:captionPane};
  for(const [key,pane] of Object.entries(panes)){
    pane.id=key==='trim'?'trim-pane':key==='captions'?'captions-pane':pane.id;pane.setAttribute('role','tabpanel');pane.setAttribute('aria-labelledby',`tab-${key}`);controls.append(pane);
    const tab=make('button','secondary',key==='trim'?'1 · Trim':key==='framing'?'2 · Framing':'3 · Captions');tab.type='button';tab.id=`tab-${key}`;tab.setAttribute('role','tab');tab.setAttribute('aria-controls',pane.id);
    tab.onclick=()=>selectTab(key);tab.onkeydown=event=>{if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;event.preventDefault();const keys=Object.keys(panes),i=keys.indexOf(key),next=event.key==='Home'?0:event.key==='End'?keys.length-1:(i+(event.key==='ArrowRight'?1:keys.length-1))%keys.length;selectTab(keys[next]);$(`tab-${keys[next]}`).focus()};controlTabs.append(tab);
  }
  function selectTab(key){for(const [name,pane] of Object.entries(panes)){pane.hidden=name!==key;const tab=$(`tab-${name}`);tab.setAttribute('aria-selected',String(name===key));tab.tabIndex=name===key?0:-1}}
  // Keep the everyday trim controls together; save/export stay below every tab.
  const actions=make('div','editor-save-actions');
  const downloadButton=make('button','export-download','Download MP4');downloadButton.id='download-export';downloadButton.type='button';
  actions.append($('save-clip'),$('export'),downloadButton,$('new-clip'),$('clip-save-status'));controls.append(actions);
  $('save-clip').textContent='Save changes';$('new-clip').textContent='New draft';$('export').textContent='Export MP4';
  // Download the newest finished export of the clip being edited.
  let exportWatch=null;
  const syncDownload=()=>{
    const file=window.latestExportFor(clipProject,selectedClipId),record=file&&clipProject.export_details?.[file];
    downloadButton.disabled=!file;
    downloadButton.title=file?`Exported ${new Date(record.created_at).toLocaleString()}. Export again after making changes.`:'Export this clip first, then download the finished MP4.';
    if(exportWatch&&exportWatch.pid===clipProject?.id&&(clipProject.exports||[]).length>exportWatch.count&&file){
      exportWatch=null;$('clip-save-status').textContent='Export finished. Click Download MP4 to save it.';
    }
  };
  downloadButton.onclick=()=>{const file=window.latestExportFor(clipProject,selectedClipId);if(file)window.downloadExport(clipProject.id,file)};
  settings.querySelector('h2').firstChild.textContent='Trim your clip ';
  const headlineHelp=$('headline').closest('label').nextElementSibling;if(headlineHelp?.tagName==='P')headlineHelp.remove();
  for(const paragraph of settings.querySelectorAll(':scope > p.muted'))if(!paragraph.classList.contains('shortcut-hint'))paragraph.remove();
  const captionBasics=make('div','caption-basics','<h2>Captions & headline</h2><p class="muted">Transcribe this range, then correct words and adjust their style.</p>');
  for(const id of ['captions','caption-style','headline'])captionBasics.append($(id).closest('label'));
  captionBasics.append($('transcribe-clip'));captionPane.append(captionBasics,$('caption-design'),$('word-panel'),transcript);
  // Group less frequently used typography and manual crop fields.
  const advancedType=make('details','editor-advanced','<summary>More caption styling</summary>');
  for(const id of ['caption-outline-color','caption-outline','caption-shadow','caption-width','caption-lines','caption-background','caption-background-color','caption-opacity'])advancedType.append($(id).closest('label'));
  $('caption-design').insertBefore(advancedType,$('design-sample'));
  for(const id of ['gameplay-controls','podcast-controls']){
    const container=$(id),advanced=make('details','editor-advanced',`<summary>${id==='gameplay-controls'?'Adjust webcam and gameplay regions manually':'Adjust camera movement manually'}</summary>`);
    const nodes=id==='gameplay-controls'?[...container.querySelectorAll('fieldset')]:[$('speaker-points').previousElementSibling,$('speaker-points'),$('camera-x').closest('label'),$('add-camera-point')];
    for(const node of nodes)if(node)advanced.append(node);container.append(advanced);
  }
  $('save-framing').textContent='Use framing for new clips';$('save-framing').title='Changes the project default. Save changes keeps framing on this clip.';
  const defaultDetails=make('details','editor-advanced','<summary>Project framing default</summary><p class="muted">Save changes below keeps this clip’s framing. This option sets the default for new clips.</p>');defaultDetails.append($('save-framing'));$('framing-panel').append(defaultDetails);
  const trim=make('div','trim-timeline','<div class="trim-overview" aria-hidden="true"><span id="trim-selection"></span></div><label for="trim-start-slider">Start <output id="trim-start-time"></output></label><input id="trim-start-slider" type="range" min="0" max="30" step="0.1" value="0"><label for="trim-end-slider">End <output id="trim-end-time"></output></label><input id="trim-end-slider" type="range" min="0" max="30" step="0.1" value="30"><div class="trim-playhead-actions"><button type="button" id="start-at-playhead" class="secondary">Set start at playhead</button><button type="button" id="end-at-playhead" class="secondary">Set end at playhead</button></div><p id="trim-feedback" role="status"></p>');
  $('clip-settings').insertBefore(trim,$('start').closest('label'));
  const fine=make('details','editor-advanced','<summary>Exact timestamps (seconds)</summary>');fine.append($('start').closest('label'),$('end').closest('label'));$('clip-settings').append(fine);
  // Format stays visible while trimming; its crop controls live in Framing.
  $('layout').closest('label').classList.add('format-choice');$('framing-panel').querySelector('h2').after($('layout').closest('label'));
  const clock=value=>{const n=Math.max(0,Number(value)||0);return `${Math.floor(n/60)}:${(n%60).toFixed(1).padStart(4,'0')}`};
  let previousProject=null;
  window.syncEditorWorkspace=()=>{
    const duration=clipProject?.duration||Number($('video').duration)||30,start=Number($('start').value),end=Number($('end').value);
    if(previousProject!==current){previousProject=current;resultAvailable=false;$('show-result').disabled=true;switchPreview(false)}
    $('editing-title').textContent=$('clip-title').value||'New clip';$('editing-range').textContent=`${clock(start)} – ${clock(end)} · ${Math.max(0,end-start).toFixed(1)} seconds`;
    for(const [key,value] of [['start',start],['end',end]]){$(`trim-${key}-slider`).max=duration;$(`trim-${key}-slider`).value=value;$(`trim-${key}-time`).textContent=clock(value)}
    const valid=Number.isFinite(start)&&Number.isFinite(end)&&start>=0&&end>start&&end<=duration+.05;
    $('trim-feedback').textContent=valid?'Drag the handles or use the player to set your start and end.':'Choose an end after the start, within the source video.';
    $('trim-feedback').classList.toggle('is-error',!valid);
    $('trim-selection').style.left=`${Math.max(0,Math.min(100,start/duration*100))}%`;$('trim-selection').style.width=`${Math.max(0,Math.min(100,(end-start)/duration*100))}%`;
    $('preview-edited').disabled=busy||previewPending;$('play-trim').disabled=busy;
    syncDownload();
  };
  window.openClipEditor=()=>{resultAvailable=false;$('show-result').disabled=true;switchPreview(false);selectTab('trim');window.syncEditorWorkspace();window.showProjectPage('edit')};
  function setTime(key,value){$(key).value=Math.round(value*10)/10;$(key).dispatchEvent(new Event('input',{bubbles:true}));switchPreview(false);$('video').currentTime=value;$('video').pause()}
  $('trim-start-slider').oninput=()=>setTime('start',Math.max(0,Math.min(Number($('trim-start-slider').value),Number($('end').value)-.1)));
  $('trim-end-slider').oninput=()=>setTime('end',Math.max(Number($('start').value)+.1,Number($('trim-end-slider').value)));
  $('start-at-playhead').onclick=()=>setTime('start',$('video').currentTime);
  $('end-at-playhead').onclick=()=>setTime('end',$('video').currentTime);
  $('play-trim').onclick=()=>{try{clipOptions();switchPreview(false);$('video').currentTime=Number($('start').value);$('video').play().catch(error=>{$('editor-preview-status').textContent=error.message})}catch(error){$('editor-preview-status').textContent=error.message}};
  $('preview-edited').onclick=async()=>{
    if(previewPending||busy)return;previewPending=true;
    try{
      $('preview-edited').disabled=true;$('editor-preview-status').textContent='Saving changes and preparing preview…';
      if(window.captionDirty)await window.saveCaptionCorrections();
      const options=await window.saveCurrentClip();window.pendingSpeakerClip=options.clip_id;
      window.previewRequestedFor=current;const result=await post(`/api/projects/${current}/preview-clip`,options);
      if(result.file){window.previewRequestedFor=null;window.pendingSpeakerClip=null;window.showRenderedPreview(current,result.file)}else{$('editor-preview-status').textContent='Rendering your edited clip…';await poll()}
    }catch(error){window.previewRequestedFor=null;$('editor-preview-status').textContent=error.message}finally{previewPending=false;$('preview-edited').disabled=busy}
  };
  window.showRenderedPreview=(pid,file)=>{if(pid!==current)return;for(const player of document.querySelectorAll('video'))player.pause();$('rendered-player').src=`/media/${pid}/${file}`;resultAvailable=true;$('show-result').disabled=false;switchPreview(true);window.showProjectPage('edit');$('rendered-player').play().catch(()=>{});$('editor-preview-status').textContent='Edited preview ready. Refresh after making changes.'};
  const oldBusy=window.setClipBusy;window.setClipBusy=value=>{oldBusy?.(value);$('preview-edited').disabled=value||previewPending;$('play-trim').disabled=value};
  window.editorJobStatus=job=>{if(pageName==='edit'&&job.operation&&job.status!=='idle')$('editor-preview-status').textContent=job.message};
  const exportClip=$('export').onclick;$('export').onclick=async()=>{if(window.captionDirty){try{await window.saveCaptionCorrections()}catch(error){$('clip-save-status').textContent=error.message;return}}exportWatch={pid:current,count:(clipProject?.exports||[]).length};await exportClip()};
  const saveClip=$('save-clip').onclick;$('save-clip').onclick=async()=>{if(window.captionDirty){try{await window.saveCaptionCorrections()}catch(error){$('clip-save-status').textContent=error.message;return}}await saveClip()};
  document.addEventListener('input',event=>{
    // Native media controls also emit input events. Only settings edits
    // should invalidate the rendered preview; seeking/volume must keep it visible.
    if(!event.target.matches('input,select,textarea')||!event.target.closest('.edit-controls-column'))return;
    window.syncEditorWorkspace();
    if(resultAvailable){$('editor-preview-status').textContent='Settings changed. Preview edited clip to see the updated result.';switchPreview(false)}
  });
  const originalDraw=window.drawClipProject;window.drawClipProject=p=>{originalDraw(p);window.syncEditorWorkspace()};
  selectTab('trim');window.showProjectPage('clips',false);
})();
