(() => {
  let pending=null,suggestion=null;
  window.showWebcamDetection=(p,cid)=>{
    suggestion=null;$('use-webcam-suggestion').hidden=true;
    const report=p?.webcam_detection?.[cid];
    $('webcam-status').textContent=report?`Last scan: ${report.message}`:'Detect an inset webcam in this selected clip and place it above gameplay. Local analysis only; uncertain results keep your framing unchanged.';
    if(report&&!report.detected&&report.candidate){suggestion={pid:p.id,cid,report};$('use-webcam-suggestion').hidden=false}
  };
  function previewAt(start){try{$('video').pause();$('video').currentTime=start}catch{}$('preview-framing').click()}
  $('detect-webcam').onclick=async()=>{
    if(pending)return;
    const button=$('detect-webcam');button.disabled=true;
    try{
      if(window.captionDirty)throw Error('Save caption corrections before detecting the webcam.');
      const pid=current,options=await window.saveCurrentClip();
      pending={pid,cid:options.clip_id,revision:editRevision};suggestion=null;$('use-webcam-suggestion').hidden=true;
      await post(`/api/projects/${pid}/detect-webcam`,options);
      $('webcam-status').textContent='Inspecting nine frames inside this clip. Existing framing stays in place until a webcam is confidently detected…';
      if(pid===current)poll();
    }catch(error){pending=null;$('webcam-status').textContent=error.message}
    finally{button.disabled=busy}
  };
  window.finishWebcamDetection=p=>{
    if(!pending||pending.pid!==p.id||busy)return;
    const job=pending;pending=null;
    if(p.job?.status==='error'){$('webcam-status').textContent=p.job.message;return}
    const report=p.webcam_detection?.[job.cid];
    if(!report){$('webcam-status').textContent=p.job?.message||'Webcam detection did not complete. Your previous framing is preserved.';return}
    if(window.currentClipId()!==job.cid||editRevision!==job.revision||window.clipDirty){
      $('webcam-status').textContent='Detection finished for the saved clip. Your newer edits were kept; reopen that clip to review the saved result.';return;
    }
    $('webcam-status').textContent=report.message;
    if(report.detected){
      applyClip(p.clip_edits[job.cid]);previewAt(report.start);
    }else if(report.candidate){suggestion={pid:p.id,cid:job.cid,report};$('use-webcam-suggestion').hidden=false}
  };
  $('use-webcam-suggestion').onclick=()=>{
    try{
      if(!suggestion||current!==suggestion.pid||window.currentClipId()!==suggestion.cid)throw Error('Select the scanned clip and run webcam detection again.');
      const report=suggestion.report;
      if(Math.abs(Number($('start').value)-report.start)>.01||Math.abs(Number($('end').value)-report.end)>.01)throw Error('The trim changed. Detect the webcam again for this range.');
      window.applyFraming({...framingOptions(),layout:'gameplay',...report.candidate});
      window.clipDirty=true;$('clip-state').textContent='Unsaved suggested webcam framing';
      $('webcam-status').textContent='Suggested split applied. Review the preview, adjust regions if needed, and Save clip to keep it.';
      previewAt(report.start);
    }catch(error){$('webcam-status').textContent=error.message}
  };
})();
