/* Oficina Web audio: synchronized layered mixer. Assets and mix policy come from the game. */
(function(root){
'use strict';
function compile(root,config){
 const {tracks,mixFor,steadyEnergy,beat:BEAT,loopBeats,fade:LAYER_FADE,backgroundGain:BACKGROUND_GAIN}=config;
 if(!Array.isArray(tracks)||!tracks.length||tracks.length>16||!(BEAT>0)||!(loopBeats>0)||!(LAYER_FADE>0)||
    !(BACKGROUND_GAIN>=0&&BACKGROUND_GAIN<=1)||typeof mixFor!=='function'||typeof steadyEnergy!=='function')
   throw new Error('Invalid Oficina audio configuration');
 const LOOP=loopBeats*BEAT;
  // Do not wait a full 3.2-second bar after a pivotal hit, but change at a piano beat.
  function nextBeat(now,origin){
    return origin+Math.max(0,Math.ceil((now+.025-origin)/BEAT-1e-8))*BEAT;
  }
  function create(volume){
    const Ctx=root.AudioContext||root.webkitAudioContext;
    const level=Math.max(0,Math.min(1,(Number(volume)||0)/100));
    let ctx,master,parts=[],buffering,stage=0,vitality,loopOrigin=0,dialogue=false,duckUntil=0,closed=false;
    function layerTargets(){
      const weights=mixFor(stage,vitality).map((weight,i)=>parts[i]?weight:0);
      const sum=weights.reduce((a,b)=>a+b,0);
      const first=parts.findIndex(Boolean);
      return sum?steadyEnergy(weights):weights.map((_,i)=>Number(first===i));
    }
    function setLayers(initial=false){
      if(!parts.length||closed)return;
      const now=ctx.currentTime,at=initial?now:nextBeat(now,loopOrigin);
      layerTargets().forEach((value,i)=>{
        const part=parts[i];if(!part)return;
        const {gain:g,move}=part;
        if(initial){g.gain.value=value;part.move={from:value,to:value,at};return;}
        const present=now<=move.at?move.from:move.to+(move.from-move.to)*Math.exp(-(now-move.at)/LAYER_FADE);
        // Hold the sounding mix, not the old target, when another result supersedes it.
        g.gain.cancelScheduledValues(now);
        g.gain.setValueAtTime(present,now);
        g.gain.setTargetAtTime(value,at,LAYER_FADE);
        part.move={from:present,to:value,at};
      });
    }
    const applyMaster=(fade=.34)=>{
      if(!master||closed)return;
      const now=ctx.currentTime,amount=root.document.hidden?0:level*BACKGROUND_GAIN*(dialogue?.16:1);
      master.gain.cancelScheduledValues(now);
      if(duckUntil>now&&!dialogue){
        master.gain.setTargetAtTime(amount*.52,now,.020);
        master.gain.setTargetAtTime(amount,duckUntil,.12);
      }else master.gain.setTargetAtTime(amount,now,fade);
    };
    const cached=async(file)=>{
      if(/^data:audio\/[a-z0-9.+-]+;base64,/i.test(file)){
        const data=root.atob(file.slice(file.indexOf(',')+1));
        return ctx.decodeAudioData(Uint8Array.from(data,c=>c.charCodeAt(0)).buffer);
      }
      const response=await root.fetch(file);
      if(!response.ok)throw new Error('Audio layer unavailable');
      const bytes=await response.arrayBuffer();
      return ctx.decodeAudioData(bytes);
    };
    function unlock(){
      if(!level||!Ctx||closed)return Promise.resolve(false);
      try{
        if(!ctx){
          ctx=new Ctx();
          master=ctx.createGain();master.gain.value=0;master.connect(ctx.destination);
        }
        const activate=ctx.state==='running'?Promise.resolve():ctx.resume();
        if(!buffering){
          buffering=Promise.allSettled(tracks.map(cached)).then(results=>{
            if(closed)return false;
            if(results.every(item=>item.status!=='fulfilled')){buffering=null;return false;}
            const at=loopOrigin=ctx.currentTime+.045;
            parts=results.map(item=>{
              if(item.status!=='fulfilled')return null;
              const source=ctx.createBufferSource(),gain=ctx.createGain();
              gain.gain.value=0;source.buffer=item.value;source.loop=true;
              source.loopEnd=Math.min(LOOP,source.buffer.duration);
              source.connect(gain);gain.connect(master);source.start(at);
              return {source,gain};
            });
            setLayers(true);applyMaster(.24);
            return true;
          }).catch(()=>{buffering=null;return false;});
        }
        return Promise.resolve(activate).then(()=>buffering,()=>false);
      }catch(_){return Promise.resolve(false);}
    }
    function setStage(value,life){if(stage!==value||vitality!==life){stage=value;vitality=life;setLayers();}}
    function setDialogue(value){if(dialogue!==Boolean(value)){dialogue=Boolean(value);applyMaster(value?.13:.28);}}
    function attack(ms){
      if(!ctx)return;
      const seconds=Math.min(1.8,Math.max(.12,(Number(ms)||0)/1000));
      duckUntil=Math.max(duckUntil,ctx.currentTime+seconds);applyMaster(.12);
    }
    function hit(){if(!ctx)return;duckUntil=Math.max(duckUntil,ctx.currentTime+.17);applyMaster();}
    root.document.addEventListener('visibilitychange',()=>{
      applyMaster(.12);
      if(ctx?.state==='suspended'&&!root.document.hidden&&!closed)ctx.resume().catch(()=>{});
    });
    root.addEventListener('pagehide',e=>{
      if(!ctx)return;
      if(e.persisted){ctx.suspend().catch(()=>{});return;}
      closed=true;parts.forEach(p=>{try{p?.source.stop();}catch(_){}});
      ctx.close().catch(()=>{});
    });
    root.addEventListener('pageshow',e=>{if(e.persisted&&ctx&&!closed)ctx.resume().then(()=>applyMaster(.12)).catch(()=>{});});
    return {unlock,setStage,setDialogue,attack,hit};
  }
return Object.freeze({create,nextBeat,BACKGROUND_GAIN,BEAT,LOOP});
}
function cuesEngine(config){
 const {score,materials,phases,trim,lengths,levels,brightNoise}=config;
 if(!phases.length||phases.some(key=>!(lengths[key]>0)||!(levels[key]>0)))throw new Error('Invalid Oficina cue phases');
 function parse(phrase){
  return Object.freeze(phrase.split(' ').map(token=>{
   const m=/^([a-z])(\d+)>(\d+)\/(\d+)(?:@(\d+))?$/.exec(token);
   if(!m||!materials[m[1]])throw new Error('Invalid attack score: '+token);
   return Object.freeze({instrument:m[1],from:+m[2],to:+m[3],duration:+m[4],offset:+(m[5]||0)});
  }));
 }
 const cues=Object.freeze(Object.fromEntries(Object.entries(score).map(([id,[title,...notes]])=>[
  id,Object.freeze({title,...Object.fromEntries(phases.map((phase,i)=>[phase,parse(notes[i])]))})
 ])));
 const EPS=.0001;
 function create(ctx,destination){
  if(!ctx||!destination)return {play:()=>false};
  let noiseBuffer;
  function noise(){
   if(noiseBuffer)return noiseBuffer;
   const n=Math.ceil(ctx.sampleRate*.915),buf=ctx.createBuffer(1,n,ctx.sampleRate),x=buf.getChannelData(0);
   let key=7013933;
   for(let i=0;i<x.length;i++){
    key=(Math.imul(key,1664525)+1013904223)>>>0;
    x[i]=key/2147483648-1;
   }
   return noiseBuffer=buf;
  }
  function env(g,at,d,peak,attack){
   g.setValueAtTime(EPS,at);
   g.exponentialRampToValueAtTime(peak,at+attack);
   g.exponentialRampToValueAtTime(Math.max(EPS*2,peak*.39),at+attack+(d-attack)*.29);
   g.exponentialRampToValueAtTime(EPS,at+d);
  }
  function connect(source,gain,filter){
   if(filter){source.connect(filter);filter.connect(gain);}
   else source.connect(gain);
   gain.connect(destination);
   source.onended=()=>{source.disconnect();filter?.disconnect();gain.disconnect();};
  }
  function sound(note,phase,time,phaseLength,index,trimmed){
   const {instrument,from,to,duration,offset}=note;
   const [wave,rings,pass,mult,nRatio,transient]=materials[instrument];
   const at=time+offset/1000*phaseLength,d=duration/1000*phaseLength;
   const strength=(levels[phase]*(phase===phases.at(-1)?trimmed:1))*(index===0?1:index===1?.71:.54);
   const attack=Math.min(.45*d,transient/1000*phaseLength);
   for(const [i,[ratio,weight]] of rings.entries()){
    const o=ctx.createOscillator(),g=ctx.createGain(),decay=d*(i===0?1:i===1?.69:.57);
    o.type=i===0?wave:'sine';
    o.frequency.setValueAtTime(from*ratio,at);
    o.frequency.exponentialRampToValueAtTime(to*ratio,at+decay*.88);
    env(g.gain,at,decay,Math.max(.003,strength*weight),Math.min(decay*.40,attack));
    connect(o,g);o.start(at);o.stop(at+decay+.006);
   }
   const s=ctx.createBufferSource(),f=ctx.createBiquadFilter(),g=ctx.createGain();
   s.buffer=noise();f.type=pass;f.Q.value=pass==='bandpass'?1.31:.70;
   const limit=x=>Math.max(220,Math.min(6300,x*mult));
   f.frequency.setValueAtTime(limit(from),at);
   f.frequency.exponentialRampToValueAtTime(limit(to),at+d*.86);
   const busVolume=strength*nRatio*(brightNoise.includes(instrument)?1.02:.72);
   env(g.gain,at,d,Math.max(.005,busVolume),attack);
   connect(s,g,f);s.start(at,((from+index*257)%593)/1000,d+.006);
  }
  function play(id,phase,when){
   const notes=Object.hasOwn(cues,id)?cues[id][phase]:null;
   if(!phases.includes(phase)||!notes||ctx.state!=='running')return false;
   try{
    const last=Math.max(...notes.map(n=>n.offset+n.duration));
    const phaseLength=Math.min(1,lengths[phase]/last);
    const start=Math.max(ctx.currentTime+.008,Number.isFinite(when)?when:0);
    notes.forEach((note,i)=>sound(note,phase,start,phaseLength,i,trim[id]||1));
    return true;
   }catch(_){return false;}
  }
  return Object.freeze({play});
 }
 return Object.freeze({create,cues,phases:Object.freeze(phases.slice())});
}
  const clamp = n => Math.max(0,Math.min(1,n));
  const midi = n => 440*Math.pow(2,(n-69)/12);

  function menuChannel(root,{track:scoreFile,cues:CUES,defaults={music:.65,effects:.7}}){
    if(typeof scoreFile!=='string'||!Array.isArray(CUES?.move)||!CUES.move.length||
       Object.values(CUES).some(seq=>!seq.length||seq.some(p=>p.length!==2||!p.every(Number.isFinite))))
      throw new TypeError('Invalid sequence or score file');
    let ctx=null, uiBus=null, track=null, wanted=false, generation=0;
    let musicLevel=clamp(defaults.music), fxLevel=clamp(defaults.effects), lastTick=-Infinity;
    const voices=new Set();

    function playMusic() {
      if (!wanted || musicLevel<=0 || root.document?.visibilityState==="hidden" ||
          typeof root.Audio!=="function") return Promise.resolve(false);
      try {
        if (!track) {
          track=new root.Audio(scoreFile);
          track.preload="none";
          track.loop=true;
        }
        track.volume=musicLevel;
        // Called synchronously from unlock's gesture path. Never wait for decoded music to give UI feedback.
        const play=track.play();
        return Promise.resolve(play).then(()=>{
          if(!wanted || musicLevel<=0 || root.document?.visibilityState==="hidden"){
            track.pause();return false;
          }
          return true;
        },()=>false);
      } catch (_) { return Promise.resolve(false); }
    }

    function unlock() {
      wanted=true;
      const score=playMusic();
      const Type=root.AudioContext||root.webkitAudioContext;
      if(!Type)return score;
      try {
        if(!ctx){
          ctx=new Type();uiBus=ctx.createGain();
          uiBus.gain.value=fxLevel;uiBus.connect(ctx.destination);
        }
        if(ctx.state==="running")return Promise.resolve(true);
        const started=generation;
        return Promise.resolve(ctx.resume()).then(()=>{
          if(started!==generation||!wanted||ctx.state!=="running")return false;
          return true;
        },()=>false);
      } catch (_) { return score; }
    }

    function volumes(next={}) {
      if(typeof next.music==="number"&&Number.isFinite(next.music)){
        const before=musicLevel;
        musicLevel=clamp(next.music);
        if(track){
          track.volume=musicLevel;
          if(musicLevel===0)track.pause();
        }
        if(before===0&&musicLevel>0&&wanted)playMusic();
      }
      if(typeof next.effects==="number"&&Number.isFinite(next.effects)){
        fxLevel=clamp(next.effects);
        if(uiBus&&ctx){
          const v=uiBus.gain, now=ctx.currentTime;
          v.cancelScheduledValues(now);v.setTargetAtTime(fxLevel,now,.013);
        }
      }
    }

    function tone(at,pitch,length) {
      let osc=null, env=null;
      const cleanup=()=>{
        if(osc)voices.delete(osc);
        try{osc?.disconnect();env?.disconnect();}catch(_){}
      };
      try{
        osc=ctx.createOscillator();env=ctx.createGain();
        osc.type="sine";osc.frequency.value=midi(pitch);
        env.gain.setValueAtTime(.0001,at);
        env.gain.linearRampToValueAtTime(.063,at+.006);
        env.gain.exponentialRampToValueAtTime(.026,at+.023);
        env.gain.exponentialRampToValueAtTime(.0001,at+length);
        osc.connect(env);env.connect(uiBus);
        osc.onended=cleanup;voices.add(osc);
        osc.start(at);osc.stop(at+length+.008);
      }catch(_){cleanup();}
    }

    function tick(kind) {
      if(!wanted||!ctx||ctx.state!=="running"||fxLevel<=0)return false;
      const now=ctx.currentTime;
      if(now-lastTick<.070)return false;
      lastTick=now;
      const seq=Object.prototype.hasOwnProperty.call(CUES,kind)?CUES[kind]:CUES.move;
      seq.forEach(([delay,pitch])=>tone(now+.006+delay,pitch,seq.length===1?.058:.075));
      return true;
    }

    function stop(){
      wanted=false;generation++;
      try{track?.pause();}catch(_){}
      voices.forEach(osc=>{try{osc.stop();}catch(_){}});
      if(ctx&&ctx.state==="running"&&typeof ctx.suspend==="function"){
        try{Promise.resolve(ctx.suspend()).catch(()=>{});}catch(_){}
      }
    }

    root.addEventListener?.("pagehide",stop);
    root.document?.addEventListener?.("visibilitychange",()=>{
      if(root.document.visibilityState==="hidden"){
        try{track?.pause();}catch(_){}
      }else if(wanted){playMusic();}
    });
    return {unlock,volumes,tick,stop};
  }
  function cueSequence(root,percent,{parts,scores}){
    const level=Math.min(1,Math.max(0,(Number(percent)||0)/100));
    const Context=root.AudioContext||root.webkitAudioContext;
    let ctx=null, active=null, serial=0, pending=null;
    const sin=m=>440*Math.pow(2,(m-69)/12);
    const silence=.0001;
    function silenceNow(){
      if(!active||!ctx)return;
      const voice=active;active=null;
      const at=ctx.currentTime;
      try{
        if(ctx.state!=='running'){voice.bus.disconnect();return;}
        voice.bus.gain.cancelScheduledValues(at);
        voice.bus.gain.setTargetAtTime(silence,at,.012);
        for(const source of voice.sources)source.stop(at+.055);
      }catch(_){}
    }
    function voice(t,note,decay,intensity,tone){
      const f=sin(note);
      const voices=parts[tone];
      for(const [ratio,wave,weight] of voices){
        const o=ctx.createOscillator(),env=ctx.createGain(),d=decay*(ratio===1?1:.55),p=intensity*weight;
        o.type=wave;o.frequency.setValueAtTime(f*ratio,t);
        env.gain.setValueAtTime(silence,t);
        env.gain.exponentialRampToValueAtTime(p,t+.017);
        env.gain.exponentialRampToValueAtTime(p*.4,t+.061);
        env.gain.exponentialRampToValueAtTime(silence,t+d);
        o.connect(env);env.connect(active.bus);o.start(t);o.stop(t+d+.024);active.sources.push(o);
      }
    }
    function earth(t,from,to,peak,d){
      const o=ctx.createOscillator(),g=ctx.createGain();o.type='sine';
      o.frequency.setValueAtTime(from,t);o.frequency.exponentialRampToValueAtTime(to,t+d*.80);
      g.gain.setValueAtTime(silence,t);g.gain.exponentialRampToValueAtTime(peak,t+.011);
      g.gain.exponentialRampToValueAtTime(silence,t+d);
      o.connect(g);g.connect(active.bus);o.start(t);o.stop(t+d+.015);active.sources.push(o);
    }
    function air(t,d,strength,tone){
      if(!ctx.createBuffer||!ctx.createBiquadFilter)return;
      const sampleRate=ctx.sampleRate,buffer=ctx.createBuffer(1,Math.ceil(sampleRate*d),sampleRate),a=buffer.getChannelData(0);
      let seed=24681357,s=0;
      for(let i=0;i<a.length;i++){seed=(Math.imul(seed,1664525)+1013904223)>>>0;s=.53*s+.47*(seed/2147483648-1);a[i]=s;}
      const n=ctx.createBufferSource(),f=ctx.createBiquadFilter(),g=ctx.createGain();
      n.buffer=buffer;f.type='bandpass';f.frequency.value=tone;f.Q.value=.52;
      g.gain.setValueAtTime(silence,t);
      g.gain.exponentialRampToValueAtTime(strength,t+.053);
      g.gain.exponentialRampToValueAtTime(silence,t+d*.98);
      n.connect(f);f.connect(g);g.connect(active.bus);n.start(t);active.sources.push(n);
    }
    function schedule(key){
      if(!ctx||ctx.state!=='running')return false;
      silenceNow();
      const cue=scores[key];
      const bus=ctx.createGain(),at=ctx.currentTime+.017,id=++serial;
      bus.gain.value=level*cue.gain;bus.connect(ctx.destination);
      active={bus,id,sources:[]};
      for(const [offset,note,decay,intensity] of cue.notes)voice(at+offset,note,decay,intensity,cue.instrument);
      for(const [offset,...p] of cue.thumps)earth(at+offset,...p);
      for(const [offset,...p] of cue.texture)air(at+offset,...p);
      let left=active.sources.length;
      for(const source of active.sources)source.onended=()=>{
        if(--left)return;
        bus.disconnect();
        if(active?.id===id)active=null;
      };
      return true;
    }
    function stop(){pending=null;silenceNow();}
    function unlock(){
      if(!level||!Context)return Promise.resolve(false);
      try{
        if(!ctx)ctx=new Context();
        const resumed=ctx.state==='running'?Promise.resolve():ctx.resume();
        return Promise.resolve(resumed).then(()=>{
          if(ctx.state!=='running')return false;
          if(pending){const key=pending;pending=null;try{schedule(key);}catch(_){}}
          return true;
        },()=>false);
      }catch(_){return Promise.resolve(false);}
    }
    function play(key){
      if(!level||!Context)return false;
      if(!Object.hasOwn(scores,key))return false;
      if(!ctx||ctx.state!=='running'){pending=key;return false;}
      pending=null;
      try{return schedule(key);}catch(_){stop();return false;}
    }
    root.addEventListener?.('pagehide',event=>{
      stop();if(ctx&&!event.persisted){ctx.close().catch(()=>{});ctx=null;}
    });
    return Object.freeze({unlock,play,stop});
  }
// Short synthesizer cues can be used by an already-unlocked shared output bus.
function sweep(context,bus,notes){
 if(context?.state!=='running'||!bus||!notes?.length)return false;
 const now=context.currentTime;
 try{
  for(const {from,to,duration,at=0,peak,wave='sine',rise=.006,glide=1,tail=.004} of notes){
   const start=now+at,o=context.createOscillator(),g=context.createGain();
   o.type=wave;o.frequency.setValueAtTime(from,start);
   o.frequency.exponentialRampToValueAtTime(to,start+duration*glide);
   g.gain.setValueAtTime(.0001,start);g.gain.linearRampToValueAtTime(peak,start+rise);
   g.gain.exponentialRampToValueAtTime(.0001,start+duration);
   o.connect(g);g.connect(bus);
   o.onended=()=>{o.disconnect();g.disconnect();};o.start(start);o.stop(start+duration+tail);
  }
  return true;
 }catch(_){return false;}
}
function buses(host,mix){
 let ctx,nodes;
 function unlock(){
  const Context=host.AudioContext||host.webkitAudioContext;
  if(!Context)return null;
  try {
   if(!ctx){
    ctx=new Context();
    nodes=Object.fromEntries(Object.entries(mix).map(([name,level])=>{
     const bus=ctx.createGain();bus.gain.value=level;bus.connect(ctx.destination);return [name,bus];
    }));
   }
   if(ctx.state==='suspended')ctx.resume().catch(()=>{});
   return {context:ctx,...nodes};
  }catch(_){return null;}
 }
 return Object.freeze({unlock});
}
const api=Object.freeze({compile,cues:cuesEngine,menuChannel,cueSequence,sweep,buses});
if(typeof module==='object'&&module.exports)module.exports=api;else root.OficinaAudio=api;
})(typeof window==='object'?window:globalThis);
