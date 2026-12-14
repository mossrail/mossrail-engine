'use strict';
(async function boot(){
  const canvas=document.querySelector('#screen'), status=document.querySelector('#status');
  const message=document.querySelector('#message'), sound=document.querySelector('#sound');
  try {
    if(!globalThis.WebAssembly) throw Error('Este navegador não tem suporte a WebAssembly.');
    const bytes=Uint8Array.from(atob(document.querySelector('#oficina-wasm').textContent), c=>c.charCodeAt(0));
    const mod=await WebAssembly.compile(bytes);
    const leave=()=>{throw Error('Motor interrompido.');};
    const wasi={
      proc_exit:leave,
      fd_write:()=>8,
      fd_close:()=>8,
      fd_seek:()=>8,
      fd_fdstat_get:()=>8,
    };
    for(const item of WebAssembly.Module.imports(mod))
      if(item.module!=='wasi_snapshot_preview1' || item.kind!=='function' ||
         !Object.hasOwn(wasi,item.name)) throw Error('Importação não habilitada no motor: '+item.name);
    const {exports:e}=await WebAssembly.instantiate(mod,{wasi_snapshot_preview1:wasi});
    e._initialize();
    const width=e.oficina_width(), height=e.oficina_height();
    canvas.width=width; canvas.height=height;
    const ctx=canvas.getContext('2d',{alpha:false});
    const imageData=ctx.createImageData(width,height);
    const decoder=new TextDecoder();
    const a11y=globalThis.MossrailA11yAdapter?.prefs || null;
    let painted=false;
    function rgba() {
      const p=e.oficina_rgba();
      return new Uint8Array(e.memory.buffer,p,width*height*4);
    }
    function pcm() {
      const p=e.oficina_audio(), n=e.oficina_audio_samples();
      return new Int16Array(e.memory.buffer,p,n);
    }
    function report(){
      const p=e.oficina_report(), n=e.oficina_report_size();
      return JSON.parse(decoder.decode(new Uint8Array(e.memory.buffer,p,n)));
    }
    // Only trusted modules packaged with the exported page can register a hook.
    // Authored graphs are data; they never become JS source or obtain WASM handles.
    const extensions=new Map();
    function extensionError(error){
      const d=error?.diagnostic;
      return {code:typeof d?.code==='string'?d.code:'PORTABLE_EXTENSION',
              location:typeof d?.location==='string'?d.location:'',
              message:String(d?.message||error?.message||'Extension failed').slice(0,512)};
    }
    const bindings=globalThis.MossrailPortableExtensions;
    if(Array.isArray(bindings)){
      for(const item of bindings.slice(0,8)){
        if(typeof item?.id!=='string'||!(/^[a-z][a-z0-9-]{0,31}$/).test(item.id)||
           /\s/.test(item.id)||extensions.has(item.id)||typeof item.connect!=='function') continue;
        const row={id:item.id,adapter:null,error:null};
        extensions.set(item.id,row);
        try{
          const a=item.connect();
          if(!a||['observeFrame','reset','inspect'].some(k=>typeof a[k]!=='function'))
            throw Error('Contrato de extensão portátil inválido.');
          row.adapter=a;
        }catch(error){row.error=extensionError(error);}
      }
    }
    function extensionSnapshots(){
      return Object.fromEntries([...extensions.values()].map(row=>{
        if(!row.error&&row.adapter){
          try{return [row.id,{ok:true,state:structuredClone(row.adapter.inspect())}];}
          catch(error){row.error=extensionError(error);}
        }
        return [row.id,{ok:false,diagnostic:{...row.error}}];
      }));
    }
    function step(input){
      e.oficina_step(input);
      let state;
      for(const row of extensions.values()){
        if(row.error||!row.adapter)continue;
        try{state??=report();row.adapter.observeFrame(structuredClone(state));}
        catch(error){row.error=extensionError(error);}
      }
    }
    function paint(){
      const pixels=rgba();
      // Display-only guard for abrupt *whole-frame* brightness changes;
      // never changes native game pixels, state, audio, or replay hashes.
      let soften=false;
      if(painted&&a11y?.get().limit_flashes){
        let delta=0,count=0;
        for(let i=0;i<pixels.length;i+=256){
          delta+=Math.abs((pixels[i]*2+pixels[i+1]*5+pixels[i+2])-
                          (imageData.data[i]*2+imageData.data[i+1]*5+imageData.data[i+2]));
          count++;
        }
        soften=count>0&&delta>count*8*30;
      }
      if(soften){
        for(let i=0;i<pixels.length;i+=4){
          for(let j=0;j<3;j++) imageData.data[i+j]=(imageData.data[i+j]*3+pixels[i+j])>>2;
          imageData.data[i+3]=pixels[i+3];
        }
      }else imageData.data.set(pixels);
      painted=true;ctx.putImageData(imageData,0,0);
    }
    const down=new Set(), buttons=new Set();
    let toggled=0;
    const isDirection=mask=>mask===1||mask===2||mask===4||mask===8;
    function flip(mask){
      const opposite=mask===1?2:mask===2?1:mask===4?8:4;
      toggled=(toggled&~opposite)^mask;
    }
    const codes=new Map(Object.entries({ArrowLeft:1,KeyA:1,ArrowRight:2,KeyD:2,ArrowUp:4,KeyW:4,ArrowDown:8,KeyS:8,Space:16,KeyE:32}));
    const keyValue=code=>a11y?a11y.key(code):(codes.get(code)||0);
    function mask(){
      let n=toggled|(a11y?.pad()||0);
      for(const code of down) n|=keyValue(code);
      for(const button of buttons) n|=Number(button.dataset.key);
      return n;
    }
    let audio=null, scheduled=0, voices=new Set(), enabled=false;
    async function toggleSound() {
      if(enabled){
        enabled=false; sound.setAttribute('aria-pressed','false'); sound.textContent='Som';
        stopAudio();
        return;
      }
      try {
        const Context=globalThis.AudioContext || globalThis.webkitAudioContext;
        if(!Context) throw Error('Som indisponível');
        audio??=new Context();
        await audio.resume();
        enabled=true; sound.setAttribute('aria-pressed','true'); sound.textContent='Som ligado';
      } catch { sound.textContent='Sem áudio'; }
    }
    sound.addEventListener('click',toggleSound);
    function stopAudio(){
      for(const v of voices) { try{v.stop();}catch{} }
      voices.clear(); scheduled=0;
    }
    function playAudio(){
      if(!enabled || audio.state!=='running') return;
      const raw=pcm();
      if(!raw.length) return;
      const b=audio.createBuffer(1,raw.length,48000), dst=b.getChannelData(0);
      for(let i=0;i<raw.length;i++) dst[i]=raw[i]/32768*.45;
      if(scheduled<audio.currentTime) scheduled=audio.currentTime+.035;
      if(scheduled>audio.currentTime+.24) return;
      const v=audio.createBufferSource();
      v.buffer=b; v.connect(audio.destination); v.onended=()=>voices.delete(v); voices.add(v); v.start(scheduled);
      scheduled+=b.duration;
    }
    window.addEventListener('keydown',ev=>{
      const bit=keyValue(ev.code);
      if(!bit || ev.defaultPrevented || ev.target?.closest?.('#mossrail-game-ui') || (ev.code==='Space' && ev.target instanceof HTMLButtonElement) ||
         (a11y&&ev.target?.closest?.('#mossrail-a11y-settings'))) return;
      ev.preventDefault();
      if(a11y?.get().toggle_hold&&isDirection(bit)){
        if(!ev.repeat)flip(bit);
      }else down.add(ev.code);
    });
    window.addEventListener('keyup',ev=>down.delete(ev.code));
    const counts=new Map();
    for(const button of document.querySelectorAll('[data-key]')){
      let ids=new Set(); counts.set(button,ids);
      button.addEventListener('pointerdown',ev=>{
        ev.preventDefault();
        const bit=Number(button.dataset.key);
        if(a11y?.get().toggle_hold&&isDirection(bit)){
          flip(bit);
          for(const item of document.querySelectorAll('[data-key]')){
            const key=Number(item.dataset.key);
            if(isDirection(key))item.toggleAttribute('data-held',Boolean(toggled&key));
          }
          return;
        }
        ids.add(ev.pointerId); button.setPointerCapture(ev.pointerId);
        buttons.add(button); button.setAttribute('data-held','');
      });
      for(const name of ['pointerup','pointercancel','lostpointercapture']) button.addEventListener(name,ev=>{
        ids.delete(ev.pointerId);
        if(!ids.size){buttons.delete(button); if(!(toggled&Number(button.dataset.key)))button.removeAttribute('data-held');}
      });
    }
    let manual=false, last=0, accumulated=0;
    const replayControls=document.querySelector('#replay-controls'), recordButton=document.querySelector('#record-replay'),
       downloadReplay=document.querySelector('#download-replay'), recordStatus=document.querySelector('#record-status');
    const recordKeys=['left','right','up','down','jump','interact'], encoder=new TextEncoder();
    let recording=null, saved=null;
    const CAPTURE_TICKS=3600,CAPTURE_BYTES=4*1024*1024;
    function stopCapture(reason='Gravação concluída.'){
      if(!recording)return;
      saved=recording.rows.length?recording:null;recording=null;
      if(recordButton){
        recordButton.setAttribute('aria-pressed','false');recordButton.textContent='Reiniciar e gravar';
        downloadReplay.disabled=!saved;
        recordStatus.textContent=saved?reason+' '+saved.rows.length+' quadros; o arquivo contém estados da partida.':'Nenhum quadro gravado.';
      }
    }
    function capture(maskValue){
      if(!recording)return;
      const rgbaHash=hash(rgba()),audioHash=hashAudio(pcm());
      const state=report(), size=encoder.encode(JSON.stringify(state)).byteLength+192;
      if(recording.rows.length>=CAPTURE_TICKS||recording.bytes+size>CAPTURE_BYTES){
        stopCapture('Limite de gravação atingido.');return;
      }
      const tick=recording.rows.length;
      if(maskValue!==recording.mask){
        recording.events.push({frame:tick,keys:recordKeys.filter((_,i)=>maskValue&(1<<i))});
        recording.mask=maskValue;
      }
      recording.rows.push({frame:rgbaHash,audio:audioHash,state});recording.bytes+=size;
    }
    function clear(){
      down.clear();
      for(const button of buttons) button.removeAttribute('data-held');
      buttons.clear();
      for(const [button,ids] of counts){ids.clear();button.removeAttribute('data-held');}
      toggled=0;accumulated=0; last=0;
    }
    a11y?.subscribe(clear);
    window.addEventListener('blur',clear);
    document.addEventListener('visibilitychange',()=>{clear(); if(document.hidden) stopAudio();});
    function reset(){
      stopCapture();
      clear(); stopAudio(); e.oficina_reset(); painted=false;
      for(const row of extensions.values()){
        if(!row.adapter)continue;
        try{row.adapter.reset();row.error=null;}
        catch(error){row.error=extensionError(error);}
      }
      paint();
    }
    document.querySelector('#reset').addEventListener('click',reset);
    reset();
    status.textContent='Motor pronto';
    function loop(t){
      if(!manual && !document.hidden){
        if(last) accumulated+=Math.min(100,t-last)*(a11y?(a11y.get().speed_pct/100):1);
        last=t;
        let count=0;
        while(accumulated>=1000/60 && count<6){
          const keys=mask();step(keys);capture(keys);accumulated-=1000/60;count++;playAudio();
        }
        if(count) paint();
      }
      requestAnimationFrame(loop);
    }
    requestAnimationFrame(loop);
    // Read-only inspection; explicit manual stepping is only for test captures in the same document.
    const hash=xs=>{let h=2166136261; for(const x of xs) h=Math.imul(h^x,16777619); return h>>>0;};
    const hashAudio=xs=>{let h=2166136261; for(const x of xs){h=Math.imul(h^(x&255),16777619);h=Math.imul(h^((x>>8)&255),16777619);}return h>>>0;};
    if(replayControls&&window.parent===window){
      replayControls.hidden=false;
      recordButton.onclick=()=>{
        if(recording){stopCapture();return}
        reset();
        saved=null;recording={rows:[],events:[],mask:0,bytes:0};
        recordButton.setAttribute('aria-pressed','true');recordButton.textContent='Parar gravação';
        downloadReplay.disabled=true;recordStatus.textContent='Gravando a partida localmente.';
      };
      downloadReplay.onclick=()=>{
        if(!saved)return;
        const doc={schema:'mossrail.portable-capture/v1',fps:60,resolution:[width,height],
            frames:saved.rows,input:{events:saved.events}};
        const hint=document.querySelector('meta[name="mossrail-seed"]')?.content;
        const seed=Number(hint);
        if(/^\d+$/.test(hint??'')&&Number.isInteger(seed)&&seed>=0&&seed<=0xffffffff)doc.seed=seed;
        const url=URL.createObjectURL(new Blob([JSON.stringify(doc)+'\n'],{type:'application/json'}));
        const a=document.createElement('a');a.href=url;a.download='mossrail-replay.json';a.click();
        setTimeout(()=>URL.revokeObjectURL(url),1000);
      };
    }
    Object.defineProperty(globalThis,'OficinaPortable',{value:Object.freeze({
      frame:()=>e.oficina_frame(), state:report, extensions:extensionSnapshots,
      replay(keys){
        if(!Array.isArray(keys) || keys.length>3600 || keys.some(k=>!Number.isInteger(k)||k<0||k>63)) throw Error('Entrada inválida');
        manual=true; reset();
        try {
          return keys.map(k=>{step(k); return {frame:hash(rgba()), audio:hashAudio(pcm()), state:report()};});
        } finally { paint(); last=0; manual=false; }
      }
    })});
  } catch(e){
    console.error(e);
    message.textContent='Não foi possível iniciar: '+e.message;
    message.hidden=false;
    status.textContent='Motor indisponível';
  }
})();
