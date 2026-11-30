/* Studio editor: live 9:16 preview, zoomed trim timeline, autosave and one-click export.
   Builds on the existing controls (ids, handlers and save logic are unchanged). */
(()=>{
  const make=(tag,cls,html='')=>{const n=document.createElement(tag);if(cls)n.className=cls;n.innerHTML=html;return n};
  const video=$('video'),page=$('page-edit');
  const previewColumn=document.querySelector('.edit-preview-column'),controls=document.querySelector('.edit-controls-column');
  const sourceBox=video.closest('.preview');
  const num=id=>Number($(id).value);
  const clock=v=>{const n=Math.max(0,Number(v)||0);return `${Math.floor(n/60)}:${(n%60).toFixed(1).padStart(4,'0')}`};
  const fire=(el,...types)=>{for(const type of types)el.dispatchEvent(new Event(type,{bubbles:true}))};

  /* ---------- Live preview stage ---------- */
  const stage=make('div','live-stage');stage.id='live-stage';
  const canvas=make('canvas','live-canvas');canvas.setAttribute('aria-label','Live clip preview');const ctx=canvas.getContext('2d');
  const headline=make('div','live-headline');headline.id='live-headline';
  stage.append(canvas,$('caption-preview'),headline);
  sourceBox.before(stage);sourceBox.classList.add('source-decoder');
  window.captionStageWidth=()=>stage.clientWidth;
  // The rendered-preview switch hides the source box; hide the live stage with it.
  new MutationObserver(()=>{stage.hidden=sourceBox.hidden;transport.hidden=sourceBox.hidden}).observe(sourceBox,{attributes:true,attributeFilter:['hidden']});

  const transport=make('div','live-transport',
    '<button type="button" id="live-play" class="secondary" aria-label="Play clip">Play</button>'+
    '<span id="live-time" aria-live="off">0:00.0 / 0:00.0</span>'+
    '<button type="button" id="live-mute" class="secondary" aria-pressed="false">Mute</button>'+
    '<label class="live-view"><input type="checkbox" id="live-source-view"> Show full source</label>');
  stage.after(transport);
  const hint=make('p','live-hint');hint.id='live-hint';transport.after(hint);

  /* ---------- Trim timeline ---------- */
  const trim=make('div','trim-studio',
    '<div class="trim-head"><strong>Trim</strong><span id="trim-length"></span><span class="muted trim-keys">Drag the handles · I / O set start or end · Space plays</span></div>'+
    '<div class="tl" id="tl"><canvas id="tl-wave"></canvas><div class="tl-shade" id="tl-shade-left"></div><div class="tl-shade" id="tl-shade-right"></div>'+
    '<div class="tl-sel" id="tl-sel"><span class="tl-handle" id="tl-start" role="slider" tabindex="0" aria-label="Clip start"></span><span class="tl-handle" id="tl-end" role="slider" tabindex="0" aria-label="Clip end"></span></div>'+
    '<div class="tl-playhead" id="tl-playhead"></div></div>'+
    '<div class="tl-ruler"><span id="tl-left"></span><span id="tl-mid" class="muted">Click to jump · drag the middle to move the clip</span><span id="tl-right"></span></div>'+
    '<div class="trim-buttons"><button type="button" class="secondary" id="tl-set-start">Start here (I)</button><button type="button" class="secondary" id="tl-set-end">End here (O)</button></div>');
  hint.after(trim);
  const exact=$('start').closest('details');if(exact){exact.querySelector('summary').textContent='Type exact times';trim.append(exact)}

  /* ---------- Right column: one scrolling page, no tabs ---------- */
  const tabs=controls.querySelector('.edit-control-tabs');if(tabs)tabs.hidden=true;
  const trimPane=$('trim-pane');
  const details=make('section','studio-section');details.innerHTML='<h2>Clip</h2>';
  details.append($('clip-title').closest('label'));
  controls.insertBefore(details,controls.firstChild.nextSibling);
  trimPane.classList.add('studio-retired');
  const framing=$('framing-panel'),captionsPane=$('captions-pane');
  for(const pane of [framing,captionsPane]){pane.classList.add('studio-section');pane.removeAttribute('role')}
  // The old tab code toggles these; keep both sections visible and the old trim pane hidden.
  const keepLayout=()=>{if(framing.hidden)framing.hidden=false;if(captionsPane.hidden)captionsPane.hidden=false;if(!trimPane.hidden)trimPane.hidden=true};
  new MutationObserver(keepLayout).observe(controls,{subtree:true,attributes:true,attributeFilter:['hidden']});
  keepLayout();
  framing.querySelector('h2').textContent='Format';
  const formatHelp=framing.querySelector(':scope > p.muted');if(formatHelp)formatHelp.remove();
  // Format chips mirror the existing select.
  const chips=make('div','format-chips');chips.setAttribute('role','radiogroup');chips.setAttribute('aria-label','Format');
  const chipLabels={vertical:['Fill','Crop to fill the frame'],fit:['Fit + blur','Whole picture, blurred bars'],gameplay:['Facecam + game','Webcam on top, gameplay below'],podcast:['Podcast','Follows the speaker'],original:['Original','Keep the source shape']};
  for(const option of $('layout').options){
    const [label,sub]=chipLabels[option.value]||[option.textContent,''];
    const chip=make('button','format-chip',`<strong>${label}</strong><small>${sub}</small>`);chip.type='button';chip.dataset.value=option.value;chip.setAttribute('role','radio');
    chip.onclick=()=>{$('layout').value=option.value;fire($('layout'),'input','change');syncChips()};chips.append(chip);
  }
  const layoutLabel=$('layout').closest('label');layoutLabel.after(chips);layoutLabel.hidden=true;
  function syncChips(){for(const chip of chips.children){const on=chip.dataset.value===$('layout').value;chip.classList.toggle('active',on);chip.setAttribute('aria-checked',String(on))}}
  // Live preview replaces the one-frame render buttons.
  for(const id of ['preview-framing','framing-image','preview-note','preview-captions','design-image'])if($(id))$(id).classList.add('studio-retired');
  $('focus-x').closest('#fill-controls')?.insertAdjacentHTML('afterbegin','<p class="muted">Tip: drag the preview picture to reposition it.</p>');

  // Captions section
  const captionBasics=captionsPane.querySelector('.caption-basics');
  if(captionBasics){captionBasics.querySelector('h2').textContent='Captions';const p=captionBasics.querySelector('p.muted');if(p)p.textContent='Captions appear live in the preview. Click a word below to fix it.'}
  $('captions').closest('label').lastChild.textContent=' Show captions';
  const designNote=$('caption-design').querySelector(':scope > p.muted');if(designNote)designNote.textContent='Style changes show live in the preview and save automatically.';
  $('transcribe-clip').textContent='Generate captions for this clip';
  const headlineLabel=$('headline').closest('label');details.append(headlineLabel);
  headlineLabel.insertAdjacentHTML('beforeend','<small class="muted">Big title over the first 5 seconds. Optional.</small>');

  /* ---------- Actions: autosave + one export button ---------- */
  for(const id of ['save-clip','download-export','new-clip','play-trim'])if($(id))$(id).classList.add('studio-retired');
  $('export').textContent='Export & download';
  const saveState=make('span','autosave-state');saveState.id='autosave-state';saveState.setAttribute('role','status');
  $('export').before(saveState);
  // Compact preview column: optional render button joins the player row; status reuses the hint line.
  $('preview-edited').textContent='Render exact';$('preview-edited').title='Render this clip with the real export engine (a few seconds)';$('preview-edited').classList.add('secondary');
  transport.append($('preview-edited'));
  const actionsRow=$('editor-preview-status').closest('.preview-actions');hint.after($('editor-preview-status'));if(actionsRow)actionsRow.classList.add('studio-retired');
  const sw=$('show-source'),sr=$('show-result'),switchRow=sw?.closest('.preview-switch');
  if(sw)sw.textContent='Live preview';if(sr)sr.textContent='Rendered preview';
  // Only offer the Live/Rendered switch once a rendered preview exists.
  if(switchRow&&sr){const syncSwitch=()=>{switchRow.hidden=sr.disabled};new MutationObserver(syncSwitch).observe(sr,{attributes:true,attributeFilter:['disabled']});syncSwitch()}
  for(const note of previewColumn.querySelectorAll(':scope > p:not(.live-hint):not([id])'))note.classList.add('studio-retired');

  /* ---------- Drawing ---------- */
  let sourceView=false,needsDraw=true,lastLayout=null;
  const layout=()=>$('layout').value;
  function framingNow(){try{return window.framingOptions()}catch{return null}}
  function sizeStage(){
    const vw=video.videoWidth||16,vh=video.videoHeight||9,wide=layout()==='original'||sourceView;
    stage.classList.toggle('is-wide',wide);stage.style.aspectRatio=wide?`${vw} / ${vh}`:'9 / 16';
    const r=stage.getBoundingClientRect(),dpr=Math.min(2,window.devicePixelRatio||1);
    const w=Math.max(2,Math.round(r.width*dpr)),h=Math.max(2,Math.round(r.height*dpr));
    if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;window.refreshCaptionDesign?.()}
  }
  function cover(sx,sy,sw,sh,dx,dy,dw,dh,fx=.5,fy=.5){
    if(sw<=0||sh<=0)return;const scale=Math.max(dw/sw,dh/sh),cw=dw/scale,ch=dh/scale;
    ctx.drawImage(video,sx+(sw-cw)*fx,sy+(sh-ch)*fy,cw,ch,dx,dy,dw,dh);
  }
  // Fit + blur: picture fitted inside fit_scale x the frame, placed by focus (mirrors framing.py).
  function fitRect(o,W,H){
    const iw=video.videoWidth||16,ih=video.videoHeight||9,s=Math.min(W/iw,H/ih)*(o.fit_scale||1),w=iw*s,h=ih*s;
    return {x:(W-w)*o.focus_x,y:(H-h)*o.focus_y,w,h};
  }
  const corners=r=>[[r.x,r.y],[r.x+r.w,r.y],[r.x,r.y+r.h],[r.x+r.w,r.y+r.h]];
  function cameraX(o,t){ // mirrors framing.camera_expression (shots use source seconds)
    let previous=o.focus_x,x=o.focus_x;
    for(const s of [...(o.speaker_shots||[])].sort((a,b)=>a.at-b.at)){
      if(t<s.at)break;const k=o.speaker_smooth>0?Math.min(1,Math.max(0,(t-s.at)/o.speaker_smooth)):1;
      x=previous+(s.x-previous)*k;previous=s.x;
    }
    return x;
  }
  function draw(){
    sizeStage();const W=canvas.width,H=canvas.height,iw=video.videoWidth,ih=video.videoHeight;
    ctx.fillStyle='#000';ctx.fillRect(0,0,W,H);
    if(!iw||!ih||video.readyState<2)return;
    const o=framingNow()||{layout:layout(),focus_x:.5,focus_y:.5};
    if(sourceView||o.layout==='original'){
      ctx.drawImage(video,0,0,W,H);
      if(sourceView&&o.layout!=='original')drawCropGuides(o,W,H,iw,ih);
      return;
    }
    if(o.layout==='vertical'||o.layout==='fill')cover(0,0,iw,ih,0,0,W,H,o.focus_x,o.focus_y);
    else if(o.layout==='podcast'){
      const scale=Math.max(W/iw,H/ih),vw=W/scale,vh=H/scale,center=cameraX(o,video.currentTime);
      ctx.drawImage(video,Math.min(Math.max(iw*center-vw/2,0),iw-vw),(ih-vh)*o.focus_y,vw,vh,0,0,W,H);
    }else if(o.layout==='fit'){
      ctx.save();ctx.filter=`blur(${Math.max(2,W/45)}px)`;cover(0,0,iw,ih,-W*.05,-H*.05,W*1.1,H*1.1);ctx.restore();
      const r=fitRect(o,W,H);ctx.drawImage(video,r.x,r.y,r.w,r.h);
      if(video.paused){ // resize affordance: dashed outline + corner handles
        const k=W/stage.clientWidth;ctx.save();ctx.setLineDash([6*k,4*k]);ctx.lineWidth=1.5*k;ctx.strokeStyle='rgba(255,255,255,.85)';ctx.strokeRect(r.x,r.y,r.w,r.h);ctx.setLineDash([]);
        ctx.fillStyle='#b8f461';const h=10*k;for(const [cx,cy] of corners(r))ctx.fillRect(cx-h/2,cy-h/2,h,h);ctx.restore();
      }
    }else if(o.layout==='gameplay'){
      const top=Math.floor(H/6)*2,f=o.facecam,g=o.gameplay;
      cover(iw*f.x,ih*f.y,iw*f.width,ih*f.height,0,0,W,top);
      cover(iw*g.x,ih*g.y,iw*g.width,ih*g.height,0,top,W,H-top);
    }
  }
  function drawCropGuides(o,W,H,iw,ih){
    const sx=W/iw,sy=H/ih;ctx.lineWidth=Math.max(2,W/300);
    const box=(x,y,w,h,color,label)=>{ctx.strokeStyle=color;ctx.strokeRect(x*sx,y*sy,w*sx,h*sy);ctx.fillStyle=color;ctx.font=`${Math.max(12,W/40)}px sans-serif`;ctx.fillText(label,x*sx+6,y*sy+Math.max(16,W/32))};
    if(o.layout==='gameplay'){box(iw*o.facecam.x,ih*o.facecam.y,iw*o.facecam.width,ih*o.facecam.height,'#b8f461','Facecam');box(iw*o.gameplay.x,ih*o.gameplay.y,iw*o.gameplay.width,ih*o.gameplay.height,'#61c7f4','Gameplay');return}
    if(o.layout==='fit')return;
    const cw=Math.min(iw,ih*9/16),ch=Math.min(ih,iw*16/9),center=o.layout==='podcast'?cameraX(o,video.currentTime):o.focus_x;
    const x=o.layout==='podcast'?Math.min(Math.max(iw*center-cw/2,0),iw-cw):(iw-cw)*o.focus_x,y=(ih-ch)*o.focus_y;
    ctx.fillStyle='rgba(0,0,0,.55)';ctx.fillRect(0,0,x*sx,H);ctx.fillRect((x+cw)*sx,0,W-(x+cw)*sx,H);
    box(x,y,cw,ch,'#b8f461','9:16 frame');
  }
  function drawHeadline(){
    const text=$('headline').value.trim(),t=video.currentTime-num('start');
    const show=text&&layout()!=='original'&&!sourceView&&t>=0&&t<Math.min(5,num('end')-num('start'));
    headline.hidden=!show;if(!show)return;
    if(headline.textContent!==text)headline.textContent=text;
    const scale=stage.clientWidth/1080;headline.style.fontSize=`${70*scale}px`;headline.style.webkitTextStroke=`${4*scale}px #000`;
  }
  function tick(){
    if(!page.hidden&&!stage.hidden&&document.visibilityState==='visible'){
      const end=num('end');
      if(!video.paused&&video.currentTime>=end-.03){video.pause();video.currentTime=end}
      if(needsDraw||!video.paused){draw();needsDraw=false}
      drawHeadline();renderPlayhead();
      $('live-time').textContent=`${clock(Math.max(0,video.currentTime-num('start')))} / ${clock(Math.max(0,end-num('start')))}`;
      $('caption-preview').hidden=sourceView||layout()==='original';
      if(layout()!==lastLayout){lastLayout=layout();syncChips();syncCaptionButton();needsDraw=true} // e.g. webcam detection switched it
    }
    requestAnimationFrame(tick);
  }
  const redraw=()=>{needsDraw=true};
  for(const name of ['loadeddata','seeked','resize','play','pause'])video.addEventListener(name,redraw);
  video.addEventListener('seeking',redraw);
  window.addEventListener('resize',()=>{redraw();renderTimeline()});
  controls.addEventListener('input',redraw);controls.addEventListener('change',redraw);
  video.addEventListener('play',()=>{$('live-play').textContent='Pause'});video.addEventListener('pause',()=>{$('live-play').textContent='Play'});

  // Drag the picture to reposition (fill layout).
  let pan=null;
  // In the framed view you drag the picture; in "Show full source" you drag the 9:16 box itself.
  // Fit + blur: drag to move the sharp picture, drag a corner (or scroll) to resize it.
  const setFocus=(fx,fy)=>{$('focus-x').value=Math.round(Math.min(1,Math.max(0,fx))*100);$('focus-y').value=Math.round(Math.min(1,Math.max(0,fy))*100);fire($('focus-x'),'input');fire($('focus-y'),'input')};
  const fitNow=()=>({focus_x:num('focus-x')/100,focus_y:num('focus-y')/100,fit_scale:num('fit-scale')/100});
  function setFitScale(scale,center){ // resize about the picture's center
    const W=stage.clientWidth,H=stage.clientHeight,s=Math.min(3,Math.max(.4,scale));
    $('fit-scale').value=Math.round(s*100);fire($('fit-scale'),'input');
    const r=fitRect({...fitNow(),fit_scale:s},W,H),spareX=W-r.w,spareY=H-r.h;
    setFocus(Math.abs(spareX)>1?(center.x-r.w/2)/spareX:.5,Math.abs(spareY)>1?(center.y-r.h/2)/spareY:.5);
  }
  canvas.addEventListener('pointerdown',e=>{
    if(!video.videoWidth||!['vertical','fit'].includes(layout())||(sourceView&&layout()!=='vertical'))return;
    const b=canvas.getBoundingClientRect(),px=e.clientX-b.left,py=e.clientY-b.top;
    pan={x:e.clientX,y:e.clientY,fx:num('focus-x')/100,fy:num('focus-y')/100};
    if(layout()==='fit'&&!sourceView){
      const r=fitRect(fitNow(),b.width,b.height);pan.rect=r;
      pan.resize=corners(r).some(([cx,cy])=>Math.abs(px-cx)<14&&Math.abs(py-cy)<14);
      pan.center={x:r.x+r.w/2,y:r.y+r.h/2};pan.scale=num('fit-scale')/100;
    }
    canvas.setPointerCapture(e.pointerId);canvas.classList.add('panning');
  });
  canvas.addEventListener('pointermove',e=>{
    if(!pan){ // cursor hint over fit corners
      if(layout()==='fit'&&!sourceView){const b=canvas.getBoundingClientRect(),r=fitRect(fitNow(),b.width,b.height),px=e.clientX-b.left,py=e.clientY-b.top;
        canvas.style.cursor=corners(r).some(([cx,cy])=>Math.abs(px-cx)<14&&Math.abs(py-cy)<14)?'nwse-resize':'grab'}else canvas.style.cursor='';
      return;
    }
    const W=stage.clientWidth,H=stage.clientHeight,iw=video.videoWidth,ih=video.videoHeight;
    if(layout()==='fit'&&pan.rect){
      if(pan.resize){ // distance from center sets the new size
        const b=canvas.getBoundingClientRect(),px=e.clientX-b.left,py=e.clientY-b.top;
        const ratio=Math.max(Math.abs(px-pan.center.x)/(pan.rect.w/2),Math.abs(py-pan.center.y)/(pan.rect.h/2));
        setFitScale(pan.scale*Math.max(.05,ratio),pan.center);
      }else{
        const spareX=W-pan.rect.w,spareY=H-pan.rect.h;
        setFocus(Math.abs(spareX)>1?pan.fx+(e.clientX-pan.x)/spareX:pan.fx,Math.abs(spareY)>1?pan.fy+(e.clientY-pan.y)/spareY:pan.fy);
      }
      return;
    }
    let fx,fy;
    if(sourceView){ // box moves with the pointer
      const spareX=W*(1-Math.min(iw,ih*9/16)/iw),spareY=H*(1-Math.min(ih,iw*16/9)/ih);
      fx=spareX>1?pan.fx+(e.clientX-pan.x)/spareX:pan.fx;fy=spareY>1?pan.fy+(e.clientY-pan.y)/spareY:pan.fy;
    }else{ // picture moves with the pointer, so the crop moves the other way
      const scale=Math.max(W/iw,H/ih),spareX=iw*scale-W,spareY=ih*scale-H;
      fx=spareX>1?pan.fx-(e.clientX-pan.x)/spareX:pan.fx;fy=spareY>1?pan.fy-(e.clientY-pan.y)/spareY:pan.fy;
    }
    $('focus-x').value=Math.round(Math.min(1,Math.max(0,fx))*100);$('focus-y').value=Math.round(Math.min(1,Math.max(0,fy))*100);
    fire($('focus-x'),'input');fire($('focus-y'),'input');
  });
  const endPan=()=>{if(pan){pan=null;canvas.classList.remove('panning');fire($('focus-x'),'change')}};
  canvas.addEventListener('pointerup',endPan);canvas.addEventListener('pointercancel',endPan);
  canvas.addEventListener('wheel',e=>{ // scroll over the preview to resize the Fit picture
    if(layout()!=='fit'||sourceView)return;e.preventDefault();
    const b=canvas.getBoundingClientRect(),r=fitRect(fitNow(),b.width,b.height);
    setFitScale(num('fit-scale')/100*Math.exp(-e.deltaY*.0015),{x:r.x+r.w/2,y:r.y+r.h/2});lastInput=Date.now();
  },{passive:false});
  $('fit-scale').addEventListener('input',redraw);
  canvas.addEventListener('click',()=>{if(!pan&&!['vertical','fit'].includes(layout()))togglePlay()}); // draggable layouts: no click-to-play

  /* ---------- Playback ---------- */
  function togglePlay(){
    const s=num('start'),e=num('end');
    if(video.paused){if(video.currentTime<s-.05||video.currentTime>=e-.05)video.currentTime=s;video.play().catch(err=>{$('editor-preview-status').textContent=err.message})}
    else video.pause();
  }
  $('live-play').onclick=togglePlay;
  $('live-mute').onclick=()=>{video.muted=!video.muted;$('live-mute').textContent=video.muted?'Unmute':'Mute';$('live-mute').setAttribute('aria-pressed',String(video.muted))};
  $('live-source-view').onchange=()=>{sourceView=$('live-source-view').checked;redraw();syncCaptionButton();window.refreshCaptionDesign?.()};

  /* ---------- Timeline ---------- */
  const tl=$('tl');let view={a:0,b:30},drag=null,wave={key:'',peaks:null},waveTimer=null;
  const duration=()=>clipProject?.duration||(Number.isFinite(video.duration)?video.duration:0)||num('end');
  const pct=t=>((t-view.a)/Math.max(.01,view.b-view.a))*100;
  const timeAt=x=>{const r=tl.getBoundingClientRect();return view.a+Math.min(1,Math.max(0,(x-r.left)/r.width))*(view.b-view.a)};
  function computeView(){
    const s=num('start'),e=num('end'),d=duration()||e,len=Math.max(1,e-s),pad=Math.max(4,len*.6);
    view={a:Math.max(0,s-pad),b:Math.min(d,e+pad)};if(view.b-view.a<2)view.b=view.a+2;
    renderTimeline();clearTimeout(waveTimer);waveTimer=setTimeout(loadWave,120);
  }
  function renderTimeline(){
    const s=num('start'),e=num('end'),l=Math.max(0,pct(s)),r=Math.min(100,pct(e));
    $('tl-sel').style.left=`${l}%`;$('tl-sel').style.width=`${Math.max(0,r-l)}%`;
    $('tl-shade-left').style.width=`${l}%`;$('tl-shade-right').style.left=`${r}%`;$('tl-shade-right').style.width=`${100-r}%`;
    $('tl-left').textContent=clock(view.a);$('tl-right').textContent=clock(view.b);
    $('trim-length').textContent=`${clock(s)} – ${clock(e)} · ${Math.max(0,e-s).toFixed(1)}s`;
    $('tl-start').setAttribute('aria-valuetext',clock(s));$('tl-end').setAttribute('aria-valuetext',clock(e));
    drawWave();renderPlayhead();
  }
  function renderPlayhead(){$('tl-playhead').style.left=`${Math.min(100,Math.max(0,pct(video.currentTime)))}%`}
  async function loadWave(){
    const pid=current;if(!pid||page.hidden)return;
    const key=`${pid}:${view.a.toFixed(2)}:${view.b.toFixed(2)}`;if(wave.key===key)return;
    try{const r=await fetch(`/api/projects/${pid}/waveform?start=${view.a.toFixed(2)}&end=${view.b.toFixed(2)}&points=500`);if(!r.ok)return;const data=await r.json();if(pid!==current)return;wave={key,peaks:data.peaks,a:data.start,b:data.end};drawWave()}catch{}
  }
  function drawWave(){
    const c=$('tl-wave'),r=tl.getBoundingClientRect(),dpr=Math.min(2,window.devicePixelRatio||1);
    c.width=Math.max(2,Math.round(r.width*dpr));c.height=Math.max(2,Math.round(r.height*dpr));
    const g=c.getContext('2d');g.clearRect(0,0,c.width,c.height);if(!wave.peaks)return;
    g.fillStyle=getComputedStyle(tl).getPropertyValue('--wave').trim()||'#8a9a8f';
    const n=wave.peaks.length,mid=c.height/2;
    for(let i=0;i<n;i++){const t=wave.a+(i+.5)/n*(wave.b-wave.a),x=pct(t)/100*c.width;if(x<0||x>c.width)continue;const h=Math.max(1,wave.peaks[i]*(c.height*.9));g.fillRect(x,mid-h/2,Math.max(1,c.width/n*.7),h)}
  }
  function wordEdges(edge){return (clipProject?.words||[]).filter(w=>w.end>view.a&&w.start<view.b).map(w=>edge==='start'?w.start:w.end+.12)}
  function snap(t,edge,alt){
    if(alt)return t;const r=tl.getBoundingClientRect(),limit=8/r.width*(view.b-view.a);let best=t,gap=limit;
    for(const c of wordEdges(edge)){const d=Math.abs(c-t);if(d<gap){gap=d;best=c}}return best;
  }
  function setRange(s,e,commit){
    if(stage.hidden&&$('show-source'))$('show-source').click(); // trimming needs the live view, not a stale render
    const round=v=>Math.round(v*100)/100;$('start').value=round(s);$('end').value=round(e);
    fire($('start'),'input');fire($('end'),'input');if(commit){fire($('start'),'change');fire($('end'),'change')}
    renderTimeline();
  }
  tl.addEventListener('pointerdown',e=>{
    const t=timeAt(e.clientX),s=num('start'),en=num('end');tl.setPointerCapture(e.pointerId);
    if(e.target.id==='tl-start')drag={edge:'start'};else if(e.target.id==='tl-end')drag={edge:'end'};
    else if(e.target.id==='tl-sel')drag={edge:'move',offset:t-s,len:en-s};
    else{drag={edge:'seek'};video.pause();video.currentTime=t}
    tl.classList.add('dragging');
  });
  tl.addEventListener('pointermove',e=>{
    if(!drag)return;const t=timeAt(e.clientX),s=num('start'),en=num('end'),d=duration();video.pause();
    if(drag.edge==='start'){const v=Math.min(Math.max(0,snap(t,'start',e.altKey)),en-.5);setRange(v,en);video.currentTime=v}
    else if(drag.edge==='end'){const v=Math.max(Math.min(d,snap(t,'end',e.altKey)),s+.5);setRange(s,v);video.currentTime=Math.max(s,v-.05)}
    else if(drag.edge==='move'){const v=Math.min(Math.max(0,t-drag.offset),Math.max(0,d-drag.len));setRange(v,v+drag.len);video.currentTime=v}
    else video.currentTime=t;
  });
  const endDrag=()=>{if(!drag)return;const changed=drag.edge!=='seek';drag=null;tl.classList.remove('dragging');if(changed){setRange(num('start'),num('end'),true);computeView()}};
  tl.addEventListener('pointerup',endDrag);tl.addEventListener('pointercancel',endDrag);
  for(const [id,edge] of [['tl-start','start'],['tl-end','end']])$(id).addEventListener('keydown',e=>{
    if(!['ArrowLeft','ArrowRight'].includes(e.key))return;e.preventDefault();const step=(e.shiftKey?1:.1)*(e.key==='ArrowLeft'?-1:1),s=num('start'),en=num('end');
    if(edge==='start'){const v=Math.min(Math.max(0,s+step),en-.5);setRange(v,en,true);video.currentTime=v}else{const v=Math.max(Math.min(duration(),en+step),s+.5);setRange(s,v,true);video.currentTime=v}
  });
  function setEdge(edge){const t=video.currentTime,s=num('start'),e=num('end');
    if(edge==='start'){if(t>=e-.5){hint.textContent='Start must be before the end. Move the playhead earlier.';return}setRange(t,e,true)}
    else{if(t<=s+.5){hint.textContent='End must be after the start. Move the playhead later.';return}setRange(s,t,true)}
    computeView();
  }
  $('tl-set-start').onclick=()=>setEdge('start');$('tl-set-end').onclick=()=>setEdge('end');
  for(const id of ['start','end'])$(id).addEventListener('change',computeView);
  document.addEventListener('keydown',e=>{
    if(page.hidden||e.ctrlKey||e.metaKey||e.altKey||e.target.closest('input,textarea,select,[contenteditable]'))return;
    if(e.code==='Space'&&!e.target.closest('button')){e.preventDefault();togglePlay()}
    else if(e.key==='i'||e.key==='I'){e.preventDefault();setEdge('start')}
    else if(e.key==='o'||e.key==='O'){e.preventDefault();setEdge('end')}
  });

  /* ---------- Captions: offer generation only when needed ---------- */
  function syncCaptionButton(){
    const s=num('start'),e=num('end'),has=(clipProject?.words||[]).some(w=>w.end>s&&w.start<e);
    $('transcribe-clip').hidden=!$('captions').checked||has||layout()==='original';
    hint.textContent=layout()==='fit'&&!sourceView?'Drag the picture to move it. Drag a corner or scroll to resize.':layout()!=='vertical'?'':sourceView?'Drag the green box to choose what stays in frame.':'Drag the picture to reposition it.';hint.hidden=!hint.textContent;
  }
  $('captions').addEventListener('change',syncCaptionButton);

  /* ---------- Saving: one at a time, never during a job ---------- */
  // Every save goes through one queue so autosave, Export and clip switching can't collide
  // ("A clip save is already in progress").
  let queue=Promise.resolve();
  const serial=fn=>(...args)=>{const run=queue.then(()=>fn(...args));queue=run.catch(()=>{});return run};
  window.saveCurrentClip=serial(window.saveCurrentClip);
  window.saveCaptionCorrections=serial(window.saveCaptionCorrections);
  const setSave=text=>{saveState.textContent=text};
  const typingWord=()=>document.activeElement?.id==='word-text';
  const isDirty=()=>window.clipDirty||(window.captionDirty&&!typingWord());
  // The server refuses clip saves while a render/export job runs; wait for it instead of failing.
  async function saveNow(){
    if(!current||!isDirty())return true;
    if(busy){setSave('Changes will save when processing finishes…');return false}
    setSave('Saving…');
    try{
      if(window.captionDirty&&!typingWord())await window.saveCaptionCorrections();
      if(window.clipDirty)await window.saveCurrentClip();
      setSave(isDirty()?'Saving…':'All changes saved');return !isDirty();
    }catch(err){
      if(/newer changes|newer settings/i.test(err.message))return false; // edited mid-save; the next tick saves again
      setSave(err.message);return false;
    }
  }
  let lastInput=0,saving=false;
  const touched=e=>{if(e.target.closest?.('#page-edit'))lastInput=Date.now()};
  document.addEventListener('input',touched,true);document.addEventListener('pointerup',touched,true);
  setInterval(async()=>{
    if(saving||page.hidden||drag||pan||Date.now()-lastInput<700)return;
    if(!isDirty()){if(/^Saving|^Changes will save/.test(saveState.textContent))setSave('All changes saved');return}
    saving=true;try{await saveNow()}finally{saving=false}
  },400);
  // Save before leaving the clip (switching clips/projects) instead of asking to discard edits.
  window.flushAutosave=async()=>{while(saving)await new Promise(r=>setTimeout(r,50));return saveNow()};

  /* ---------- Export & download in one step ---------- */
  let pendingDownload=null;
  $('export').onclick=async()=>{
    const pid=current;if(!pid)return;
    $('export').disabled=true;
    try{
      if(busy)throw Error('Wait for the current processing to finish, then export.');
      setSave('Saving…');
      if(window.captionDirty)await window.saveCaptionCorrections();
      const options=await window.saveCurrentClip();
      options.publication=window.exportPublication?.()||null;
      if(options.layout==='podcast'&&!options.speaker_shots?.length)window.pendingSpeakerClip=options.clip_id;
      pendingDownload={pid,count:(clipProject?.exports||[]).length};
      await post(`/api/projects/${pid}/export`,options);
      if(options.publication&&$('social-auto'))$('social-auto').checked=false;
      setSave('Exporting…');poll();
    }catch(err){pendingDownload=null;setSave('Export failed: '+err.message)}
    finally{$('export').disabled=false}
  };
  const jobStatus=window.editorJobStatus;
  window.editorJobStatus=job=>{jobStatus?.(job);if(pendingDownload&&job.operation==='export'){if(job.status==='error'){pendingDownload=null;setSave('Export failed: '+job.message)}else if(job.status==='running'||job.status==='queued')setSave(job.message||'Exporting…')}};

  /* ---------- Hooks into the existing editor ---------- */
  const sync=window.syncEditorWorkspace;
  window.syncEditorWorkspace=()=>{sync?.();syncChips();renderTimeline();syncCaptionButton();redraw()};
  const open=window.openClipEditor;
  window.openClipEditor=()=>{open?.();video.pause();video.currentTime=num('start');computeView();setSave(window.clipDirty?'':'All changes saved');window.refreshCaptionDesign?.();redraw()};
  const draw0=window.drawClipProject;
  window.drawClipProject=p=>{
    draw0(p);
    if(pendingDownload&&pendingDownload.pid===p.id&&(p.exports||[]).length>pendingDownload.count){
      const file=window.latestExportFor(p,selectedClipId)||p.exports.at(-1);pendingDownload=null;
      if(file){window.downloadExport(p.id,file);setSave('Exported. Download started — also listed under Exports.');$('clip-save-status').textContent=''}
    }
  };
  video.addEventListener('loadedmetadata',()=>{computeView();redraw()});
  syncChips();requestAnimationFrame(tick);
})();
