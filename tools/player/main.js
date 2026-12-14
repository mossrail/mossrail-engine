'use strict';
const canvas = document.querySelector('#play'), status = document.querySelector('#status');
const ctx = canvas.getContext('2d', {alpha:false});
const choiceRoot = document.querySelector('#choices');
const keys = new Set(), pointerMoves = new Map(), intents = [];
let info, image, running = true, busy = false, last = 0, pending = 0, context, when = 0, choiceSignature='', lastAction='idle';
let buttons = [], paused=false, complete=false, wantSound=false;
const playing=new Set();
function clearAudio(){for(const node of playing){try{node.stop();}catch{}}playing.clear();when=0;}
const pauseButton=document.querySelector('#pause'), slots=document.querySelector('#checkpoints');
function clearInput() {keys.clear();pointerMoves.clear();intents.length=0;lastAction='idle';}
function togglePause(on) {
  paused=on;pending=0;last=0;clearInput();
  pauseButton.textContent=on?'Retomar':'Pausar';
  pauseButton.setAttribute('aria-pressed',String(on));
  slots.hidden=!(on&&info?.checkpoint_storage);
  status.textContent=on?'Pausado':complete?'Sessão concluída':'Rodando';
  if(context) {
    if(on){clearAudio();void context.suspend().catch(()=>{});}
    else if(wantSound){when=0;void context.resume().catch(()=>{});}
  }
}
pauseButton.onclick=()=>{if(info)togglePause(!paused);};
document.addEventListener('visibilitychange', () => {if(document.hidden&&info)togglePause(true);});
async function send(command) {
  const reply=await fetch('/input',{method:'POST',headers:{'Content-Type':'application/json','X-Oficina-Session':info.token},
    body:JSON.stringify(command)}).then(r=>r.json());
  if(!reply.ok)throw new Error(reply.error);
  return reply;
}
function display(reply) {
  info.tick=reply.next_tick;
  paint(reply.indexed_frame);
  showChoices(reply.state?.dialogue_ui?.choices);
  complete=reply.complete;
}
for(const op of ['save','load']) {
  document.querySelector('#'+op).onclick=async()=>{
    if(busy||!paused)return;
    busy=true; pauseButton.disabled=true;
    try {
      const reply=await send({[op]:document.querySelector('#slot').value});
      if(op==='load')display(reply);
      status.textContent=op==='save'?'Progresso salvo':'Progresso retomado. Aperte Retomar.';
    } catch(error){status.textContent=error.message;}
    finally {busy=false;pauseButton.disabled=false;}
  };
}
const movement = {ArrowUp:'n',w:'n',ArrowDown:'s',s:'s',ArrowLeft:'w',a:'w',ArrowRight:'e',d:'e'};
const command = {e:'interact',Enter:'dialogue_next',Escape:'dialogue_skip','1':'choice_1','2':'choice_2','3':'choice_3','4':'choice_4'};
function enqueue(action) {if (intents.length < 8) intents.push(action);}
window.addEventListener('keydown', ev => {
  if (ev.key==='Pause' && info && !pauseButton.disabled) {ev.preventDefault();if(!ev.repeat)togglePause(!paused);return;}
  if (paused || complete) return;
  if (ev.target instanceof HTMLButtonElement && (ev.key==='Enter'||ev.key===' ')) return;
  if(info?.dimension===3 && ev.code==='Space') {ev.preventDefault();if(!ev.repeat)enqueue('jump');return;}
  const key = ev.key.length === 1 ? ev.key.toLowerCase() : ev.key;
  if(info?.dimension===3&&(key==='q'||key==='r')){ev.preventDefault();keys.add(key);return;}
  if (!movement[key] && !command[key]) return;
  ev.preventDefault();
  if (movement[key]) keys.add(key);
  if (!ev.repeat && command[key]) enqueue(command[key]);
});
window.addEventListener('keyup', ev => keys.delete(ev.key.length === 1 ? ev.key.toLowerCase() : ev.key));
window.addEventListener('blur', () => {keys.clear();pointerMoves.clear();intents.length=0;});
document.querySelectorAll('[data-once]').forEach(el => el.addEventListener('click', () => {if(!paused&&!complete)enqueue(el.dataset.once);}));
document.querySelectorAll('[data-move]').forEach(el => {
  el.addEventListener('pointerdown', ev => {
    ev.preventDefault();if(paused||complete)return;el.setPointerCapture(ev.pointerId);pointerMoves.set(ev.pointerId,el.dataset.move);
  });
  ['pointerup','pointercancel','lostpointercapture'].forEach(name =>
    el.addEventListener(name,ev => pointerMoves.delete(ev.pointerId)));
});
document.querySelector('#sound').addEventListener('click', async () => {
  if (wantSound) {
    wantSound=false;clearAudio();
    await context.suspend();document.querySelector('#sound').textContent='Ativar som';return;
  }
  if (!context) context = new AudioContext();
  wantSound=true; if(!paused) await context.resume(); when=0;document.querySelector('#sound').textContent='Silenciar';
});
function nextMove() {
  const pad = navigator.getGamepads?.().find(Boolean);
  if (pad) {
    const byButton = {0:'interact',1:'dialogue_skip',9:'dialogue_next'};
    for (const i of Object.keys(byButton)) if (pad.buttons[i]?.pressed && !buttons[i]) enqueue(byButton[i]);
    buttons = pad.buttons.map(x=>x.pressed);
  } else buttons=[];
  if (intents.length) {
    if (intents[0]===lastAction) return 'idle';
    return intents.shift();
  }
  if(info?.dimension===3&&keys.has('q'))return 'turn_left';
  if(info?.dimension===3&&keys.has('r'))return 'turn_right';
  if (pointerMoves.size) return [...pointerMoves.values()].at(-1);
  const active = new Set([...keys].map(k=>movement[k]));
  const x = +((pad?.axes[0]>0.45)||pad?.buttons[15]?.pressed||false) - +((pad?.axes[0]<-0.45)||pad?.buttons[14]?.pressed||false);
  const y = +((pad?.axes[1]>0.45)||pad?.buttons[13]?.pressed||false) - +((pad?.axes[1]<-0.45)||pad?.buttons[12]?.pressed||false);
  const horizontal = Number(active.has('e'))-Number(active.has('w')) || x;
  const vertical = Number(active.has('s'))-Number(active.has('n')) || y;
  return (vertical<0?'n':vertical>0?'s':'')+(horizontal<0?'w':horizontal>0?'e':'') || 'idle';
}
function paint(encoded) {
  const raw=atob(encoded);
  for (let i=0;i<raw.length;i++) {
    const [r,g,b]=info.palette[raw.charCodeAt(i)];
    image.data[i*4]=r;image.data[i*4+1]=g;image.data[i*4+2]=b;image.data[i*4+3]=255;
  }
  ctx.putImageData(image,0,0);
}
function audio(encoded) {
  if (!context || context.state!=='running' || !encoded) return;
  const raw=atob(encoded), samples=raw.length/2;
  const buffer=context.createBuffer(1,samples,info.audio_hz);
  const channel=buffer.getChannelData(0);
  for(let i=0;i<samples;i++) channel[i]=((raw.charCodeAt(2*i)|raw.charCodeAt(2*i+1)<<8)<<16>>16)/32768;
  const node=context.createBufferSource();node.buffer=buffer;node.connect(context.destination);
  const now=context.currentTime;
  if (when<now || when>now+0.2) when=now+0.035;
  playing.add(node);node.onended=()=>playing.delete(node);
  node.start(when);when+=buffer.duration;
}
function showChoices(labels=[]) {
  const sig=JSON.stringify(labels);
  if(sig===choiceSignature)return;
  choiceSignature=sig;choiceRoot.replaceChildren();
  labels.forEach((text,i)=>{
    const button=document.createElement('button');button.textContent=text;
    button.onclick=()=>{if(!paused&&!complete)enqueue('choice_'+(i+1));};choiceRoot.append(button);
  });
}
async function loop(now) {
  if(!running)return;
  requestAnimationFrame(loop);
  if(paused||complete)return;
  if(!last)last=now;
  pending=Math.min(6,pending+(now-last)*info.tick_hz/1000);last=now;
  if(busy||pending<1)return;
  busy=true;
  const action=nextMove(), duration=/^(idle|n|ne|e|se|s|sw|w|nw)$/.test(action)?Math.min(4,Math.floor(pending)):1;
  pending-=duration;lastAction=action;
  try {
    const reply=await send({action,ticks:Math.min(duration,info.max_ticks-(info.tick||0)),audio:context?.state==='running'});
    display(reply);
    if(!paused){audio(reply.pcm_s16le);status.textContent=reply.complete?'Sessão concluída':'Rodando';}
  } catch(error) {status.textContent=error.message;running=false;}
  finally {busy=false;}
}
fetch('/info').then(r=>r.json()).then(async result=>{
  info=result;
  if(info.dimension===3){
    const controls=document.querySelector('nav');
    const special=controls.querySelector('[data-once=interact]');
    special.dataset.once='jump';special.textContent='↟';special.setAttribute('aria-label','Pular');
    for(const [key,cmd,label] of [['dialogue_next','turn_left','Girar ←'],['dialogue_skip','turn_right','Girar →']]){
      const b=controls.querySelector('[data-once='+key+']');b.dataset.once=cmd;b.textContent=label;
    }
  }
  canvas.width=info.size[0];canvas.height=info.size[1];
  image=ctx.createImageData(canvas.width,canvas.height);status.textContent='Pronto';
  if(info.dimension!==3)display(await send({inspect:true}));
  if(info.checkpoint_storage)togglePause(true);
  requestAnimationFrame(loop);
}).catch(error=>{status.textContent=error.message;});
