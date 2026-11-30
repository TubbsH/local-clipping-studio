/* Accessible playback controls stay outside the video's native shadow controls. */
(()=>{
  const player=$('rendered-player'),panel=document.createElement('div');
  panel.className='edited-player-controls';
  panel.innerHTML='<div class="edited-player-transport"><button type="button" id="edited-play" class="secondary">Play</button><span id="edited-time">0:00 / 0:00</span></div><label for="edited-seek">Preview position</label><input id="edited-seek" type="range" min="0" max="0" value="0" step="0.1" disabled><div class="edited-player-volume"><button type="button" id="edited-mute" class="secondary" aria-pressed="false">Mute</button><label for="edited-volume">Preview volume</label><input id="edited-volume" type="range" min="0" max="100" value="100" step="1"><output id="edited-volume-value" for="edited-volume">100%</output></div>';
  player.after(panel);
  const clock=value=>{const seconds=Math.max(0,Math.floor(value||0));return `${Math.floor(seconds/60)}:${String(seconds%60).padStart(2,'0')}`};
  function sync(){
    const duration=Number.isFinite(player.duration)?player.duration:0;
    $('edited-seek').disabled=duration<=0;$('edited-seek').max=duration;$('edited-seek').value=player.currentTime||0;
    $('edited-seek').setAttribute('aria-valuetext',`${clock(player.currentTime)} of ${clock(duration)}`);
    $('edited-time').textContent=`${clock(player.currentTime)} / ${clock(duration)}`;
    $('edited-play').textContent=player.paused?'Play':'Pause';
    $('edited-volume').value=Math.round(player.volume*100);
    $('edited-volume-value').textContent=player.muted?'Muted':`${Math.round(player.volume*100)}%`;
    $('edited-mute').textContent=player.muted?'Unmute':'Mute';$('edited-mute').setAttribute('aria-pressed',String(player.muted));
  }
  $('edited-play').onclick=()=>{if(player.paused)player.play().catch(error=>{$('editor-preview-status').textContent=error.message});else player.pause()};
  $('edited-seek').oninput=()=>{if(Number.isFinite(player.duration))player.currentTime=Math.max(0,Math.min(player.duration,Number($('edited-seek').value)))};
  $('edited-volume').oninput=()=>{player.volume=Number($('edited-volume').value)/100;player.muted=false;sync()};
  $('edited-mute').onclick=()=>{player.muted=!player.muted;sync()};
  for(const name of ['loadedmetadata','durationchange','timeupdate','seeking','seeked','volumechange','play','pause','ended','emptied'])player.addEventListener(name,sync);
  sync();
})();
