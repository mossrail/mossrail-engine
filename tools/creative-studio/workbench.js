'use strict';
const el=id=>document.getElementById(id);
const text=(id,value)=>el(id).textContent=value;
const head='../../fixtures/studio-grade/creative-core/ronda-document.json';
const types={canvas:'Canvas',move:'Transformação',plane3d:'Plano 3D',over:'Composição'};
const ui=document.querySelector('#workspace');
const workButtons=[...document.querySelectorAll('[data-work]')];
const sheets=[]; let current=-1,tool='brush',selected=null,floating=null,channel=null,drag=null;
const m=()=>sheets[current]?.model;
function guarded(fn){return async(...a)=>{try{await fn(...a);}catch(e){text('status',e.message);}};}
function mk(tag,caption){const e=document.createElement(tag);if(caption!==undefined)e.textContent=caption;return e;}
function press(node,v){node.setAttribute('aria-pressed',String(v));}
function rx(){const s=m().state(),doc=s.documents[s.active];return {s,doc};}
function canvasId(s){return Object.keys(s.documents).find(k=>s.documents[k].type==='MossCanvas');}
function selectNode(){
  const {doc}=rx();
  if(doc.type==='MossCanvas')return null;
  if(selected&&Object.hasOwn(doc.nodes,selected))return doc.nodes[selected];
  selected=Object.keys(doc.nodes).find(k=>doc.nodes[k].kind==='plane3d')??doc.output;return doc.nodes[selected];
}
function update(id,edits){m().transact(edits);sheets[current].labels.splice(m().cursor);sheets[current].labels[m().cursor]=id;draw();}
function choose(t){tool=t;draw();}
function projection(){
  const model=m();if(!model)return null;
  const rr=model.evaluate(),canvas=el('preview');
  canvas.width=rr.w;canvas.height=rr.h;
  canvas.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(rr.rgba),rr.w,rr.h),0,0);
  window.mossWorkbenchFrame={w:rr.w,h:rr.h,rgba:Array.from(rr.rgba),state:model.serialized()};
  if(channel){channel.postMessage({frame:window.mossWorkbenchFrame,label:sheets[current].name});}
  return rr;
}
function tabList(){
  el('tabs').replaceChildren();
  sheets.forEach((d,i)=>{
    const b=mk('button',d.name);b.role='tab';b.setAttribute('aria-selected',String(i===current));b.tabIndex=i===current?0:-1;
    b.onclick=()=>{current=i;selected=null;draw();};
    b.onkeydown=e=>{
      if(!['ArrowRight','ArrowLeft'].includes(e.key))return;
      e.preventDefault();current=(i+sheets.length+(e.key==='ArrowRight'?1:-1))%sheets.length;
      selected=null;draw();el('tabs').children[current].focus();
    };
    el('tabs').append(b);
  });
}
function applyEnabled(){
  const model=m();if(!model)return false;
  const {doc}=rx(),node=selectNode();
  return doc.type==='MossCanvas'||['move','plane3d'].includes(node?.kind);
}
function draw(){
  tabList();const model=m();
  for(const id of ['undo','redo','detach','brush','move','depth','apply','grid'])el(id).disabled=!model;
  workButtons.forEach(b=>b.disabled=!model);
  if(!model){for(const id of ['x','y','z','color'])el(id).disabled=true;return;}
  const {s,doc}=rx(),node=selectNode(),isFlat=doc.type==='MossCanvas',moving=!isFlat&&['move','plane3d'].includes(node?.kind);
  el('undo').disabled=model.cursor===0;el('redo').disabled=model.cursor===model.timeline.length;
  el('brush').disabled=!isFlat;el('move').disabled=isFlat||!moving;el('depth').disabled=node?.kind!=='plane3d';
  if(isFlat)tool='brush';else if(tool==='brush'||(tool==='depth'&&el('depth').disabled))tool='move';
  el('apply').disabled=!applyEnabled();
  for(const id of ['brush','move','depth'])press(el(id),id===tool);
  workButtons.forEach(b=>press(b,b.dataset.work===s.workspace));
  el('viewport').classList.toggle('gizmo',moving&&tool!=='brush');
  el('world-backdrop').hidden=isFlat;
  el('color-row').hidden=!isFlat;el('depth-row').hidden=node?.kind!=='plane3d';
  el('x').disabled=el('y').disabled=!isFlat&&!moving;el('z').disabled=node?.kind!=='plane3d';el('color').disabled=!isFlat;
  el('x').min=el('y').min=isFlat?0:-128;
  el('x').max=isFlat?doc.w-1:128;el('y').max=isFlat?doc.h-1:128;
  el('x').value=isFlat?0:node?.x??0;el('y').value=isFlat?0:node?.y??0;el('z').value=node?.z??0;
  text('workspace-label',s.workspace==='hybrid'?'HÍBRIDO':s.workspace.toUpperCase());
  text('selection',isFlat?s.active:selected);
  text('inspector-info',isFlat?`${doc.w} × ${doc.h} · RGBA nativo`:`${types[node.kind]} · ${selected}`);
  const list=el('tree');list.replaceChildren();
  function add(k,title,hit,child=false){
    const li=mk('li'),b=mk('button',title);if(child)li.className='child';
    b.setAttribute('aria-selected',String(hit));b.onclick=()=>{if(!isFlat){selected=k;draw();}};li.append(b);list.append(li);
  }
  add(s.active,(isFlat?'▧ ':'◇ ')+s.active,isFlat);
  if(!isFlat)for(const k of Object.keys(doc.nodes))add(k,`▸ ${k}`,k===selected,true);
  const track=el('track');track.replaceChildren();
  for(let i=0;i<=model.timeline.length;i++){
    const b=mk('button',i===0?'00 Base':`${String(i).padStart(2,'0')} ${sheets[current].labels[i]??'Edição'}`);
    b.setAttribute('aria-current',i===model.cursor?'step':'false');
    if(i===model.cursor)b.classList.add('active');
    b.onclick=()=>{while(model.cursor>i)model.undo();while(model.cursor<i)model.redo();draw();};
    track.append(b);
  }
  const assets=el('asset-grid');assets.replaceChildren();
  for(const [name,d] of Object.entries(s.documents)){
    if(d.type!=='MossCanvas')continue;
    const b=mk('button'),c=mk('canvas');
    c.width=d.w;c.height=d.h;c.getContext('2d').putImageData(new ImageData(Uint8ClampedArray.from(d.rgba),d.w,d.h),0,0);
    b.append(c,mk('span',name));b.onclick=()=>update('Asset',[{op:'workspace',workspace:'2d',active:name}]);assets.append(b);
  }
  projection();text('status',`${sheets[current].name} · ${s.workspace} · revisão ${model.cursor}`);
}
function workspace(v){
  const {s}=rx(),a=Object.keys(s.documents).find(k=>s.documents[k].type===(v==='2d'?'MossCanvas':'MossGraph'));
  if(!a)throw Error('Este projeto não contém documento para o workspace.');
  selected=null;update('Workspace',[{op:'workspace',workspace:v,active:a}]);
}
function addSheet(name,doc){sheets.push({name:name.slice(0,60),model:new MossCreative.Studio(doc),labels:[]});current=sheets.length-1;selected=null;draw();}
function pixel(x,y){
  const {s}=rx(),a=(el('color').value.slice(1).match(/../g)||[]).map(k=>parseInt(k,16));
  update('Pixel',[{op:'pixel',doc:s.active,x,y,rgba:[...a,255]}]);
}
function fields(updates){
  const {s}=rx(),node=selectNode();
  const edits=Object.entries(updates).filter(([key])=>Object.hasOwn(node,key)||['rx','ry','rz','sx','sy','sz'].includes(key)).map(([key,value])=>
    ({op:'field',doc:s.active,node:selected,key,value}));
  update('Transformar',edits);
}
el('sample').onclick=guarded(async()=>{
  const q=await fetch(head);if(!q.ok)throw Error('Projeto de exemplo indisponível.');addSheet('Ronda Neon',await q.json());
});
el('files').onchange=guarded(async()=>{
  for(const f of el('files').files){
    if(f.size>1048576)throw Error('Documento excede o limite.');
    addSheet(f.name.replace(/\.json$/i,''),JSON.parse(await f.text()));
  }
});
workButtons.forEach(b=>b.onclick=guarded(()=>workspace(b.dataset.work)));
el('brush').onclick=()=>choose('brush');el('move').onclick=()=>choose('move');el('depth').onclick=()=>choose('depth');
el('undo').onclick=()=>{m().undo();draw();};el('redo').onclick=()=>{m().redo();draw();};
el('grid').onclick=()=>{const hidden=el('viewport').classList.toggle('no-grid');press(el('grid'),!hidden);};
el('dock').onclick=()=>ui.dataset.dock=ui.dataset.dock==='right'?'left':'right';
el('apply').onclick=guarded(()=>{
  const {doc}=rx(),x=+el('x').value,y=+el('y').value;
  if(doc.type==='MossCanvas')pixel(x,y);else fields({x,y,z:+el('z').value});
});
function pointer(e){
  const b=el('preview').getBoundingClientRect();
  return [Math.floor((e.clientX-b.x)/b.width*el('preview').width), Math.floor((e.clientY-b.y)/b.height*el('preview').height)];
}
el('preview').onpointerdown=guarded(e=>{
  if(!m()||e.button!==0)return;
  drag=pointer(e);el('preview').setPointerCapture(e.pointerId);
});
el('preview').onpointerup=guarded(e=>{
  if(!drag)return;
  const [x,y]=pointer(e),[u,v]=drag;drag=null;
  if(tool==='brush'){pixel(x,y);return;}
  const g=selectNode();
  if(!g||!['move','plane3d'].includes(g.kind)||x===u&&y===v)return;
  if(tool==='depth')fields({z:Math.min(128,Math.max(-128,g.z+v-y))});
  else fields({x:Math.min(128,Math.max(-128,g.x+x-u)),y:Math.min(128,Math.max(-128,g.y+y-v))});
});
el('preview').onpointercancel=()=>{drag=null;};
el('shortcut').value=localStorage.getItem('mossrail-tool-shortcut')||'g';
el('shortcut').onchange=()=>{
  const x=el('shortcut').value.toLowerCase();
  if(/^[a-z]$/.test(x)){localStorage.setItem('mossrail-tool-shortcut',x);text('status','Atalho salvo.');}
  else{el('shortcut').value=localStorage.getItem('mossrail-tool-shortcut')||'g';text('status','Escolha uma letra.');}
};
window.addEventListener('keydown',e=>{
  if(!m()||['INPUT','SELECT','TEXTAREA'].includes(e.target.tagName))return;
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'){
    e.preventDefault();if(e.shiftKey)m().redo();else m().undo();draw();
  }else if(!e.ctrlKey&&!e.metaKey&&e.key.toLowerCase()===el('shortcut').value&&!el('depth').disabled){
    e.preventDefault();choose(tool==='depth'?'move':'depth');
  }
});
el('detach').onclick=guarded(()=>{
  if(floating&&!floating.closed){floating.focus();return;}
  if(channel)channel.close();
  const nonce=Array.from(crypto.getRandomValues(new Uint32Array(4)),x=>x.toString(16).padStart(8,'0')).join('');
  channel=new BroadcastChannel('mossrail-preview-'+nonce);
  channel.onmessage=e=>{if(e.data==='ready')projection();};
  floating=window.open('floating.html#'+nonce,'_blank','popup,width=720,height=520');
  if(!floating)throw Error('O navegador bloqueou a segunda janela.');
});
draw();
