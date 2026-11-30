const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const nodes=new Map(),events={};
function get(id){if(!nodes.has(id))nodes.set(id,{value:0,disabled:false,textContent:'',setAttribute(){},after(){},addEventListener(name,fn){events[name]=fn}});return nodes.get(id)}
const player=get('rendered-player');Object.assign(player,{duration:20,currentTime:0,volume:1,muted:false,paused:true,pause(){this.paused=true},play(){this.paused=false;return Promise.resolve()}});
vm.runInNewContext(fs.readFileSync('static/preview-player.js','utf8'),{$:get,document:{createElement:()=>({})}});
get('edited-volume').value='35';get('edited-volume').oninput();assert.equal(player.volume,.35);assert.equal(get('edited-volume-value').textContent,'35%');
get('edited-mute').onclick();assert.equal(player.muted,true);get('edited-mute').onclick();assert.equal(player.muted,false);
get('edited-seek').value='12.5';get('edited-seek').oninput();assert.equal(player.currentTime,12.5);
get('edited-seek').value='99';get('edited-seek').oninput();assert.equal(player.currentTime,20);
player.currentTime=5;events.timeupdate();assert.equal(get('edited-time').textContent,'0:05 / 0:20');
get('edited-play').onclick();assert.equal(player.paused,false);get('edited-play').onclick();assert.equal(player.paused,true);
player.duration=NaN;events.emptied();assert.equal(get('edited-seek').disabled,true);
console.log('Edited preview seek, volume, mute, transport, and unloaded state: passed');
