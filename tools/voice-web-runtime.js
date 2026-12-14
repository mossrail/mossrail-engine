/* Oficina Web: synthetic dialogue instrument with scene-configured articulation. */
((root)=>{
'use strict';
function compile(host,{
 profile, glyph, drift, interval=.09, lead=.003, glide=.78, rest=.014,
 hold=.5, release=.003, minLevel=0, hidden=()=>false
}){
 if([profile,glyph,drift,hidden].some(f=>typeof f!=='function')||
    [interval,lead,glide,rest,hold,release,minLevel].some(n=>!Number.isFinite(n)||n<0))
   throw new TypeError('Invalid voice instrument');
 let ctx,master,muted=false,volume=1,next=-Infinity,closed=false,suspension;
 const active=new Set(),waves=new Map();
 const running=()=>!closed&&!suspension&&ctx?.state==='running';
 function level(value,immediate=false){
  if(!Number.isFinite(value))return;
  volume=Math.max(minLevel,Math.min(100,Math.round(value)))/100;
  apply(immediate);
 }
 function apply(immediate=false){
  if(!master||closed)return;
  const value=muted?0:volume;
  if(!immediate){
   try {
    const now=ctx.currentTime;
    master.gain.cancelScheduledValues(now);master.gain.setTargetAtTime(value,now,.009);return;
   }catch(_){}
  }
  master.gain.value=value;
 }
 function unlock(){
  const Type=host.AudioContext||host.webkitAudioContext;
  if(!Type||closed)return Promise.resolve(false);
  try{
   if(!ctx){
    ctx=new Type();master=ctx.createGain();apply(true);master.connect(ctx.destination);
   }
   if(running())return Promise.resolve(true);
   return Promise.resolve(ctx.resume()).then(()=>!closed&&ctx.state==='running',()=>false);
  }catch(_){return Promise.resolve(false);}
 }
 function say(speaker,char,index){
  if(!running()||muted||volume<=0||hidden()||typeof char!=='string'||!glyph(char)||ctx.currentTime<next)return false;
  let osc,env,filter;
  const cleanup=()=>{
   active.delete(osc);
   for(const n of [osc,env,filter]){try{n?.disconnect();}catch(_){}}
  };
  try{
   const tune=profile(speaker),{type,start,end,peak,tail,cutoff,rise,harmonics}=tune;
   const now=ctx.currentTime,at=now+lead,ratio=drift(char,index);
   osc=ctx.createOscillator();env=ctx.createGain();osc.type=type;
   if(harmonics?.length&&typeof ctx.createPeriodicWave==='function'&&typeof osc.setPeriodicWave==='function'){
    if(!waves.has(tune))waves.set(tune,ctx.createPeriodicWave(new Float32Array(harmonics.length+1),new Float32Array([0,...harmonics])));
    osc.setPeriodicWave(waves.get(tune));
   }
   osc.frequency.setValueAtTime(start*ratio,at);
   osc.frequency.exponentialRampToValueAtTime(end*ratio,at+tail*glide);
   env.gain.setValueAtTime(.0001,at);env.gain.linearRampToValueAtTime(peak,at+rise);
   env.gain.exponentialRampToValueAtTime(peak*hold,at+rise+rest);
   env.gain.exponentialRampToValueAtTime(.0001,at+tail);
   if(typeof ctx.createBiquadFilter==='function'){
    filter=ctx.createBiquadFilter();filter.type='lowpass';filter.frequency.value=cutoff;filter.Q.value=.42;
    osc.connect(filter);filter.connect(env);
   }else osc.connect(env);
   env.connect(master);osc.onended=cleanup;active.add(osc);
   osc.start(at);osc.stop(at+tail+release);next=now+interval;return true;
  }catch(_){cleanup();return false;}
 }
 function stop(){
  for(const voice of active){try{voice.stop();}catch(_){}}
 }
 function suspend(){
  stop();
  if(!running()||typeof ctx.suspend!=='function')return;
  try{
   const pending=Promise.resolve(ctx.suspend()).catch(()=>{});
   suspension=pending;pending.then(()=>{if(suspension===pending)suspension=null;});
  }catch(_){}
 }
 function close(){
  if(closed)return Promise.resolve();
  closed=true;stop();waves.clear();
  try{master?.disconnect();return Promise.resolve(ctx?.close?.()).catch(()=>{});}
  catch(_){return Promise.resolve();}
 }
 return Object.freeze({unlock,say,setVolume:level,mute:value=>{muted=Boolean(value);apply();},
  running,suspend,close,reset:()=>{next=-Infinity;}});
}
const api=Object.freeze({compile});
if(typeof module==='object'&&module.exports)module.exports=api;else root.OficinaVoice=api;
})(typeof window==='object'?window:globalThis);
