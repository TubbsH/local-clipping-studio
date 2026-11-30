const themeDefaults={font:'Arial',font_size:64,bold:true,color:'#ffffff',highlight:'#b8f461',outline_color:'#000000',outline:4,shadow:1,background:false,background_color:'#000000',background_opacity:65,max_width:900,lines:1,position:'bottom'};
const themeFields={font:'caption-font',font_size:'caption-size',bold:'caption-bold',color:'caption-color',highlight:'caption-highlight',outline_color:'caption-outline-color',outline:'caption-outline',shadow:'caption-shadow',background:'caption-background',background_color:'caption-background-color',background_opacity:'caption-opacity',max_width:'caption-width',lines:'caption-lines',position:'caption-position'};
let designVersion=0,designURL=null;
window.captionTheme=()=>Object.fromEntries(Object.entries(themeFields).map(([key,id])=>[key,typeof themeDefaults[key]==='boolean'?$(id).checked:typeof themeDefaults[key]==='number'?Number($(id).value):$(id).value]));
window.applyCaptionTheme=theme=>{
  const value={...themeDefaults,...theme};
  for(const [key,id] of Object.entries(themeFields)){if(typeof themeDefaults[key]==='boolean')$(id).checked=value[key];else $(id).value=value[key]}
  refreshCaptionDesign();
};
const measureCanvas=document.createElement('canvas'),measureContext=measureCanvas.getContext('2d');
window.designPhrases=(words,edits)=>{
  const theme=window.captionTheme();
  measureContext.font=`${theme.bold?'700':'400'} ${theme.font_size}px Studio${theme.font}`;
  const phrases=[];let group=[],lineText='',lines=1;
  for(const source of words){
    const word={...source,text:edits[source.id]??source.text};
    if(word.end<=word.start)continue;
    const candidate=(lineText+' '+word.text).trim(),overflow=group.length&&measureContext.measureText(candidate).width>theme.max_width;
    if(group.length&&(word.start-group.at(-1).end>.6||word.end-group[0].start>4||(overflow&&lines>=theme.lines))){phrases.push(group);group=[];lineText='';lines=1}
    else if(overflow){word.line_break=true;lineText='';lines++}
    lineText=(lineText+' '+word.text).trim();group.push(word);
    if(/[.!?]$/.test(word.text)){phrases.push(group);group=[];lineText='';lines=1}
  }
  if(group.length)phrases.push(group);return phrases;
};
function refreshCaptionDesign(){
  window.invalidateCaptionPhrases?.();
  designVersion++;$('design-image').hidden=true;
  const t=window.captionTheme(),overlay=$('caption-preview'),sample=$('design-sample');
  const scale=Math.max(.15,(window.captionStageWidth?.()||$('video').clientWidth||600)/1080);
  overlay.style.fontFamily=`Studio${t.font}`;overlay.style.fontSize=(t.font_size*scale)+'px';overlay.style.fontWeight=t.bold?'700':'400';overlay.style.color=t.color;
  overlay.style.webkitTextStroke=`${t.outline*scale}px ${t.outline_color}`;overlay.style.paintOrder='stroke fill';overlay.style.textShadow=t.shadow?`${t.shadow*scale}px ${t.shadow*scale}px 2px #000`:'none';
  overlay.style.top=t.position==='top'?'13%':t.position==='middle'?'50%':'auto';overlay.style.bottom=t.position==='bottom'?'20%':'auto';overlay.style.transform=t.position==='middle'?'translateY(-50%)':'none';
  overlay.style.left=((1080-t.max_width)/2160*100)+'%';overlay.style.right=overlay.style.left;
  overlay.style.background=t.background?t.background_color+Math.round(t.background_opacity*2.55).toString(16).padStart(2,'0'):'transparent';
  sample.style.fontFamily=`Studio${t.font}`;sample.style.fontWeight=t.bold?'700':'400';sample.style.fontSize=Math.min(56,t.font_size*.65)+'px';sample.style.color=t.color;sample.style.webkitTextStroke=`${t.outline*.5}px ${t.outline_color}`;sample.style.paintOrder='stroke fill';sample.querySelector('span').style.color=t.highlight;
  overlay.style.setProperty('--active-color',t.highlight);
  updateWordPreview();
  document.fonts.load(`${t.bold?'700':'400'} ${t.font_size}px Studio${t.font}`).then(()=>updateWordPreview());
}
for(const id of Object.values(themeFields))$(id).addEventListener('input',()=>{window.clipDirty=true;$('clip-state').textContent='Unsaved caption design';$('design-status').textContent='';refreshCaptionDesign()});
$('preview-captions').onclick=async()=>{
  const button=$('preview-captions'),pid=current,version=designVersion;button.disabled=true;
  try{
    if(!pid)throw Error('Open a project first');if(window.captionDirty)throw Error('Save caption corrections before rendering a preview.');
    const o=clipOptions();$('design-status').textContent='Rendering exact caption frame…';
    const response=await fetch(`/api/projects/${pid}/caption-preview`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...o,at:$('video').currentTime||0})});
    if(!response.ok){const e=await response.json();throw Error(typeof e.detail==='string'?e.detail:JSON.stringify(e.detail))}
    const blob=await response.blob();if(current!==pid||version!==designVersion)return;
    if(designURL)URL.revokeObjectURL(designURL);designURL=URL.createObjectURL(blob);$('design-image').src=designURL;$('design-image').hidden=false;$('design-status').textContent='Rendered with the export font, styling, and framing.';
  }catch(e){$('design-status').textContent=e.message}finally{button.disabled=false}
};
window.refreshCaptionDesign=refreshCaptionDesign;
window.addEventListener('resize',refreshCaptionDesign);
refreshCaptionDesign();

for(const id of ['start','end','headline','layout','captions','caption-style','focus-x','focus-y',...['facecam','gameplay'].flatMap(p=>['x','y','width','height'].map(k=>p+'-'+k))])$(id).addEventListener('input',()=>{designVersion++;$('design-image').hidden=true});
