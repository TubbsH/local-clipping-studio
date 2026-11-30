(() => {
  const el=id=>document.getElementById(id),dialog=el('studio-dialog');
  let timer=null,preparing=false,latest=null;
  const label=name=>name[0].toUpperCase()+name.slice(1);
  function paint(data){
    latest=data;el('studio-version').textContent=`${data.version} · Preview`;
    el('studio-system').textContent=`${data.free_gb} GB free on the data drive · ${data.renderer_found?'Media renderer found':'Media renderer missing; reinstall the app'}`;
    preparing=['queued','running'].includes(data.download.status);
    const model=el('studio-model').value,cached=data.speech_models[model];
    el('studio-download').disabled=preparing;el('studio-model').disabled=preparing;
    el('studio-download').textContent=cached?'Verify speech model':'Prepare speech model';
    el('studio-model-progress').hidden=!preparing;
    el('studio-model-status').textContent=preparing||data.download.status==='error'?data.download.message:
      data.download.status==='done'&&data.download.model===model?data.download.message:
      cached?`${label(model)} model files are cached for offline captions.`:`${label(model)} needs a first-time download. Your video will stay local.`;
  }
  async function refresh(){
    clearTimeout(timer);
    try{paint(await api('/api/studio'));el('studio-error').textContent=''}catch(error){el('studio-error').textContent=error.message}
    if(dialog.open&&preparing)timer=setTimeout(refresh,1800);
  }
  async function open(){if(!dialog.open)dialog.showModal();await refresh()}
  el('studio-help').onclick=open;
  el('studio-close').onclick=()=>dialog.close();
  dialog.addEventListener('close',()=>clearTimeout(timer));
  el('studio-model').onchange=()=>{if(latest)paint(latest)};
  el('studio-start').onclick=async()=>{
    try{await post('/api/studio/welcome',{dismissed:true});dialog.close()}
    catch(error){el('studio-error').textContent=error.message}
  };
  el('studio-download').onclick=async()=>{
    el('studio-download').disabled=true;
    try{await post('/api/studio/models',{model:el('studio-model').value});await refresh()}
    catch(error){el('studio-error').textContent=error.message;el('studio-download').disabled=false}
  };
  el('studio-ai-check').onclick=async()=>{
    el('studio-ai-check').disabled=true;el('studio-ai-status').textContent='Checking local model…';
    try{const data=await post('/api/local-ai/check',{model:'gemma3:4b'});el('studio-ai-status').textContent=data.message}
    catch(error){el('studio-ai-status').textContent=error.message}
    finally{el('studio-ai-check').disabled=false}
  };
  document.addEventListener('keydown',event=>{if(event.key==='F1'){event.preventDefault();open()}});
  api('/api/studio').then(data=>{paint(data);if(!data.welcome_dismissed&&!document.querySelector('dialog[open]'))open()}).catch(()=>{});
})();
