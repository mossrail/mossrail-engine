/* Oficina Web: reusable scene clock and text strip. Platform supplies scheduling. */
(function(root){
 'use strict';
 function clock(host,draw){
  let raf=null,started=false,start=0,generation=0;
  function stop(){generation++;started=false;if(raf!==null)host.cancelAnimationFrame(raf);raf=null;}
  function play(now=host.performance.now()){
   stop();started=true;start=now;
   const current=generation;
   function frame(timestamp){
    if(current!==generation||!started)return;
    draw(Math.max(0,(timestamp-start)/1000));
    if(current===generation&&started)raf=host.requestAnimationFrame(frame);
   }
   frame(now);
  }
  return Object.freeze({play,stop});
 }
 function strip(host){
  let timer=null,generation=0,active=null,shown=0;
  function cancel(){generation++;if(timer!==null)host.clearTimeout(timer);timer=null;active=null;shown=0;}
  function complete(){
   if(!active||shown>=active.clusters.length&&timer===null)return;
   if(timer!==null)host.clearTimeout(timer);timer=null;
   shown=active.clusters.length;active.onDone(active.clusters.join(''));
  }
  function show(config){
   cancel();active=config;
   const {clusters,firstDelay,delay,onText,onGlyph,onDone}=config,id=generation;
   function advance(){
    if(id!==generation||!active)return;
    if(shown>=clusters.length){complete();return;}
    const char=clusters[shown++];
    onText(clusters.slice(0,shown).join(''));
    onGlyph?.(char,shown);
    if(id!==generation||!active)return;
    if(shown<clusters.length)timer=host.setTimeout(advance,delay(char));
    else {timer=null;onDone(clusters.join(''));}
   }
   timer=host.setTimeout(advance,firstDelay);
  }
  return Object.freeze({show,cancel,complete,pending:()=>Boolean(active&&shown<active.clusters.length)});
 }
 function routeAt(points,fraction,{normalizedDistance=true}={}){
  const n=points.length-1,f=Math.min(1,Math.max(0,fraction));
  if(n<1)throw new Error('A scene route needs at least two points');
  let i=0,u=0,distance;
  if(normalizedDistance){
   const lengths=points.slice(1).map(([x,y],j)=>Math.hypot(x-points[j][0],y-points[j][1]));
   distance=lengths.reduce((a,b)=>a+b,0)*f;
   let remaining=distance;
   while(i<lengths.length-1&&remaining>lengths[i]){remaining-=lengths[i];i++;}
   u=lengths[i]===0?0:remaining/lengths[i];
  }else{
   const k=Math.min(n*f,n-.00001);
   i=Math.floor(k);u=k-i;
  }
  const [x,y]=points[i],[a,b]=points[i+1];
  return {x:x+(a-x)*u,y:y+(b-y)*u,right:a>=x,...(normalizedDistance?{distance}:{})};
 }
 function openFrame(ctx,{width,height,color,time}){
  const t=Number.isFinite(time)?Math.max(0,time):0;
  ctx.setTransform(1,0,0,1,0,0);
  ctx.globalAlpha=1;ctx.globalCompositeOperation='source-over';ctx.imageSmoothingEnabled=false;
  ctx.fillStyle=color;ctx.fillRect(0,0,width,height);return t;
 }
 function cover(ctx,image,width,height){
  const sw=image?.videoWidth||image?.naturalWidth||image?.width,sh=image?.videoHeight||image?.naturalHeight||image?.height;
  if(!sw||!sh)return null;
  const scale=Math.min(sw/width,sh/height),w=width*scale,h=height*scale,sx=(sw-w)*.5,sy=(sh-h)*.5;
  ctx.drawImage(image,sx,sy,w,h,0,0,width,height);
  return {sx,sy,w,h};
 }
 function spline(key){
  if(!Array.isArray(key)||key.length<2||key.some(p=>p.length!==2||!p.every(Number.isFinite)))
   throw new TypeError('Invalid scene spline');
  const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
  const mix2=(a,b,u)=>a.map((x,i)=>x+(b[i]-x)*u);
 const pts=[];
 for(let i=0;i<key.length-1;i++){
   const a=key[i],b=key[i+1],l=key[Math.max(0,i-1)],r=key[Math.min(key.length-1,i+2)];
   for(let j=0;j<20;j++){
     const t=j/20;
     pts.push(a.map((v,k)=>v+.50*t*(b[k]-l[k]+t*(2*l[k]-5*v+4*b[k]-r[k]+t*(3*v-3*b[k]+r[k]-l[k])))));
   }
 }
 pts.push(key.at(-1));
 const dist=[0];
 for(let i=1;i<pts.length;i++)dist[i]=dist[i-1]+Math.hypot(pts[i][0]-pts[i-1][0],pts[i][1]-pts[i-1][1]);
 const total=dist.at(-1);
 const at=d=>{
   d=clamp(d,0,total);let a=0,b=pts.length-1;
   while(b-a>1){const i=(a+b)>>1;if(dist[i]<d)a=i;else b=i;}
   return mix2(pts[a],pts[b],dist[b]===dist[a]?0:(d-dist[a])/(dist[b]-dist[a]));
 };
 const tangent=d=>{const a=at(d-6),b=at(d+6);return [b[0]-a[0],b[1]-a[1]]};
 return Object.freeze({at,tangent,total});
}
 // Stateless integer-pixel primitives. No AA rules or pixel offsets supplied by Canvas.
 function paint(ctx,width,height){
  if(!Number.isInteger(width)||width<1||!Number.isInteger(height)||height<1)
   throw new RangeError('Invalid pixel viewport');
  function rect(x,y,w,h,color){
   ctx.fillStyle=color;ctx.fillRect(Math.round(x),Math.round(y),Math.round(w),Math.round(h));
  }
  function poly(pts,color){
   let lo=height,hi=0;
   for(const [,y] of pts){lo=Math.min(lo,y);hi=Math.max(hi,y);}
   for(let y=Math.max(0,Math.ceil(lo));y<Math.min(height,Math.ceil(hi));y++){
    const xs=[];
    for(let a=0,b=pts.length-1;a<pts.length;b=a++){
     const [x1,y1]=pts[a],[x2,y2]=pts[b],j=y+.5;
     if((y1<=j&&y2>j)||(y2<=j&&y1>j))xs.push(x1+(j-y1)*(x2-x1)/(y2-y1));
    }
    xs.sort((a,b)=>a-b);
    for(let j=0;j+1<xs.length;j+=2){
     const l=Math.round(xs[j]),r=Math.round(xs[j+1]);if(r>l)rect(l,y,r-l,1,color);
    }
   }
  }
  function beam(x,y,u,v,width,color){
   const dx=u-x,dy=v-y,scale=width/(Math.hypot(dx,dy)||1)/2,a=-dy*scale,b=dx*scale;
   poly([[x+a,y+b],[u+a,v+b],[u-a,v-b],[x-a,y-b]],color);
  }
  return Object.freeze({rect,poly,beam});
 }
 // Clips are configured by data; custom art stays in the provided named painters.
 // Camera matrix and transient alpha cannot leak between passes or frames.
 function stage(ctx,{width,height,color,painters,scenes}){
  const ink=paint(ctx,width,height);
  for(const cue of Object.values(scenes)){
   for(const name of (typeof cue==='string'?[cue]:[cue.before,cue.after])){
    if(!Object.hasOwn(painters,name)||typeof painters[name]!=='function')throw new TypeError('Unknown scene layer '+name);
   }
   if(typeof cue!=='string'&&(!Number.isFinite(cue.at)||!(cue.span>0)||typeof cue.color!=='string'))
    throw new TypeError('Invalid scene transition');
  }
  function draw(name,state){
   ctx.save();try{painters[name](state);}finally{ctx.restore();}
  }
  function frame(kind,{time=0,snapshot,snapshotWhen=true,onSnapshot,...state}={}){
   time=openFrame(ctx,{width,height,color,time});
   if(snapshotWhen){
    const shot=cover(ctx,snapshot,width,height);
    if(shot)onSnapshot?.(shot,time);
   }
   if(!Object.hasOwn(scenes,kind))return false;
   const cue=scenes[kind],frame={...state,time};
   if(typeof cue==='string')draw(cue,frame);
   else {
    const first=time<cue.at;
    draw(first?cue.before:cue.after,{...frame,elapsed:first?time:time-cue.at});
    const alpha=(1-Math.abs(time-cue.at)/cue.span)*(state.reduced?(cue.reducedOpacity??1):(cue.opacity??1));
    if(alpha>0){
     ctx.save();try{ctx.globalAlpha=alpha;ink.rect(0,0,width,height,cue.color);}finally{ctx.restore();}
    }
   }
   return true;
  }
  return Object.freeze({frame});
 }
 // Author an arc in native scene units; both body and ground projection use the same keys.
 function motion({duration,keys,latticeMs=0,easing='linear'}){
  if(!(duration>0)||!Array.isArray(keys)||keys.length<2||keys[0].at!==0||keys.at(-1).at!==duration||
   keys.some((k,i)=>!Number.isFinite(k.at)||(i>0&&k.at<keys[i-1].at)))
   throw new TypeError('Keyframe track must span its duration');
  const make=render=>keys.map((k,i)=>({
   ...render(k),offset:k.at/duration,
   ...(latticeMs>0&&i<keys.length-1?{easing:'steps('+Math.max(1,Math.round((keys[i+1].at/duration-k.at/duration)*duration/latticeMs))+', end)'}:{})
  }));
  return Object.freeze({
   body:make(({x,y})=>({transform:'translate('+x+'px,'+y+'px)'})),
   floor:make(({x,shade=1})=>({transform:'translateX(calc(-50% + '+x+'px)) scale('+shade+')'})),
   timing:Object.freeze({duration,easing:latticeMs?'linear':easing,fill:'none'})
  });
 }
 // Socket-to-tip arrow placement and zero-length fallback work in screen coordinates.
 function projectile({from,to,halfLength=0,anchored=false,bend=0}){
  let {x,y}=from;
  const angle=Math.atan2(to.y-y,to.x-x),fx=Math.cos(angle)*halfLength,fy=Math.sin(angle)*halfLength;
  if(halfLength){
   if(anchored){x+=fx;y+=fy;}
   return {x,y,frames:[
    {transform:'translate(0px,0px) rotate('+angle+'rad)'},
    {transform:'translate('+(to.x-x-fx)+'px,'+(to.y-y-fy)+'px) rotate('+angle+'rad)'}
   ],fill:'forwards'};
  }
  const dx=to.x-x,dy=to.y-y;
  return {x,y,frames:[
   {transform:'translate(0,0)',opacity:.85},
   {transform:'translate('+(dx*.5)+'px,'+(dy*.5+bend)+'px)',opacity:1,offset:.5},
   {transform:'translate('+dx+'px,'+dy+'px)',opacity:1}
  ]};
 }
 // A single cancelable render loop. Cadence is a budget, never a gameplay clock.
 function cadence(host,draw,{interval,media,initial=0,onHidden=false,redrawOnChange=true}={}){
  const doc=host.document;
  let held=initial,last=-Infinity,handle=null,paused=false,dead=false,epoch=0;
  const render=()=>{if(!dead)draw(held);};
  function sync(){
   ++epoch;
   if(handle!==null)host.cancelAnimationFrame?.(handle);handle=null;
   if(dead)return;
   if(doc?.hidden||paused){if(onHidden)render();return;}
   if(typeof host.requestAnimationFrame!=='function')return;
   const generation=epoch;
   function tick(ms){
    if(generation!==epoch)return;
    handle=null;
    if(paused||dead||doc?.hidden)return;
    if(ms-last>=interval(Boolean(media?.matches))){
     held=ms/1000;last=ms;render();
    }
    if(generation===epoch)handle=host.requestAnimationFrame(tick);
   }
   handle=host.requestAnimationFrame(tick);
  }
  function change(){if(redrawOnChange)render();sync();}
  function dispose(){
   dead=true;sync();doc?.removeEventListener?.('visibilitychange',sync);
   media?.removeEventListener?.('change',change);
  }
  doc?.addEventListener?.('visibilitychange',sync);media?.addEventListener?.('change',change);
  render();sync();
  return Object.freeze({render,dispose,pause(f){paused=Boolean(f);sync();},
   state:()=>({held,paused}),refresh(time){if(!paused&&Number.isFinite(time))held=time;render();}});
 }
 // A finite or looping foreground clip. Freeze specifies a frame, not a time scale.
 function clip(host,draw){
  let pending=null,revision=0;
  function stop(){++revision;if(pending!==null)host.cancelAnimationFrame(pending);pending=null;}
  function play({opening=0,interval=0,until=Infinity,freeze=null}={}){
   stop();
   const id=revision;let start=null,last=-Infinity;
   draw(freeze??opening);
   function tick(now){
    if(id!==revision)return;
    pending=null;start??=now;
    if(now-last>=interval){last=now;draw(freeze??Math.max(0,(now-start)/1000));}
    if(id===revision&&now-start<until)pending=host.requestAnimationFrame(tick);
   }
   if(id===revision)pending=host.requestAnimationFrame(tick);
  }
  return Object.freeze({play,stop});
 }
 function alphaBounds(pixels,w,h,lastRow=h-1,cutoff=29){
  let left=w-1,right=0,top=h-1;
  for(let y=0;y<Math.min(h,lastRow+1);y++)for(let x=0;x<w;x++){
   if(pixels[(y*w+x)*4+3]>cutoff){left=Math.min(left,x);right=Math.max(right,x);top=Math.min(top,y);}
  }
  if(right<left||top>=lastRow){left=0;right=w-1;top=0;}
  return {left,right,top,bottom:Math.min(h-1,lastRow)};
 }
 // A cue track can share its caller's cancellation domain (pause/reset/close).
 function cues(schedule,points){
  if(typeof schedule!=='function'||!Array.isArray(points)||points.some(([at,action])=>!(at>=0&&Number.isFinite(at))||typeof action!=='function'))
   throw new TypeError('Invalid cue track');
  return points.slice().sort(([a],[b])=>a-b).map(([at,action])=>schedule(at,action));
 }
 // Locate an authored source pixel in a DOM-backed, zoomed stage.
 function anchor(source,pixel,rect,space){
  if(!rect?.width||!rect?.height||!source?.width||!source?.height||!space)return null;
  return {x:rect.left-space.left+rect.width*(pixel[0]+.5)/source.width,
          y:rect.top-space.top+rect.height*(pixel[1]+.5)/source.height};
 }
 // Canvas particle sheet with deterministic timing and no input side effects.
 function burst(host,container,{x,y,dir,reduced=false,flat=false,ring=false,w=64,h=48,style,kind,contact}={}){
  if(!style||!container||!host.document||!Number.isFinite(x)||!Number.isFinite(y))return null;
  const cv=host.document.createElement('canvas');cv.width=w;cv.height=h;
  const p=cv.getContext?.('2d');if(!p)return null;
  cv.className=kind;cv.dataset.material=contact.material;cv.dataset.contact=contact.surface;
  cv.setAttribute('aria-hidden','true');
  cv.style.cssText='position:absolute;pointer-events:none;image-rendering:pixelated;left:'+Math.round(x-w/2)+'px;top:'+Math.round(y-h/2)+'px;width:'+w+'px;height:'+h+'px';
  container.append(cv);p.imageSmoothingEnabled=false;
  function draw(u){
   p.clearRect(0,0,w,h);p.globalAlpha=Math.min(1,(1-u)*2.1);
   const ox=w/2,oy=h/2;
   if(style.core&&u<.21){p.fillStyle=style.palette[0];p.fillRect(ox-3,oy,7,1);p.fillRect(ox,oy-3,1,7);}
   for(let i=0;i<style.count;i++){
    const progress=Math.min(1,u*(1+(i%3)*.12));
    const d=flat?(i%2?1:-1):(dir===-1?1:-1),spread=i<2&&!flat?d:1;
    const px=ox+spread*(flat?d:(i%4===3?-d:d))*(3+progress*(style.drift-(i%4)*3));
    const up=(flat?8:9)+(i%4)*3,fling=flat?0:(i%3-1)*4;
    const py=oy+fling-progress*up+progress*progress*style.fall*.50;
    const size=style.core?(i===0?3:2):2+i%2;
    p.fillStyle=style.palette[i%3];p.fillRect(Math.round(px),Math.round(py),size,style.core?1:size);
    if(style.core&&i<3&&u<.32)p.fillRect(Math.round(px)+1,Math.round(py)-1,3,1);
   }
   if(ring){
    p.strokeStyle=style.palette[1];p.lineWidth=1;p.beginPath();p.ellipse(ox,oy+4,2+u*20,1+u*4,0,0,Math.PI*2);p.stroke();
   }else if(flat&&u<.65){
    const width=5+Math.round(21*u);p.fillStyle=style.palette[2];p.fillRect(ox-width/2|0,oy+1,width,2);
   }
   p.globalAlpha=1;
  }
  draw(reduced?.43:.10);
  if(!reduced){
   let began;
   function frame(now){
    if(!cv.isConnected)return;began??=now;
    const u=(now-began)/style.life;if(u>=1){cv.remove();return;}
    draw(u);host.requestAnimationFrame(frame);
   }
   host.requestAnimationFrame(frame);
  }
  return cv;
 }
 // Shared cancellation domain for pending turn tasks; reset cancels callbacks from the discarded run.
 function timers(host){
  const live=new Set();
  function enqueue(delay,run){
   const token=host.setTimeout(()=>{if(live.delete(token))run();},delay);
   live.add(token);return token;
  }
  function clear(){for(const token of live)host.clearTimeout(token);live.clear();}
  return Object.freeze({enqueue,clear});
 }
 const api=Object.freeze({clock,strip,routeAt,openFrame,cover,spline,paint,stage,motion,projectile,cadence,clip,alphaBounds,cues,anchor,burst,timers});
 if(typeof module==='object'&&module.exports)module.exports=api;else root.OficinaCinema=api;
})(typeof window==='object'?window:globalThis);
