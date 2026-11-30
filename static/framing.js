let framingProject=null, framingURL=null, previewVersion=0;
function cameraPoints(){
  const points=$('speaker-points').value.split('\n').filter(line=>line.trim()).map(line=>{
    const values=line.trim().split(/[\s,]+/).map(Number);
    if(values.length!==2||values.some(v=>!Number.isFinite(v))||values[0]<0||values[1]<0||values[1]>100)throw Error('Camera points need source seconds and a horizontal percentage, e.g. 120, 25');
    return {at:values[0],x:values[1]/100};
  });
  if(points.some((p,i)=>i&&p.at<=points[i-1].at))throw Error('Camera points must have unique times in increasing order.');
  return points;
}
function framingOptions(){
  const region=prefix=>Object.fromEntries(['x','y','width','height'].map(key=>[key,Number($(prefix+'-'+key).value)/100]));
  return {layout:$('layout').value,focus_x:Number($('focus-x').value)/100,focus_y:Number($('focus-y').value)/100,fit_scale:Number($('fit-scale').value)/100,facecam:region('facecam'),gameplay:region('gameplay'),speaker_shots:cameraPoints(),speaker_hold:Number($('speaker-hold').value),speaker_smooth:Number($('speaker-smooth').value)};
}
function validateFraming(){
  const o=framingOptions();
  for(const r of [o.facecam,o.gameplay])if(Object.values(r).some(v=>!Number.isFinite(v)||v<0||v>1)||r.width<.02||r.height<.02||r.x+r.width>1.000001||r.y+r.height>1.000001)throw Error('Each source region must fit inside the video. Left + width and top + height must be at most 100%.');
  return o;
}
function framingChanged(){
  previewVersion++;$('framing-image').hidden=true;$('preview-note').hidden=true;
  $('fill-controls').hidden=!['vertical','fill','fit'].includes($('layout').value);
  $('fit-controls').hidden=$('layout').value!=='fit';$('fit-scale-value').value=$('fit-scale').value+'%';
  $('gameplay-controls').hidden=$('layout').value!=='gameplay';
  $('podcast-controls').hidden=$('layout').value!=='podcast';
  $('focus-x-value').value=$('focus-x').value+'%';$('focus-y-value').value=$('focus-y').value+'%';
  $('framing-status').textContent='';
}
window.framingOptions=framingOptions;
window.drawFraming=p=>{
  if(framingProject===p.id)return;
  framingProject=p.id;
  const o=p.framing||{layout:'vertical',focus_x:.5,focus_y:.5,facecam:{x:0,y:0,width:.25,height:.3},gameplay:{x:0,y:0,width:1,height:1}};
  window.applyFraming(o);
};
window.applyFraming=o=>{
  $('layout').value=o.layout==='fill'?'vertical':o.layout;
  $('focus-x').value=o.focus_x*100;$('focus-y').value=o.focus_y*100;$('fit-scale').value=Math.round((o.fit_scale??1)*100);
  $('speaker-points').value=(o.speaker_shots||[]).map(s=>`${s.at}, ${Math.round(s.x*10000)/100}`).join('\n');
  $('speaker-hold').value=o.speaker_hold??2;$('speaker-smooth').value=o.speaker_smooth??.35;
  for(const prefix of ['facecam','gameplay'])for(const key of ['x','y','width','height'])$(prefix+'-'+key).value=o[prefix][key]*100;
  if(o.layout==='original')$('captions').checked=false;
  framingChanged();
};
for(const id of ['layout','focus-x','focus-y','fit-scale','speaker-points','speaker-hold','speaker-smooth',...['facecam','gameplay'].flatMap(p=>['x','y','width','height'].map(k=>p+'-'+k))])$(id).addEventListener('input',framingChanged);
$('camera-x').oninput=()=>{$('camera-x-value').value=$('camera-x').value+'%'};
$('add-camera-point').onclick=()=>{try{
  const points=cameraPoints(),at=Math.round($('video').currentTime*100)/100;
  const filtered=points.filter(p=>Math.abs(p.at-at)>.02);filtered.push({at,x:+$('camera-x').value/100});filtered.sort((a,b)=>a.at-b.at);
  $('speaker-points').value=filtered.map(p=>`${p.at}, ${Math.round(p.x*10000)/100}`).join('\n');
  $('speaker-points').dispatchEvent(new Event('input',{bubbles:true}));
}catch(e){$('speaker-status').textContent=e.message}};
$('track-speakers').onclick=async()=>{try{
  if(window.captionDirty)throw Error('Save caption corrections first.');
  const options=await window.saveCurrentClip();window.pendingSpeakerClip=options.clip_id;
  await post(`/api/projects/${current}/track-speakers`,options);
  $('speaker-status').textContent='Tracking visible mouth movement during speech in this clip…';poll();
}catch(e){window.pendingSpeakerClip=null;$('speaker-status').textContent=e.message}};
$('save-framing').onclick=async()=>{try{if(!current)throw Error('Open a project first');await post(`/api/projects/${current}/framing`,validateFraming());$('framing-status').textContent='Framing saved locally for this project.'}catch(e){$('framing-status').textContent=e.message}};
$('preview-framing').onclick=async()=>{
  const button=$('preview-framing');button.disabled=true;
  const pid=current,version=previewVersion;
  try{
    if(!pid)throw Error('Open a project first');
    const time=$('video').currentTime||0;
    $('framing-status').textContent='Rendering preview…';
    const response=await fetch(`/api/projects/${pid}/preview`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...validateFraming(),start:time,end:time+1,captions:false})});
    if(!response.ok){const e=await response.json();throw Error(typeof e.detail==='string'?e.detail:JSON.stringify(e.detail))}
    const blob=await response.blob();
    if(pid!==current||version!==previewVersion)return;
    if(framingURL)URL.revokeObjectURL(framingURL);
    framingURL=URL.createObjectURL(blob);$('framing-image').src=framingURL;$('framing-image').hidden=false;$('preview-note').hidden=false;
    $('framing-status').textContent=`Preview at ${time.toFixed(2)}s. ${$('layout').value==='podcast'?'Camera position follows the saved timeline.':'Framing stays fixed throughout the clip.'}`;
  }catch(e){$('framing-status').textContent=e.message}finally{button.disabled=false}
};
