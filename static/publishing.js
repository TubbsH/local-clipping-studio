let publishingState=null,publishingProject=null,publishingTimer=null;
window.publishingHeaders=()=>publishingState?{'X-Publish-Token':publishingState.csrf}:{};
function showPublishing(){$('social-panel').hidden=false;$('social-panel').scrollIntoView({behavior:'smooth',block:'start'})}
$('social-open').onclick=()=>{showPublishing();window.refreshPublishing()};
window.refreshPublishing=async()=>{
  clearTimeout(publishingTimer);
  try{
    publishingState=await api('/api/publishing');
    const accounts=publishingState.accounts;
    $('social-accounts').textContent=Object.entries(accounts).map(([p,a])=>`${p}: ${a.label}`).join(' · ')||'Setup required: no accounts connected. Your Instagram Personal account must be switched to professional for API publishing.';
    for(const p of ['tiktok','instagram']){
      $('social-'+p).disabled=!accounts[p];if(!accounts[p])$('social-'+p).checked=false;
      $('social-'+p+'-account').textContent=accounts[p]?'('+accounts[p].label+')':'(not connected)';
      $('disconnect-'+p).disabled=!accounts[p];
    }
    $('social-auto').disabled=$('social-publish').disabled=!Object.keys(accounts).length;
    $('social-history').replaceChildren();
    for(const job of [...publishingState.jobs].reverse()){
      const row=document.createElement('p');row.textContent=`${job.platform} → ${job.account} · ${job.state}: ${job.message}${job.remote_id?' · Platform reference '+job.remote_id:''}`;$('social-history').append(row);
    }
    if(publishingState.jobs.some(j=>['queued','uploading','processing'].includes(j.state)))publishingTimer=setTimeout(window.refreshPublishing,3000);
  }catch(e){$('social-connect-status').textContent=e.message}
};
$('social-connect').onsubmit=async e=>{
  e.preventDefault();e.submitter.disabled=true;
  try{await post('/api/publishing/connect',{platform:$('social-platform').value,token:$('social-token').value,account_id:$('social-ig-id').value.trim(),version:$('social-version').value.trim()});$('social-token').value='';$('social-connect-status').textContent='Connection verified and saved with Windows encryption.';await window.refreshPublishing()}
  catch(error){$('social-connect-status').textContent=error.message}finally{e.submitter.disabled=false}
};
for(const platform of ['tiktok','instagram'])$('disconnect-'+platform).onclick=async()=>{
  try{await api('/api/publishing/accounts/'+platform,{method:'DELETE',headers:window.publishingHeaders()});await window.refreshPublishing()}catch(e){$('social-connect-status').textContent=e.message}
};
$('social-creator').onclick=async()=>{
  try{const info=await post('/api/publishing/creator',{});$('social-privacy').replaceChildren();const empty=document.createElement('option');empty.value='';empty.textContent='Choose visibility';$('social-privacy').append(empty);
    for(const value of info.privacy_level_options){const o=document.createElement('option');o.value=value;o.textContent=value;$('social-privacy').append(o)}
    $('social-creator-info').textContent=`Posting to ${info.creator_nickname} (@${info.creator_username}) · maximum ${info.max_video_post_duration_sec}s. Unaudited apps are restricted to private posts.`;
    for(const [id,key] of [['comments','comment_disabled'],['duet','duet_disabled'],['stitch','stitch_disabled']]){$('social-'+id).disabled=!!info[key];if(info[key])$('social-'+id).checked=false}
  }catch(e){$('social-creator-info').textContent=e.message}
};
function publicationPlan(){
  if(!$('social-consent').checked)throw Error('Approve the upload to the displayed destination accounts first.');
  const destinations=[];
  if($('social-tiktok').checked){const mode=$('social-mode').value,privacy=$('social-privacy').value;if(mode==='direct'&&!privacy)throw Error('Load TikTok creator settings and choose visibility.');destinations.push({platform:'tiktok',mode,privacy:privacy||null,allow_comments:$('social-comments').checked,allow_duet:$('social-duet').checked,allow_stitch:$('social-stitch').checked,branded:$('social-branded').checked,own_brand:$('social-own-brand').checked,ai_generated:$('social-ai').checked})}
  if($('social-instagram').checked)destinations.push({platform:'instagram'});
  if(!destinations.length)throw Error('Select at least one connected account.');
  return {caption:$('social-caption').value,destinations,consent:true};
}
window.exportPublication=()=>{
  if(!$('social-auto').checked)return null;
  const plan=publicationPlan();
  if(plan.destinations.some(d=>d.platform==='tiktok'&&d.mode==='direct'))throw Error('For automatic TikTok uploads choose Inbox draft. Direct Post requires reviewing a finished MP4.');
  return plan;
};
window.drawPublishingProject=p=>{
  publishingProject=p;const selected=$('social-file').value;$('social-file').replaceChildren();
  const empty=document.createElement('option');empty.value='';empty.textContent='Choose a finished MP4 export';$('social-file').append(empty);
  for(const file of [...p.exports].reverse()){const o=document.createElement('option');o.value=file;o.textContent=p.export_details?.[file]?.settings.title||file;$('social-file').append(o)}
  if(p.exports.includes(selected))$('social-file').value=selected;
};
function selectPublicationVideo(){
  const file=$('social-file').value;$('social-video').pause();$('social-video').hidden=!file;
  if(file&&publishingProject){$('social-video').src=`/media/${publishingProject.id}/${file}`;$('social-caption').value=publishingProject.export_details?.[file]?.settings.title||''}else $('social-video').removeAttribute('src');
  $('social-consent').checked=false;
}
$('social-file').onchange=selectPublicationVideo;
window.preparePublication=(pid,file,title)=>{if(pid!==current)return;showPublishing();$('social-file').value=file;selectPublicationVideo();$('social-caption').value=title;window.refreshPublishing()};
$('social-publish').onclick=async()=>{
  const button=$('social-publish');button.disabled=true;
  try{const plan=publicationPlan(),file=$('social-file').value;if(!file||!current)throw Error('Choose a finished MP4 export first.');
    await post(`/api/projects/${current}/publish/${file}`,plan);$('social-status').textContent='Approved upload queued. See upload history for the confirmed platform result.';$('social-consent').checked=false;await window.refreshPublishing();
  }catch(e){$('social-status').textContent=e.message}finally{button.disabled=!publishingState||!Object.keys(publishingState.accounts).length}
};
window.refreshPublishing();
