'use strict';
(() => {
 const root='../../docs/evidence/studio-123-animation/';
 const get=id=>document.getElementById(id),panel=get('raster-animation'),toggle=get('raster-tab');
 const strip=get('raster-strip'),clock=get('raster-time'),view=get('raster-cel'),play=get('raster-play'),aud=get('raster-audio');
 let bank=null,img=null,cur=-1,then=0,raf=0;const sound=new Audio(root+'cues.wav');
 sound.preload='none';
 function show(i){
   if(i===cur)return;
   cur=i;const [x,y,w,h]=bank.spritesheet_rects[i];
   view.width=w;view.height=h;view.getContext('2d').drawImage(img,x,y,w,h,0,0,w,h);
   const t=bank.timeline[i];clock.textContent=`${t.start_ms} ms · ${t.linked_cel}`;
   panel.dataset.cel=t.linked_cel;panel.dataset.frame=String(i);panel.dataset.start=String(t.start_ms);
   for(let j=0;j<strip.children.length;j++)strip.children[j].setAttribute('aria-pressed',String(j===i));
 }
 function stop(){if(raf)cancelAnimationFrame(raf);raf=0;sound.pause();play.textContent='▶ Reproduzir cels';}
 async function load(){
   if(bank)return;
   const r=await fetch(root+'report.json');if(!r.ok)throw Error('Timeline raster não encontrada.');
   const report=await r.json();img=new Image();img.src=root+'spritesheet.png';await img.decode();
   bank=report;
   for(let i=0;i<bank.timeline.length;i++){
     const t=bank.timeline[i],bt=document.createElement('button'),icon=document.createElement('canvas'),label=document.createElement('span');
     bt.title=`${t.frame} · cel vinculada ${t.linked_cel} · ${t.duration_ms} ms`;
     const [x,y,w,h]=bank.spritesheet_rects[i];icon.width=w;icon.height=h;
     icon.getContext('2d').drawImage(img,x,y,w,h,0,0,w,h);label.textContent=`${t.duration_ms} ms`;
     bt.append(icon,label);bt.onclick=()=>{stop();show(i);};strip.append(bt);
   }
   show(0);
 }
 toggle.onclick=async()=>{
   try{
     const opening=panel.hidden;if(opening)await load();else stop();
     panel.hidden=!opening;toggle.setAttribute('aria-pressed',String(opening));
     for(const sel of ['.timeline-controls','.ruler','.timeline-content'])document.querySelector(sel).hidden=opening;
   }catch(e){get('status').textContent=e.message;}
 };
 function tick(now){
   const ms=aud.checked&&!sound.paused?sound.currentTime*1000:now-then;
   if(ms>=bank.total_ms){stop();return;}
   const i=bank.timeline.findLastIndex(t=>t.start_ms<=ms);show(Math.max(0,i));
   raf=requestAnimationFrame(tick);
 }
 play.onclick=async()=>{
   if(raf){stop();return;}if(!bank)return;
   then=performance.now();show(0);
   if(aud.checked){
     try{sound.currentTime=0;await sound.play();then=performance.now();}
     catch{aud.checked=false;get('status').textContent='O navegador não reproduziu o áudio; a prévia continua sem som.';}
   }
   play.textContent='■ Parar';raf=requestAnimationFrame(tick);
 };
})();
