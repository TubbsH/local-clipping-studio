/* Independent local caption editor. Original words and timing are immutable. */
let wordProject=null, corrections={}, selectedWord=null, wordButtons=[];
let phraseCache=null,captionRevision=0;
window.invalidateCaptionPhrases=()=>{phraseCache=null};
window.captionDirty=false;
window.drawWords=(p,preserve=false)=>{
  $('word-panel').hidden=!p.id||p.source_ready===false;
  if(wordProject?.id!==p.id)$('caption-download-status').textContent='';
  // A job completion must not overwrite corrections the user is typing.
  if(wordProject?.id===p.id && window.captionDirty&&!preserve)return;
  wordProject=p;if(!preserve){corrections={...(p.word_edits||{})};window.captionDirty=false}selectedWord=null;phraseCache=null;
  $('words').replaceChildren();wordButtons=[];$('word-controls').hidden=!p.words?.length;
  $('word-help').textContent=p.words?.length?'Showing words in the selected clip. Caption preview follows playback.':'Select a clip and choose Transcribe clip. Only its audio will be transcribed.';
  $('caption-save-state').textContent='';$('word-text').value='';
  let previous=null;
  for(const word of (p.words||[]).filter(w=>w.end>+$('start').value&&w.start<+$('end').value)){
    if(previous && word.start-previous.end>.6){const gap=document.createElement('span');gap.className='pause';gap.textContent=`${(word.start-previous.end).toFixed(1)}s pause`;$('words').append(gap)}
    const b=document.createElement('button');b.className='word';b.textContent=corrections[word.id]??word.text;b.title=`${word.start.toFixed(2)}–${word.end.toFixed(2)}s`;
    b.classList.toggle('corrected',word.id in corrections);
    b.onclick=()=>{if(!window.commitPendingWord())return;selectedWord=word;for(const item of wordButtons)item.button.classList.toggle('selected',item.word.id===word.id);$('word-text').value=corrections[word.id]??word.text;$('video').currentTime=word.start;$('video').pause();updateWordPreview()};
    wordButtons.push({word,button:b});$('words').append(b);previous=word;
  }
  updateWordPreview();
};
window.focusClipWords=()=>{if(wordProject&&(!window.commitPendingWord||window.commitPendingWord()))window.drawWords(wordProject,true)};
for(const id of ['start','end'])$(id).addEventListener('change',()=>window.focusClipWords());
function updateCorrection(value){
  if(!selectedWord)return;
  value=value.trim();
  if(!value || value.length>80 || /[\\{}\r\n]/.test(value)){$('caption-save-state').textContent='Use 1–80 characters without braces, backslashes, or line breaks.';return false}
  if(value===selectedWord.text)delete corrections[selectedWord.id];else corrections[selectedWord.id]=value;
  const b=wordButtons.find(i=>i.word.id===selectedWord.id).button;b.textContent=value;b.classList.toggle('corrected',selectedWord.id in corrections);
  captionRevision++;phraseCache=null;window.captionDirty=true;$('caption-save-state').textContent='Unsaved caption corrections';updateWordPreview();return true;
}
$('apply-word').onclick=()=>updateCorrection($('word-text').value);
$('word-text').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();updateCorrection(e.target.value)}};
$('reset-word').onclick=()=>{if(selectedWord){$('word-text').value=selectedWord.text;updateCorrection(selectedWord.text)}};
window.commitPendingWord=()=>{
  if(!selectedWord||$('word-text').value.trim()===(corrections[selectedWord.id]??selectedWord.text))return true;
  return !!updateCorrection($('word-text').value);
};
$('word-text').addEventListener('input',()=>{if(selectedWord){captionRevision++;window.captionDirty=true;$('caption-save-state').textContent='Unapplied correction — Apply or Save captions to keep it.'}});
window.saveCaptionCorrections=async()=>{
  if(!wordProject||!current)throw Error('Open a project first.');
  if(window.captionSaving)throw Error('A caption save is already in progress.');
  if(!window.commitPendingWord())throw Error('Correct the selected word before saving.');
  const id=wordProject.id,revision=captionRevision,edits={...corrections};window.captionSaving=true;$('save-words').disabled=true;
  try{
    const p=await post(`/api/projects/${id}/words`,{edits});if(current!==id)return;
    if(revision!==captionRevision){wordProject=p;phraseCache=null;window.captionDirty=true;$('caption-save-state').textContent='Earlier corrections saved. Your newer changes are still unsaved.'}
    else{window.captionDirty=false;window.drawWords(p);$('caption-save-state').textContent='Captions saved locally'}
    window.drawClipProject?.(p);
    if(revision!==captionRevision)throw Error('Earlier corrections saved. Save your newer changes before processing.');
  }finally{window.captionSaving=false;if(current===id)$('save-words').disabled=busy}
};
$('save-words').onclick=async()=>{try{await window.saveCaptionCorrections()}catch(error){$('caption-save-state').textContent=error.message}};
function previewPhrases(){if(phraseCache===null)phraseCache=window.designPhrases?window.designPhrases(wordButtons.map(i=>i.word),corrections):[];return phraseCache}
function updateWordPreview(){
  const t=$('video').currentTime;
  for(const {word,button} of wordButtons)button.classList.toggle('speaking',t>=word.start&&t<word.end);
  const overlay=$('caption-preview');overlay.replaceChildren();if(!$('captions').checked)return;
  const phrase=previewPhrases().find(p=>t>=p[0].start&&t<p.at(-1).end);if(!phrase)return;
  for(const w of phrase){const span=document.createElement('span');if(w.line_break)overlay.append(document.createElement('br'));span.textContent=w.text+' ';if($('caption-style').value==='karaoke'&&t>=w.start&&t<w.end)span.className='active';overlay.append(span)}
}
$('video').addEventListener('timeupdate',updateWordPreview);
$('video').addEventListener('seeked',updateWordPreview);
$('captions').addEventListener('change',updateWordPreview);
$('caption-style').addEventListener('change',updateWordPreview);
window.addEventListener('beforeunload',e=>{if(window.captionDirty){e.preventDefault();e.returnValue=''}});
