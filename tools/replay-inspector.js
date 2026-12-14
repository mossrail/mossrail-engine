/* Offline replay inspection. Inputs are data, never code or remote URLs. */
(function(root){
'use strict';
const MAX_FILE=26*1024*1024,MAX_BASELINE=16*1024*1024,MAX_INPUT=512*1024;
const MAX_FRAMES=100000,MAX_VALUES=2000000,MAX_DEPTH=24;
const KEYS=new Set(['left','right','up','down','interact','jump']);
const STREAMS=['entities','events','collisions','warnings'];
const CAPSULE='mossrail.replay-capsule/v1',PORTABLE='mossrail.portable-capture/v1';
const ABSENT=Symbol('missing');
const own=(o,k)=>Object.hasOwn(o,k);
const object=o=>o!==null&&typeof o==='object'&&!Array.isArray(o);
const integer=(v,a,b)=>Number.isSafeInteger(v)&&v>=a&&v<=b;
const pin=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const need=(ok,text)=>{if(!ok)throw Error(text);};
const utf8=new TextDecoder('utf-8',{fatal:true});
function bounded(doc){
 let count=0,stack=[{it:[doc][Symbol.iterator](),depth:0}];
 while(stack.length){
  const top=stack.at(-1),n=top.it.next();
  if(n.done){stack.pop();continue;}
  need(++count<=MAX_VALUES&&top.depth<=MAX_DEPTH,'Captura excede o orçamento estrutural.');
  const value=n.value;
  if(typeof value==='number')need(Number.isFinite(value),'A captura contém um número não finito.');
  else if(Array.isArray(value))stack.push({it:value.values(),depth:top.depth+1});
  else if(object(value))stack.push({it:Object.values(value).values(),depth:top.depth+1});
 }
}
function controls(doc,frames){
 need(object(doc)&&Object.keys(doc).length===1&&Array.isArray(doc.events)&&doc.events.length<=4096,
      'Entrada precisa de uma lista nativa de events.');
 let previous=-1;
 for(const row of doc.events){
  need(object(row)&&Object.keys(row).length===2&&integer(row.frame,0,frames-1)&&row.frame>previous&&
       Array.isArray(row.keys)&&row.keys.length<=6&&row.keys.every(k=>KEYS.has(k))&&new Set(row.keys).size===row.keys.length,
       'Evento de entrada inválido, repetido ou fora dos ticks da captura.');
  previous=row.frame;
 }
 return doc.events;
}
function held(events,local){
 if(events===null)return null;
 let low=0,high=events.length;
 while(low<high){const mid=(low+high)>>1;if(events[mid].frame<=local)low=mid+1;else high=mid;}
 return low?events[low-1].keys:[];
}
function nativeState(s,expected){
 need(object(s)&&s.frame===expected&&typeof s.goal==='boolean'&&STREAMS.every(k=>Array.isArray(s[k])),
      'Estado ou tick nativo inválido em '+expected+'.');
 const ids=new Set();
 for(const e of s.entities){
  need(object(e)&&typeof e.id==='string'&&e.id.length>0&&e.id.length<=128&&!ids.has(e.id),'Entidade inválida ou repetida em '+expected+'.');
  ids.add(e.id);
 }
}
function parseTrace(doc){
 bounded(doc);
 const raw=Array.isArray(doc),portable=raw||doc?.schema===PORTABLE;
 need(portable||object(doc)&&doc.version===1,'Formato não reconhecido. Use telemetria v1 ou captura portátil local.');
 const frames=raw?doc:doc.frames;
 need(Array.isArray(frames)&&frames.length>0&&frames.length<=MAX_FRAMES,'A captura precisa de 1 a '+MAX_FRAMES+' quadros.');
 if(!portable)need(doc.frame_count===frames.length,'frame_count não corresponde à captura.');
 const fps=raw?60:(doc.fps??(portable?60:null)),seed=raw?null:(doc.seed??null),resolution=raw?null:(doc.resolution??null);
 need(integer(fps,1,1000000)&&(seed===null?portable:integer(seed,0,0xffffffff))&&
      (resolution===null?portable:Array.isArray(resolution)&&resolution.length===2&&resolution.every(x=>integer(x,1,1000000))),
      'FPS, seed ou resolução inválidos.');
 const start=raw?frames[0]?.state?.frame:(portable?frames[0]?.state?.frame:doc.start_frame??0);
 need(integer(start,0,1000000000),'Tick inicial inválido.');
 const values=frames.map((row,i)=>{
  const t=start+i;
  if(portable){
   need(object(row)&&integer(row.frame,0,0xffffffff)&&integer(row.audio,0,0xffffffff),'Hashes portáteis inválidos no tick '+t+'.');
   nativeState(row.state,t);return {state:row.state,rgba:row.frame,pcm:row.audio};
  }
  nativeState(row,t);return {state:row};
 });
 const input=!raw&&portable&&own(doc,'input')?controls(doc.input,frames.length):null;
 return {kind:portable?'Portátil':'Telemetria nativa',values,fps,seed,resolution,start,end:start+values.length-1,input,
         embeddedInput:input!==null,restored:!portable?(doc.restored_from??null):null};
}
async function sha(bytes){
 need(root.crypto?.subtle,'WebCrypto indisponível: não é possível verificar a cápsula local.');
 return [...new Uint8Array(await root.crypto.subtle.digest('SHA-256',bytes))].map(x=>x.toString(16).padStart(2,'0')).join('');
}
async function readTrace(doc){
 if(doc?.schema!==CAPSULE)return parseTrace(doc);
 need(integer(doc.frames,1,3600)&&object(doc.baseline)&&object(doc.input)&&
      typeof doc.baseline.base64==='string'&&doc.baseline.base64.length<=Math.ceil(MAX_BASELINE/3)*4&&
      pin(doc.baseline.sha256)&&pin(doc.baseline.ecs_sha256)&&pin(doc.engine_sha256)&&pin(doc.input.sha256),
      'Cápsula inválida ou fora do limite.');
 const baseline=Uint8Array.from(atob(doc.baseline.base64),c=>c.charCodeAt(0));
 need(baseline.length>0&&baseline.length<=MAX_BASELINE&&await sha(baseline)===doc.baseline.sha256,
      'Hash da telemetria da cápsula não confere.');
 const input=controls(doc.input.data,doc.frames);
 // Canonical v1 controls contain only an ASCII events key, integer frames,
 // ASCII key names and the fixed key order "frame", then "keys".
 const canonical=JSON.stringify({events:input.map(e=>({frame:e.frame,keys:e.keys}))})+'\n';
 need(await sha(new TextEncoder().encode(canonical))===doc.input.sha256,'Hash de entrada da cápsula não confere.');
 const out=parseTrace(JSON.parse(utf8.decode(baseline)));
 need(out.kind==='Telemetria nativa'&&out.values.length===doc.frames,'Cápsula e telemetria têm tamanhos incompatíveis.');
 return {...out,kind:'Cápsula verificada',input,embeddedInput:true};
}
const escapeKey=k=>String(k).replaceAll('~','~0').replaceAll('/','~1');
function diff(a,b,path=''){
 if(a===b)return null;
 if(a===ABSENT||b===ABSENT)return {path,a,b};
 if(Array.isArray(a)&&Array.isArray(b)){
  for(let i=0;i<Math.max(a.length,b.length);i++){
   const d=diff(i<a.length?a[i]:ABSENT,i<b.length?b[i]:ABSENT,path+'/'+i);
   if(d)return d;
  }
  return null;
 }
 if(object(a)&&object(b)){
  for(const key of [...new Set([...Object.keys(a),...Object.keys(b)])].sort()){
   const d=diff(own(a,key)?a[key]:ABSENT,own(b,key)?b[key]:ABSENT,path+'/'+escapeKey(key));
   if(d)return d;
  }
  return null;
 }
 return {path,a,b};
}
function actorMap(s){
 const actors=Object.create(null);
 for(const entity of s.entities){
  const {id,...data}=entity;
  actors[id]=data;
 }
 return {...s,entities:actors};
}
function frameAt(trace,tick){return trace?.values[tick-trace.start]??null;}
function frameDiff(a,b,tick){
 const left=frameAt(a,tick),right=frameAt(b,tick);
 if(!left||!right)return left===right?null:{path:'/state',a:left?.state??ABSENT,b:right?.state??ABSENT};
 const d=diff(actorMap(left.state),actorMap(right.state),'/state');
 if(d)return d;
 if(a.input!==null&&b.input!==null){
  const x=held(a.input,tick-a.start).slice().sort(),y=held(b.input,tick-b.start).slice().sort();
  const input=diff(x,y,'/input');if(input)return input;
 }
 if(own(left,'rgba')&&own(right,'rgba'))return diff(left.rgba,right.rgba,'/rgba_hash')??diff(left.pcm,right.pcm,'/pcm_hash');
 return null;
}
function describe(x){
 if(x===ABSENT)return '(ausente)';
 const s=JSON.stringify(x);
 return (s.length>500?s.slice(0,500)+'…':s);
}
function timelines(a,b){
 return [...new Set([...(a?.values.map(x=>x.state.frame)??[]),...(b?.values.map(x=>x.state.frame)??[])])].sort((x,y)=>x-y);
}
function install(){
 const d=root.document,$=id=>d.getElementById('ri-'+id);
 if(!$('file-a'))return;
 const slots={a:{trace:null,epoch:0,inputEpoch:0,name:''},b:{trace:null,epoch:0,inputEpoch:0,name:''}};
 const rates=new Set([.25,.5,1,2,4]);
 let ticks=[],cursor=0,playing=false,raf=0,last=0,carry=0,first=null,scan=0;
 function status(text,error=false){$('status').textContent=text;$('status').dataset.error=String(error);}
 function clock(){
  const t=ticks[cursor],enabled=t!==undefined;
  $('prev').disabled=!enabled||cursor===0;$('next').disabled=!enabled||cursor===ticks.length-1;
  $('range').disabled=!enabled;$('range').max=Math.max(0,ticks.length-1);$('range').value=cursor;
  $('seek').disabled=!enabled;$('seek').min=ticks[0]??0;$('seek').max=ticks.at(-1)??0;$('seek').value=enabled?String(t):'';
  $('play').disabled=!enabled||ticks.length<2;$('play').setAttribute('aria-pressed',String(playing));
  $('play').textContent=playing?'Pausar':'Reproduzir';
  $('tick').textContent=enabled?'Tick '+t+' · '+(cursor+1)+' / '+ticks.length:'Sem dados';
  return t;
 }
 function side(name,t,different){
  const slot=slots[name],trace=slot.trace,frame=frameAt(trace,t),U=k=>$(name+'-'+k);
  $(name).hidden=!trace;$(name).dataset.different=String(different);
  $('input-'+name).disabled=!trace||trace.embeddedInput;
  if(!trace)return;
  U('title').textContent='Replay '+name.toUpperCase()+' · '+slot.name;
  U('meta').textContent=trace.kind+' · '+trace.fps+' FPS · seed '+(trace.seed??'não registrada')+
   (trace.resolution?' · '+trace.resolution.join(' × ')+' px':'')+(trace.restored?' · '+trace.restored:'');
  U('message').textContent=frame?'':'Não há registro deste tick neste replay.';
  U('inspect').hidden=!frame;
  if(!frame)return;
  const keys=held(trace.input,t-trace.start);
  U('input').textContent=keys===null?'Não registrada neste arquivo. Abra a entrada correspondente.':keys.length?keys.join(' · '):'(nenhuma tecla)';
  U('events').textContent=JSON.stringify(frame.state.events,null,2);
  U('frame').textContent=JSON.stringify(frame,null,2);
 }
 function compareStatus(){
  const a=slots.a.trace,b=slots.b.trace;
  $('comparison').hidden=!a||!b;
  if(!a||!b)return;
  const metadata=[];
  for(const [name,key] of [['Seed','seed'],['FPS','fps'],['Resolução','resolution']]){
   const x=a[key],y=b[key];
   if(x!==null&&y!==null&&diff(x,y))metadata.push(name+': '+describe(x)+' ↔ '+describe(y));
   else if((x===null)!==(y===null))metadata.push(name+': ausente em um lado');
  }
  $('meta-diff').textContent=metadata.length?metadata.join(' · '):'Metadados disponíveis compatíveis.';
  $('first').disabled=first===null||first.pending;
  $('compare-state').textContent=first?.pending?'Procurando divergências…':first?'Primeira divergência no tick '+first.tick:'Nenhuma divergência nos quadros comparáveis.';
 }
 function render(){
  const t=clock(),a=slots.a.trace,b=slots.b.trace,both=!!a&&!!b;
  const d=both&&t!==undefined?frameDiff(a,b,t):null;
  side('a',t,!!d);side('b',t,!!d);
  $('clear-b').disabled=!b;
  $('comparison').dataset.different=String(!!d);
  $('difference-tick').textContent=d?'Tick diferente':both?'Nenhuma diferença neste tick.':'';
  $('diff-path').textContent=d?d.path+'\nA: '+describe(d.a)+'\nB: '+describe(d.b):'';
  compareStatus();
 }
 function scanFirst(){
  const a=slots.a.trace,b=slots.b.trace,epoch=++scan;
  first=a&&b?{pending:true}:null;
  if(!first)return;
  let i=0;
  const batch=()=>{
   if(epoch!==scan)return;
   const max=Math.min(i+256,ticks.length);
   while(i<max){
    const tick=ticks[i++];
    if(frameDiff(a,b,tick)){first={tick};compareStatus();return;}
   }
   if(i<ticks.length)setTimeout(batch,0);
   else{first=null;compareStatus();}
  };
  setTimeout(batch,0);
 }
 function pause(){
  playing=false;last=carry=0;
  cancelAnimationFrame(raf);raf=0;clock();
 }
 function timeline(){
  pause();const old=ticks[cursor];ticks=timelines(slots.a.trace,slots.b.trace);
  cursor=Math.max(0,ticks.indexOf(old));scanFirst();render();
 }
 function goto(t){
  if(!ticks.length||!Number.isSafeInteger(t))return;
  let low=0,high=ticks.length;
  while(low<high){const middle=(low+high)>>1;if(ticks[middle]<t)low=middle+1;else high=middle;}
  cursor=Math.min(low,ticks.length-1);render();
 }
 function loop(now){
  if(!playing)return;
  if(last){
   const rate=Number($('rate').value),fps=(slots.a.trace??slots.b.trace).fps;
   carry+=Math.min(250,now-last)*fps*(rates.has(rate)?rate:1)/1000;
   const count=Math.floor(carry);carry-=count;
   if(count){cursor=Math.min(ticks.length-1,cursor+count);render();}
  }
  last=now;
  if(cursor>=ticks.length-1){pause();return;}
  raf=requestAnimationFrame(loop);
 }
 async function opened(name,file){
  if(!file)return;
  const slot=slots[name],epoch=++slot.epoch;slot.inputEpoch++;
  try{
   need(file.size>0&&file.size<=MAX_FILE,'Arquivo vazio ou acima de 26 MiB.');
   const trace=await readTrace(JSON.parse(await file.text()));
   if(epoch!==slot.epoch)return;
   slot.trace=trace;slot.name=file.name;
   status('Abri '+file.name+'.');timeline();
  }catch(e){if(epoch===slot.epoch)status('Não abri: '+e.message,true);}
 }
 async function input(name,file){
  if(!file)return;
  const slot=slots[name],trace=slot.trace,epoch=++slot.inputEpoch;
  try{
   need(trace&&!trace.embeddedInput&&file.size>0&&file.size<=MAX_INPUT,'Entrada vazia, grande demais ou fixada no replay.');
   const parsed=controls(JSON.parse(await file.text()),trace.values.length);
   if(epoch!==slot.inputEpoch||trace!==slot.trace)return;
   trace.input=parsed;status('Entrada '+name.toUpperCase()+' carregada: '+file.name+'.');scanFirst();render();
  }catch(e){if(epoch===slot.inputEpoch)status('Não associei a entrada: '+e.message,true);}
 }
 for(const name of ['a','b']){
  $('file-'+name).onchange=e=>{const file=e.target.files[0];e.target.value='';opened(name,file);};
  $('input-'+name).onchange=e=>{const file=e.target.files[0];e.target.value='';input(name,file);};
 }
 $('clear-b').onclick=()=>{
  slots.b.trace=null;slots.b.epoch++;slots.b.inputEpoch++;
  $('file-b').value=$('input-b').value='';status('Replay B fechado.');timeline();
 };
 $('prev').onclick=()=>{pause();cursor--;render();};
 $('next').onclick=()=>{pause();cursor++;render();};
 $('seek').onchange=()=>{const t=$('seek').valueAsNumber;pause();goto(t);};
 $('range').oninput=()=>{const i=$('range').valueAsNumber;pause();cursor=i;render();};
 $('first').onclick=()=>{if(first&&!first.pending){pause();goto(first.tick);}};
 $('play').onclick=()=>{
  if(playing){pause();return;}
  if(cursor===ticks.length-1)cursor=0;
  playing=true;render();raf=requestAnimationFrame(loop);
 };
 d.addEventListener('visibilitychange',()=>{if(d.hidden)pause();});
 render();
}
const api=Object.freeze({parseTrace,readTrace,frameDiff,held,timelines,controls});
if(typeof module==='object'&&module.exports)module.exports=api;else if(root.document)install();
})(globalThis);
