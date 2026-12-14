(()=>{'use strict';
const KEY='mossrail-editor-workspaces-v1', MAX_LAYOUTS=12;
const slotDefaults={hierarchy:'left',inspector:'right','project-dock':'bottom'};
const labels={hierarchy:'Hierarquia',inspector:'Inspetor','project-dock':'Projeto',palco:'Palco'};
const dockOptions={left:'Esquerda',right:'Direita',bottom:'Inferior'};
const ids=Object.keys(labels),themes={original:'Original',graphite:'Grafite',contrast:'Alto contraste'};
const initial=()=>({theme:'original',slots:{...slotDefaults},floating:{}});

function elem(tag,text,attrs={}){
 const node=document.createElement(tag);
 for(const [k,v] of Object.entries(attrs))node.setAttribute(k,v);
 if(text)node.textContent=text;
 return node;
}
function button(text,attrs={}){return elem('button',text,{type:'button',...attrs});}
function allowedName(s){return typeof s==='string'&&s===s.trim()&&s.length>0&&s.length<=48&&!/[\u0000-\u001f\u007f]/.test(s);}
function point(p){return p && [p.x,p.y].every(n=>typeof n==='number'&&Number.isFinite(n)&&Math.abs(n)<=10000);}
function layout(v){
 const out=initial();
 if(typeof v?.theme==='string' && Object.hasOwn(themes,v.theme))out.theme=v.theme;
 const sideIds=Object.keys(slotDefaults);
 if(v?.slots && sideIds.every(k=>typeof v.slots[k]==='string'&&Object.hasOwn(dockOptions,v.slots[k]))&&
     new Set(sideIds.map(k=>v.slots[k])).size===3){
  for(const k of sideIds)out.slots[k]=v.slots[k];
 }
 for(const k of ids){
  if(v?.floating && Object.hasOwn(v.floating,k) && point(v.floating[k]))
   out.floating[k]={x:v.floating[k].x,y:v.floating[k].y};
 }
 return out;
}
function restore(){
 let raw='';
 try{raw=localStorage.getItem(KEY)||'';}catch{}
 let parsed;
 try{parsed=raw.length<=20000?JSON.parse(raw):null;}catch{}
 let saved=[],found=new Set();
 for(const entry of (Array.isArray(parsed?.saved)?parsed.saved.slice(0,MAX_LAYOUTS):[])){
  if(!allowedName(entry?.name)||found.has(entry.name))continue;
  found.add(entry.name);
  saved.push({name:entry.name,layout:layout(entry.layout)});
 }
 return {active:layout(parsed?.active),saved};
}
function init(){
 const columns=document.querySelector('.columns'),nav=document.querySelector('.file-menu');
 const source=document.querySelector('#palco canvas');
 const panels=Object.fromEntries(ids.map(id=>[id,document.getElementById(id)]));
 if(!columns||!nav||!source||ids.some(id=>panels[id]?.parentNode!==columns)||document.getElementById('mr-ws-open'))return;

 const narrow=window.matchMedia('(min-width:641px) and (min-height:481px)');
 const order=Array.from(columns.children);
 const {active:original,saved}=restore();
 let active=original,windows={},orderTop=21,mirror=null,mirrorFrame=0;
 const overlay=elem('div','',{id:'mr-ws-overlay'});
 document.body.append(overlay);
 const placeholder=elem('section','',{id:'mr-ws-stage-empty',class:'panel',hidden:''});
 placeholder.append(elem('p','O Palco está flutuando nesta janela.'));
 const restoreStage=button('Fixar o Palco');
 placeholder.append(restoreStage);
 columns.insertBefore(placeholder,panels.palco);

 const dialog=elem('dialog','',{id:'mr-ws-dialog','aria-labelledby':'mr-ws-title'});
 const header=elem('div','',{class:'mr-ws-titlebar'});
 header.append(elem('h2','Layout do editor',{id:'mr-ws-title'}));
 const close=button('Fechar');header.append(close);dialog.append(header);
 const content=elem('div','',{class:'mr-ws-content'});
 const help=elem('p','Encaixe ou solte painéis sem alterar a cena. Em tela pequena, os painéis voltam a encaixar.',{class:'muted'});
 content.append(help);
 const control={};
 function selectRow(title,field){
  const wrapper=elem('label',title,{class:'mr-ws-field'});
  wrapper.append(field);content.append(wrapper);
 }
 const theme=elem('select','',{id:'mr-ws-theme'});
 for(const [k,v] of Object.entries(themes))theme.append(elem('option',v,{value:k}));
 selectRow('Tema',theme);

 for(const id of ids){
  const select=elem('select','',{id:'mr-ws-place-'+id});
  if(id==='palco')select.append(elem('option','Centro',{value:'center'}));
  else for(const [k,v] of Object.entries(dockOptions))select.append(elem('option',v,{value:k}));
  select.append(elem('option','Flutuante',{value:'float'}));
  control[id]=select;selectRow(labels[id],select);
 }
 const reset=button('Restaurar layout original',{id:'mr-ws-reset'});
 const external=button('Espelhar Palco em janela',{id:'mr-ws-mirror'});
 const actions=elem('div','',{class:'mr-ws-actions'});
 actions.append(reset,external);content.append(actions);
 const library=elem('select','',{id:'mr-ws-library'});
 selectRow('Layouts salvos',library);
 const name=elem('input','',{id:'mr-ws-name',maxlength:'48',autocomplete:'off'});
 selectRow('Nome do layout',name);
 const commands=elem('div','',{class:'mr-ws-actions'});
 const save=button('Salvar / sobrescrever',{id:'mr-ws-save'});
 const apply=button('Carregar',{id:'mr-ws-load'});
 const remove=button('Excluir layout',{id:'mr-ws-delete'});
 commands.append(save,apply,remove);content.append(commands);
 const status=elem('p','',{id:'mr-ws-status',role:'status','aria-live':'polite'});
 content.append(status);dialog.append(content);document.body.append(dialog);
 let menu=Array.from(nav.querySelectorAll('details')).find(n=>n.querySelector('summary')?.textContent.trim()==='Ferramentas');
 let parent=menu?.querySelector('.menu-actions');
 if(!parent){
  menu=elem('details');menu.append(elem('summary','Ferramentas'));
  parent=elem('div','',{class:'menu-actions'});menu.append(parent);nav.append(menu);
 }
 const open=button('Layout do editor',{id:'mr-ws-open','aria-haspopup':'dialog'});parent.append(open);

 function message(s){status.textContent=s;}
 function persist(){
  try{localStorage.setItem(KEY,JSON.stringify({active,saved}));return true;}
  catch{return false;}
 }
 function position(id){
  const box=windows[id], p=active.floating[id];
  if(!box||!p)return;
  const size=box.getBoundingClientRect(), vw=document.documentElement.clientWidth, vh=innerHeight;
  const x=Math.min(Math.max(8,p.x),Math.max(8,vw-size.width-8));
  const y=Math.min(Math.max(8,p.y),Math.max(8,vh-size.height-8));
  box.style.left=x+'px';box.style.top=y+'px';
 }
 function roundedPos(id,box){
  const {left:x,top:y}=box.getBoundingClientRect();
  active.floating[id]={x:Math.round(x),y:Math.round(y)};
 }
 function raise(box){
  // Preserve bounded CSS z-index while allowing active windows to overlap.
  if(orderTop>=60){
   orderTop=21;
   for(const panel of Object.values(windows).sort((a,b)=>Number(a.style.zIndex)-Number(b.style.zIndex)))
    panel.style.zIndex=String(++orderTop);
  }
  box.style.zIndex=String(++orderTop);
 }
 function slots(id,value){
  delete active.floating[id];
  if(id==='palco'||!Object.hasOwn(dockOptions,value))return;
  const previous=active.slots[id], other=Object.keys(active.slots).find(k=>active.slots[k]===value);
  if(other)active.slots[other]=previous;
  active.slots[id]=value;
 }
 function dock(id){
  slots(id,active.slots[id]);paint();
  if(!persist())message('Armazenamento indisponível; layout só nesta sessão.');
 }
 function attachFloat(id){
  if(windows[id])return;
  const box=elem('section','',{class:'mr-ws-float','data-mr-float':id,'aria-label':labels[id]+' flutuante'});
  const bar=elem('div','',{class:'mr-ws-drag',tabindex:'0',
   'aria-label':'Mover '+labels[id]+' com as setas ou arrastar',
   title:'Arraste ou use as setas para mover'});
  bar.append(elem('strong',labels[id]));
  const fix=button('Fixar',{'aria-label':'Fixar '+labels[id]});
  bar.append(fix);box.append(bar,panels[id]);overlay.append(box);
  windows[id]=box;raise(box);
  box.addEventListener('focusin',()=>raise(box));
  box.addEventListener('pointerdown',()=>raise(box));
  let drag=null;
  fix.addEventListener('click',()=>{dock(id);menu.querySelector("summary").focus();});
  bar.addEventListener('pointerdown',e=>{
   if(e.button!==0||e.target.closest('button')||drag)return;
   const {left,top}=box.getBoundingClientRect();
   drag={id:e.pointerId,dx:e.clientX-left,dy:e.clientY-top};
   bar.setPointerCapture(e.pointerId);
   bar.focus({preventScroll:true});
  });
  bar.addEventListener('pointermove',e=>{
   if(!drag||drag.id!==e.pointerId)return;
   active.floating[id]={x:e.clientX-drag.dx,y:e.clientY-drag.dy};position(id);
  });
  function end(e){
   if(!drag||drag.id!==e.pointerId)return;
   drag=null;roundedPos(id,box);persist();
  }
  for(const evt of ['pointerup','pointercancel','lostpointercapture'])bar.addEventListener(evt,end);
  bar.addEventListener('keydown',e=>{
   if(e.target!==bar)return;
   const offsets={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]};
   if(!Object.hasOwn(offsets,e.key))return;
   e.preventDefault();
   const [dx,dy]=offsets[e.key], step=e.shiftKey?32:8;
   roundedPos(id,box);
   active.floating[id].x+=dx*step;active.floating[id].y+=dy*step;
   position(id);roundedPos(id,box);persist();
  });
 }
 function restorePanel(id){
  const box=windows[id];
  if(!box)return;
  const i=order.indexOf(panels[id]);
  const next=order.slice(i+1).find(n=>n.parentNode===columns);
  columns.insertBefore(panels[id],next||null);
  box.remove();delete windows[id];
 }
 function paint(){
  const custom=Object.keys(slotDefaults).some(k=>active.slots[k]!==slotDefaults[k]);
  columns.toggleAttribute('data-mr-dock-custom',custom);
  document.documentElement.dataset.mrWorkspaceTheme=active.theme;
  theme.value=active.theme;
  for(const id of ids){
   const desired=Object.hasOwn(active.floating,id);
   const actual=narrow.matches&&desired;
   if(id!=='palco')panels[id].dataset.mrDock=active.slots[id];
   control[id].value=desired?'float':(active.slots[id]||'center');
   // Float preferences remain saved but suspend on constrained layouts.
   control[id].querySelector('option[value="float"]').disabled=!narrow.matches;
   if(actual){attachFloat(id);position(id);}else restorePanel(id);
  }
  placeholder.hidden=!windows.palco;
 }
 function libraryView(selected){
  const previous=selected??library.value;
  library.replaceChildren(elem('option','Selecione um layout',{value:''}));
  for(const x of saved)library.append(elem('option',x.name,{value:x.name}));
  library.value=saved.some(x=>x.name===previous)?previous:'';
  apply.disabled=remove.disabled=!library.value;
 }
 open.addEventListener('click',()=>{
  menu.open=false;message('');libraryView();dialog.showModal();
 });
 close.addEventListener('click',()=>dialog.close());
 dialog.addEventListener('close',()=>menu.querySelector("summary").focus());
 dialog.addEventListener('keydown',e=>{
  if(e.key==='Enter'&&e.target===name){e.preventDefault();save.click();}
 });
 restoreStage.addEventListener('click',()=>dock('palco'));
 theme.addEventListener('change',()=>{
  if(!Object.hasOwn(themes,theme.value))return;
  active.theme=theme.value;paint();if(!persist())message('Tema só nesta sessão.');
 });
 for(const [id,s] of Object.entries(control))s.addEventListener('change',()=>{
  if(s.value==='float'&&narrow.matches){
   const r=panels[id].getBoundingClientRect();
   active.floating[id]={x:Math.round(r.left),y:Math.round(r.top)};
  }else if(s.value==='center'||Object.hasOwn(dockOptions,s.value)){
   slots(id,s.value);
  }
  paint();if(!persist())message('Layout só nesta sessão.');
 });
 reset.addEventListener('click',()=>{
  active=initial();paint();
  message(persist()?'Layout original ativado.':'Layout original ativo só nesta sessão.');
 });
 library.addEventListener('change',()=>{name.value=library.value;libraryView();});
 save.addEventListener('click',()=>{
  const key=name.value.trim(),index=saved.findIndex(x=>x.name===key);
  if(!allowedName(key)){message('Informe um nome com até 48 caracteres.');return;}
  if(index<0&&saved.length>=MAX_LAYOUTS){message('Limite de 12 layouts. Exclua um antes de salvar outro.');return;}
  if(index>=0)saved[index]={name:key,layout:layout(active)};
  else saved.push({name:key,layout:layout(active)});
  libraryView(key);message(persist()?'Layout salvo.':'Layout salvo apenas nesta sessão.');
 });
 apply.addEventListener('click',()=>{
  const record=saved.find(x=>x.name===library.value);if(!record)return;
  active=layout(record.layout);paint();message(persist()?'Layout ativado.':'Layout ativo só nesta sessão.');
 });
 remove.addEventListener('click',()=>{
  const i=saved.findIndex(x=>x.name===library.value);if(i<0)return;
  saved.splice(i,1);name.value='';libraryView('');
  message(persist()?'Layout excluído.':'Layout removido só nesta sessão.');
 });
 narrow.addEventListener('change',paint);
 window.addEventListener('resize',()=>{for(const id of Object.keys(windows))position(id);});

 function closeMirror(){
  cancelAnimationFrame(mirrorFrame);
  try{if(mirror&&!mirror.closed)mirror.close();}catch{}
  mirror=null;
 }
 window.addEventListener('pagehide',closeMirror);
 external.addEventListener('click',()=>{
  try{if(mirror&&!mirror.closed){mirror.focus();return;}}catch{mirror=null;}
  let popup;
  try{popup=window.open('','','popup,width=800,height=570');}catch{}
  if(!popup){message('A janela foi bloqueada. Permita pop-ups para espelhar o Palco.');return;}
  mirror=popup;
  try{
   const doc=popup.document;
   doc.title='Mossrail · Palco espelhado';doc.documentElement.lang='pt-BR';
   const heading=doc.createElement('p'),can=doc.createElement('canvas');
   heading.textContent='Palco espelhado · somente leitura';
   heading.style.cssText='margin:0;padding:8px 12px;color:#eceaf8;';
   can.setAttribute('aria-label','Espelho somente leitura da cena');
   can.style.cssText='width:100%;height:100%;min-height:0;object-fit:contain;image-rendering:pixelated;';
   doc.body.style.cssText='margin:0;height:100vh;overflow:hidden;background:#141421;display:grid;grid-template-rows:auto minmax(0,1fr);font:14px system-ui;';
   doc.body.replaceChildren(heading,can);
   const ctx=can.getContext('2d');
   if(!ctx)throw Error('Canvas indisponível');
   const draw=()=>{
    try{
     if(!mirror||mirror.closed){mirror=null;return;}
     if(can.width!==source.width||can.height!==source.height){
      can.width=source.width;can.height=source.height;
     }
     ctx.clearRect(0,0,can.width,can.height);ctx.drawImage(source,0,0);
     mirrorFrame=requestAnimationFrame(draw);
    }catch{closeMirror();}
   };
   draw();message('Palco espelhado. Mova a janela pelo navegador até o outro monitor.');
  }catch{closeMirror();message('Não foi possível espelhar o Palco neste navegador.');}
 });
 libraryView();paint();
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init,{once:true});
else init();
})();
