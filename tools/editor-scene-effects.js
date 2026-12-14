(()=>{
'use strict';
const defaults={version:1,anchor:[0,0],light:false,radius:96,power:.6,color:'#ffd58c',particles:false,rate:16,audio:false,midi:62,level:.18};
const keys=Object.keys(defaults),finite=(v,a,b)=>typeof v==='number'&&Number.isFinite(v)&&v>=a&&v<=b;
function clean(v){
 if(!v||Array.isArray(v)||typeof v!=='object'||Object.keys(v).length!==keys.length||!keys.every(k=>Object.hasOwn(v,k))||
  v.version!==1||!Array.isArray(v.anchor)||v.anchor.length!==2||!v.anchor.every(n=>finite(n,-1e6,1e6))||
  !['light','particles','audio'].every(k=>typeof v[k]==='boolean')||!finite(v.radius,4,512)||!finite(v.power,0,1)||
  typeof v.color!=='string'||!/^#[a-f0-9]{6}$/i.test(v.color)||!Number.isInteger(v.rate)||!finite(v.rate,1,48)||
  !Number.isInteger(v.midi)||!finite(v.midi,24,96)||!finite(v.level,0,.5))throw Error('Prévia de efeitos inválida: confira os limites dos controles.');
 return Object.fromEntries(keys.map(k=>[k,k==='anchor'?[...v.anchor]:v[k]]));
}
function seed(i){
 let x=Math.imul(i+1,0x9e3779b1);x=Math.imul(x^(x>>>16),0x45d9f3b);return ((x^(x>>>16))>>>0)/4294967296;
}
function draw(g,p,t,project,z){
 if(!p)return;
 const [x,y]=project(...p.anchor);
 g.save();
 if(p.light&&p.power>0){
  const r=p.radius*z,gradient=g.createRadialGradient(x,y,0,x,y,r);
  gradient.addColorStop(0,p.color+Math.round(p.power*255).toString(16).padStart(2,'0'));
  gradient.addColorStop(1,p.color+'00');
  g.globalCompositeOperation='screen';g.fillStyle=gradient;g.fillRect(x-r,y-r,r*2,r*2);
 }
 if(p.particles){
  g.globalCompositeOperation='source-over';g.fillStyle=p.color;
  const last=Math.floor(t*p.rate),life=.8,px=Math.max(1,Math.round(z*2));
  for(let i=Math.max(0,last-Math.ceil(life*p.rate));i<=last;i++){
   const age=t-i/p.rate;if(age<0||age>=life)continue;
   const dx=(seed(i*3)-.5)*72*age,dy=-(16+seed(i*3+1)*47)*age+18*age*age;
   g.globalAlpha=(1-age/life)*(.45+seed(i*3+2)*.55);
   g.fillRect(Math.round(x+dx*z),Math.round(y+dy*z),px,px);
  }
 }
 g.restore();
}
function mount(api){
 const el=(name,text,attr={})=>{const n=document.createElement(name);if(text)n.textContent=text;for(const [k,v] of Object.entries(attr))n.setAttribute(k,v);return n};
 const menu=[...document.querySelectorAll('.file-menu details')].find(d=>d.querySelector('summary')?.textContent.trim()==='Editar');
 const open=el('button','Prévia de efeitos',{type:'button',id:'scene-fx-open'});
 menu.querySelector('.menu-actions').append(open);
 const panel=el('dialog',null,{class:'scene-fx-panel','aria-labelledby':'scene-fx-heading'});
 const header=el('h2','Prévia 2D de efeitos',{id:'scene-fx-heading'});
 const desc=el('p','Luz e partículas aparecem na aba Prévia e seguem a linha do tempo. O áudio toca só ao pedir.');
 const fields=el('div',null,{class:'fx-rows'}), inputs={};
 const specs=[['x','Origem X','number',-1e6,1e6,'any'],['y','Origem Y','number',-1e6,1e6,'any'],
  ['light','Luz','checkbox'],['radius','Raio','number',4,512,'any'],['power','Intensidade','number',0,1,'any'],
  ['color','Cor','color'],['particles','Partículas','checkbox'],['rate','Emissão/s','number',1,48,1],
  ['audio','Áudio chiptune','checkbox'],['midi','Nota MIDI','number',24,96,1],['level','Volume','number',0,.5,'any']];
 for(const [key,label,type,min,max,step] of specs){
  const n=el('input',null,{type,id:'scene-fx-'+key});
  if(type==='number'){n.min=min;n.max=max;n.step=step}
  const l=el('label',label);l.append(n);fields.append(l);inputs[key]=n;
 }
 const buttons=el('div',null,{class:'fx-actions'}), note=el('output',null,{role:'status',id:'scene-fx-status'});
 const button=(id,text)=>el('button',text,{id:'scene-fx-'+id,type:'button'});
 const anchor=button('anchor','Usar posição do nó'),listen=button('listen','Ouvir'),apply=button('save','Salvar efeito'),close=button('close','Fechar'),clear=button('clear','Remover efeito');
 buttons.append(anchor,listen,apply,clear,close);panel.append(header,desc,fields,buttons,note);document.querySelector('main').append(panel);
 let context=null,voice=null;
 function stop(){
  if(voice){try{voice.stop()}catch{}voice=null}
 }
 function read(){
  const data={version:1,anchor:[inputs.x.valueAsNumber,inputs.y.valueAsNumber]};
  for(const [k,,type] of specs.slice(2))data[k]=type==='checkbox'?inputs[k].checked:type==='number'?inputs[k].valueAsNumber:inputs[k].value;
  return clean(data);
 }
 function fill(v){
  inputs.x.value=v.anchor[0];inputs.y.value=v.anchor[1];
  for(const [k,,type] of specs.slice(2))if(type==='checkbox')inputs[k].checked=v[k];else inputs[k].value=v[k];
 }
 open.onclick=()=>{menu.open=false;fill(api.read()??defaults);anchor.disabled=!api.anchor();note.textContent='';panel.showModal()};
 close.onclick=()=>panel.close();panel.addEventListener('close',()=>{stop();menu.querySelector('summary')?.focus()});
 window.addEventListener('pagehide',()=>{stop();context?.close().catch(()=>{})});
 anchor.onclick=()=>{const a=api.anchor();if(a){inputs.x.value=a[0];inputs.y.value=a[1]}};
 apply.onclick=()=>{
  try{if(api.apply(read()))panel.close()}catch(e){note.textContent=e.message}
 };
 clear.onclick=()=>{if(api.read()&&api.apply(null))panel.close();else fill(defaults)};
 listen.onclick=async()=>{
  try{
   const data=read();
   if(!data.audio||data.level<=0)throw Error('Marque Áudio chiptune e use um volume acima de zero.');
   const Context=globalThis.AudioContext||globalThis.webkitAudioContext;
   if(!Context)throw Error('Prévia de áudio indisponível neste navegador.');
   context??=new Context();await context.resume();if(!panel.open)return;
   stop();const a=context.currentTime, v=context.createOscillator(),g=context.createGain();
   v.type='square';v.frequency.value=440*2**((data.midi-69)/12);
   g.gain.setValueAtTime(0,a);g.gain.linearRampToValueAtTime(data.level*.25,a+.02);g.gain.exponentialRampToValueAtTime(.0001,a+.50);
   v.connect(g);g.connect(context.destination);voice=v;v.onended=()=>{v.disconnect();g.disconnect();if(voice===v)voice=null};
   v.start(a);v.stop(a+.51);note.textContent='Prévia de áudio em reprodução.';
  }catch(e){note.textContent=e.message}
 };
}
globalThis.MossrailSceneEffects=Object.freeze({clean,draw,mount});
})();
