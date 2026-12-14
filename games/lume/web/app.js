"use strict";
const byId = id => document.getElementById(id);
const picture=byId("picture"), primary=byId("primary"), second=byId("second"), menu=byId("menu");
const layout=matchMedia("(max-width: 500px) and (orientation: portrait)");
const systemMotion=matchMedia("(prefers-reduced-motion: reduce)");
const saveKey="pixel.lume-vale-das-lanternas.save.1";
const motionKey="pixel.lume-vale-das-lanternas.motion";
function get(key) {try {return localStorage.getItem(key);} catch {return null;}}
function put(key,value) {try {localStorage.setItem(key,value);} catch {}}
let save=null, model=null, busy=false, redraw=false, revisionFailed=false, sound=false;
let reduce=get(motionKey)==="1" || systemMotion.matches;
try {save=JSON.parse(get(saveKey));} catch {}
const pending=[];
const music=new Audio();
music.loop=true;
music.volume=.42;
const effects={};
const soundFile={turn:"turn",lit:"lit",memory:"memory",walk:"walk",ending:"ending",chapter:"lit"};
function syncMusic(event) {
  if(!model || !sound || document.hidden || menu.open) {music.pause();return;}
  const next="/"+model.music;
  if(music.dataset.source!==next){music.dataset.source=next;music.src=next;}
  music.play().catch(()=>{});
  const cue=soundFile[event];
  if(cue){const clip=effects[cue]??(effects[cue]=new Audio("/assets/fx-"+cue+".wav"));clip.currentTime=0;clip.volume=.6;clip.play().catch(()=>{});}
}
function narrative(data) {
  const mode=data.mode;
  byId("chapter-label").textContent=mode==="title"?"O Vale das Lanternas":data.title;
  byId("signal").textContent=mode==="credits"?"✦  História concluída":mode==="play"?(data.lit?"✦  Portal aberto":"✧  Acenda o lampião"):"✧  História";
  byId("journal-title").textContent=mode==="title"?"Antes da festa":mode==="ending"?"A última lembrança":mode==="credits"?"O caminho de volta":data.subtitle;
  byId("story").textContent=data.notice;
  byId("count").textContent=data.memories+" de "+data.memory_total+" encontradas";
  document.querySelectorAll(".chapters li").forEach((li,k)=>{
    if(mode!=="title" && k+1===data.chapter)li.setAttribute("aria-current","step");else li.removeAttribute("aria-current");
  });
  primary.textContent={title:"Começar história",chapter:"Continuar",play:"Interagir",ending:"Plantar a luz",credits:"Jogar de novo"}[mode];
  second.hidden=mode!=="ending";
  document.querySelectorAll(".keys button").forEach(el=>{el.disabled=mode!=="play";});
}
async function request(options={},idle=false) {
  if(busy){if(options.action&&pending.length<3)pending.push(options.action);else if(!idle)redraw=true;return;}
  busy=true;
  try {
    const req={portrait:layout.matches,animate:!reduce,clock:reduce?0:Math.floor(performance.now()/16)%120000,...options};
    if(save && !options.new)req.restore=save;
    const ans=await fetch("/api/state",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(req)});
    const data=await ans.json();
    if(!ans.ok||!data.ok)throw new Error(data.message);
    model=data.state;
    save=model.save;
    if(!idle){
      revisionFailed=false;
      put(saveKey,JSON.stringify(save));
      narrative(model);
      syncMusic(options.action?model.event:undefined);
    }
    picture.dataset.layout=req.portrait?"portrait":"landscape";
    for(const src of data.images){
      if(picture.getAttribute("src")!==src)picture.src=src;
      if(data.images.length>1)await new Promise(done=>setTimeout(done,24));
    }
  } catch(error) {
    if(save && !model && !revisionFailed){save=null;revisionFailed=true;redraw=true;return;}
    byId("story").textContent=error.message||"O jogo não respondeu.";
  } finally {
    busy=false;
    if(pending.length&&!menu.open&&!document.hidden){request({action:pending.shift()});}
    else if(redraw){redraw=false;request();}
  }
}
function move(action){if(!menu.open&&!document.hidden)request({action});}
function mainAction(){
  if(!model||model.mode==="title"||model.mode==="chapter")move("start");
  else if(model.mode==="ending")move("choice_1");
  else if(model.mode==="credits"){save=null;request({new:true});}
  else move("interact");
}
function setMotion(){byId("motion").setAttribute("aria-pressed",String(reduce));}
byId("sound").onclick=()=>{
  sound=!sound;
  byId("sound").setAttribute("aria-pressed",String(sound));
  byId("sound").textContent=sound?"Som ligado":"Som desligado";
  syncMusic();
};
byId("motion").onclick=()=>{reduce=!reduce;put(motionKey,reduce?"1":"0");setMotion();request();};
byId("pause").onclick=()=>{pending.length=0;menu.showModal();syncMusic();};
menu.addEventListener("close",()=>{syncMusic();byId("pause").focus();});
byId("reset").onclick=()=>{menu.close();move("reset");};
byId("new-game").onclick=()=>{menu.close();save=null;request({new:true});};
primary.onclick=mainAction;
second.onclick=()=>move("choice_2");
document.querySelectorAll("[data-action]").forEach(el=>{el.onclick=()=>move(el.dataset.action);});
const keys={ArrowUp:"up",ArrowRight:"right",ArrowDown:"down",ArrowLeft:"left",w:"up",d:"right",s:"down",a:"left",e:"interact"," ":"interact",Enter:"interact"};
document.addEventListener("keydown",e=>{
  if(menu.open||e.ctrlKey||e.metaKey||e.altKey||e.target instanceof HTMLButtonElement && (e.key===" "||e.key==="Enter"))return;
  if(e.key==="Escape"){e.preventDefault();byId("pause").click();return;}
  const action=keys[e.key.length===1?e.key.toLowerCase():e.key];
  if(action){e.preventDefault();if(action==="interact" && !e.repeat)mainAction();else if(action!=="interact")move(action);}
});
layout.addEventListener("change",()=>request());
document.addEventListener("visibilitychange",()=>{syncMusic();if(!document.hidden)request();});
setInterval(()=>{if(!menu.open&&!document.hidden&&!reduce&&!busy)request({},true);},900);
let gamepadPrevious, lastGamepad=0;
function poll(now){
  if(!document.hidden&&!menu.open&&navigator.getGamepads){
    const g=navigator.getGamepads().find(Boolean);
    if(g){
      const ax=g.axes[0]||0, ay=g.axes[1]||0;
      const action=g.buttons[0]?.pressed?"interact":g.buttons[12]?.pressed||ay<-.5?"up":g.buttons[13]?.pressed||ay>.5?"down":
        g.buttons[14]?.pressed||ax<-.5?"left":g.buttons[15]?.pressed||ax>.5?"right":null;
      if(action&&(action!==gamepadPrevious||action!=="interact"&&now-lastGamepad>230)){
        if(action==="interact")mainAction();else move(action);
        lastGamepad=now;
      }
      gamepadPrevious=action;
    }
  }
  requestAnimationFrame(poll);
}
setMotion();request();requestAnimationFrame(poll);
