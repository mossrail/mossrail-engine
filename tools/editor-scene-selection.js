/* Mossrail editor selection tools. Session state is intentionally not scene data. */
(() => {
 'use strict';
 const kinds=[['all','Todos os nós'],['root','Raízes'],['sprite','Sprites'],['collider','Colisores 2D'],
  ['animated','Animados'],['empty','Sem sprite, colisor ou animação']];
 const owned=(map,id)=>map&&Object.hasOwn(map,id)?map[id]:undefined;
 function hasKind(doc,node,kind){
  const sprite=owned(doc.visual?.sprites,node.id), track=owned(doc.visual?.motion?.tracks,node.id);
  switch(kind){
   case 'root':return node.parent===null;
   case 'sprite':return !!sprite;
   case 'collider':return !!node.collider2d;
   case 'animated':return (sprite?.frames??0)>1||!!track?.length;
   case 'empty':return !sprite&&!node.collider2d&&!track?.length;
   default:return true;
  }
 }
 function selectBounds(node,doc,results,project){
  const m=results.world.get(node.id),origin=project(m[4],m[5]);
  const sprite=owned(doc.visual?.sprites,node.id), collider=results.physics.get(node.id)?.box;
  const boxes=[];
  if(sprite){
   const x=-sprite.pivot[0],y=-sprite.pivot[1],r=x+sprite.frame_width,b=y+sprite.frame_height;
   const corners=[[x,y],[r,y],[x,b],[r,b]].map(([u,v])=>project(m[0]*u+m[2]*v+m[4],m[1]*u+m[3]*v+m[5]));
   boxes.push([Math.min(...corners.map(p=>p[0])),Math.min(...corners.map(p=>p[1])),
               Math.max(...corners.map(p=>p[0])),Math.max(...corners.map(p=>p[1]))]);
  }
  if(collider){
   const [x,y,w,h]=collider, a=project(x,y),b=project(x+w,y+h);
   boxes.push([Math.min(a[0],b[0]),Math.min(a[1],b[1]),Math.max(a[0],b[0]),Math.max(a[1],b[1])]);
  }
  if(!boxes.length)boxes.push([origin[0],origin[1],origin[0],origin[1]]);
  return boxes;
 }
 const overlaps=(a,b)=>a[0]<=b[2]&&a[2]>=b[0]&&a[1]<=b[3]&&a[3]>=b[1];
 function element(tag,attrs={},text=''){
  const node=document.createElement(tag);
  for(const [key,value] of Object.entries(attrs))node.setAttribute(key,value);
  if(text)node.textContent=text;
  return node;
 }
 function connect({canvas,mount,before,model,project,allowRegion,replaceSelection,refresh,status}){
  const locked=new Set(),hidden=new Set(),isolated=new Set();
  let cached=null,cache=null,region=false,gesture=null;
  const panel=element('div',{class:'mrss-tools',role:'group','aria-label':'Seleção e visibilidade'});
  const selector=element('select',{id:'mrss-kind','aria-label':'Tipo de nó para seleção'});
  for(const [value,name] of kinds)selector.append(element('option',{value},name));
  const button=(id,text,pressed=false)=>element('button',{id:'mrss-'+id,type:'button',...(pressed?{'aria-pressed':'false'}:{})},text);
  const byType=button('by-type','Selecionar tipo'), dragBox=button('region','Selecionar região',true),
        viewOnly=button('isolate','Isolar seleção',true), hide=button('hide','Ocultar seleção',true),
        lock=button('lock','Bloquear seleção',true), resetView=button('reset','Limpar filtros');
  const first=element('div',{class:'mrss-row'}), second=element('div',{class:'mrss-row'});
  first.append(selector,byType,dragBox);second.append(viewOnly,hide,lock,resetView);
  const readout=element('p',{id:'mrss-status',role:'status','aria-live':'polite'});
  panel.append(first,second,readout);mount.insertBefore(panel,before);
  const frame=element('div',{class:'mrss-region',hidden:'','aria-hidden':'true'});
  canvas.parentElement.append(frame);
  const dirty=()=>{cached=null};
  function masks(results){
   if(cached===results)return cache;
   const live=new Set(results.table.keys());
   for(const set of [locked,hidden,isolated])for(const id of set)if(!live.has(id))set.delete(id);
   const hiddenMask=new Set(), lockedMask=new Set(), isolateMask=new Set(), immovable=new Set();
   for(const [node] of results.order){
    if(locked.has(node.id)||lockedMask.has(node.parent)){lockedMask.add(node.id);immovable.add(node.id)}
    if(hidden.has(node.id)||hiddenMask.has(node.parent))hiddenMask.add(node.id);
    if(isolated.has(node.id)||isolateMask.has(node.parent))isolateMask.add(node.id);
   }
   for(let i=results.order.length-1;i>=0;i--){
    const [node]=results.order[i];
    if(node.parent!==null&&immovable.has(node.id))immovable.add(node.parent);
   }
   cached=results;cache={hiddenMask,lockedMask,isolateMask,immovable};
   return cache;
  }
  function visible(id){
   const {results}=model();if(!results)return true;
   const {hiddenMask,isolateMask}=masks(results);
   return !hiddenMask.has(id)&&(!isolated.size||isolateMask.has(id));
  }
  function pickable(id){return visible(id)&&!masks(model().results).lockedMask.has(id)}
  function canDrag(id){return !masks(model().results).immovable.has(id)}
  function flags(id){
   const {hiddenMask,lockedMask}=masks(model().results);
   return {hidden:hiddenMask.has(id),locked:lockedMask.has(id),outside:!visible(id)&&!hiddenMask.has(id)};
  }
  function decorate(row,id){
   const f=flags(id);
   const entries=[['hidden',f.hidden,'Oculto'],['locked',f.locked,'Bloqueado'],['outside',f.outside,'Fora do isolamento']];
   const names=[];
   for(const [key,on,title] of entries){
    row.toggleAttribute('data-mrss-'+key,on);
    if(on)names.push(title);
   }
   if(names.length){
    const badge=element('span',{class:'mrss-badge'},names.join(' · '));
    row.append(badge);
   }
  }
  function setDisabled(form,ids=model().chosen){
   if(!form)return;
   const active=ids.some(id=>flags(id).locked), move=ids.some(id=>!canDrag(id));
   // The host sets its ordinary disabled rules before calling us. Only controls
   // changed by this module will be re-enabled by clearDisabled().
   for(const field of form.querySelectorAll('button,input,select')){
    if((active&&field.id!=='collider-undo')||(move&&['x','y','rotation','sx','sy','parent','remove'].includes(field.id))){
     if(!field.disabled){field.disabled=true;field.dataset.mrssDisabled='1'}
    }
   }
  }
  function clearDisabled(form){
   if(!form)return;
   for(const field of form.querySelectorAll('[data-mrss-disabled]')){field.disabled=false;delete field.dataset.mrssDisabled}
  }
  function sync(){
   const {chosen,results}=model();if(!results)return;
   const f=masks(results);
   const selected=chosen.length>0;
   const onlyHidden=selected&&chosen.every(id=>f.hiddenMask.has(id));
   const onlyLocked=selected&&chosen.every(id=>f.lockedMask.has(id));
   hide.disabled=lock.disabled=!selected;
   viewOnly.disabled=!selected&&!isolated.size;
   resetView.disabled=!hidden.size&&!isolated.size&&selector.value==='all'&&!region;
   hide.textContent=onlyHidden?'Mostrar seleção':'Ocultar seleção';
   lock.textContent=onlyLocked?'Desbloquear seleção':'Bloquear seleção';
   viewOnly.textContent=isolated.size?'Sair do isolamento':'Isolar seleção';
   hide.setAttribute('aria-pressed',String(onlyHidden));lock.setAttribute('aria-pressed',String(onlyLocked));
   viewOnly.setAttribute('aria-pressed',String(!!isolated.size));dragBox.setAttribute('aria-pressed',String(region));
   const summary=[chosen.length+' selecionado(s)'];
   if(f.hiddenMask.size)summary.push(f.hiddenMask.size+' oculto(s)');
   if(f.lockedMask.size)summary.push(f.lockedMask.size+' bloqueado(s)');
   if(isolated.size)summary.push('isolamento ativo');
   if(region)summary.push('arraste no palco · Shift soma');
   readout.textContent=summary.join(' · ');
  }
  function candidates(){
   const {doc,results}=model();
   return results.order.map(([node])=>node).filter(n=>pickable(n.id)&&hasKind(doc,n,selector.value));
  }
  function selectKind(){const ids=candidates().map(n=>n.id);replaceSelection(ids);status(ids.length+' nó(s) compatível(is) selecionado(s).')}
  byType.addEventListener('click',selectKind);
  selector.addEventListener('change',sync);
  function clearGesture(){
   if(gesture){
    const {id}=gesture;gesture=null;
    if(canvas.hasPointerCapture(id))canvas.releasePointerCapture(id);
   }
   frame.hidden=true;
  }
  function clearRegion(){region=false;clearGesture();canvas.removeAttribute('data-mrss-region')}
  function reset(){
   locked.clear();hidden.clear();isolated.clear();clearRegion();dirty();selector.value='all';
  }
  function rename(oldId,newId){
   if(!oldId||!newId||oldId===newId)return;
   for(const set of [hidden,isolated])if(set.delete(oldId))set.add(newId);
   dirty();
  }
  function toggle(branches,kind){
   const {chosen,results}=model(), f=masks(results), effective=kind==='hide'?f.hiddenMask:f.lockedMask;
   if(!chosen.length)return;
   const undo=chosen.every(id=>effective.has(id));
   if(undo){
    // Flags are inherited along a branch. Reveal/unlock the explicit roots
    // affecting the chosen nodes; selecting a parent does not erase flags on descendants.
    const pending=new Set(chosen);
    for(let i=results.order.length-1;i>=0;i--){
     const [node]=results.order[i];
     if(!pending.has(node.id))continue;
     branches.delete(node.id);if(node.parent!==null)pending.add(node.parent);
    }
   }else for(const id of chosen)branches.add(id);
   dirty();refresh();
   status(kind==='hide'?(undo?'Seleção revelada no editor.':'Seleção oculta no editor.'):
    (undo?'Seleção desbloqueada.':'Seleção bloqueada contra edição.'));
  }
  hide.addEventListener('click',()=>toggle(hidden,'hide'));lock.addEventListener('click',()=>toggle(locked,'lock'));
  viewOnly.addEventListener('click',()=>{
   const exit=!!isolated.size;
   if(exit)isolated.clear();else for(const id of model().chosen)isolated.add(id);
   dirty();refresh();status(exit?'Isolamento encerrado.':'Mostrando somente a seleção e seus descendentes.');
  });
  resetView.addEventListener('click',()=>{
   // Do not silently unlock nodes when clearing viewport filters.
   hidden.clear();isolated.clear();clearRegion();dirty();selector.value='all';refresh();status('Filtros de visualização limpos; bloqueios mantidos.');
  });
  dragBox.addEventListener('click',()=>{
   if(region)clearRegion();else{region=true;canvas.setAttribute('data-mrss-region','');canvas.focus({preventScroll:true})}
   sync();
  });
  function local(event){
   const b=canvas.getBoundingClientRect();
   return [Math.max(0,Math.min(b.width,event.clientX-b.left)),Math.max(0,Math.min(b.height,event.clientY-b.top))];
  }
  function rect(a,b){return [Math.min(a[0],b[0]),Math.min(a[1],b[1]),Math.max(a[0],b[0]),Math.max(a[1],b[1])]}
  function consume(event){event.preventDefault();event.stopImmediatePropagation()}
  function paintRegion(event){
   const b=local(event),r=rect(gesture.start,b),canvasBox=canvas.getBoundingClientRect(),host=canvas.parentElement.getBoundingClientRect();
   frame.hidden=false;frame.style.left=(canvasBox.left-host.left+r[0])+'px';frame.style.top=(canvasBox.top-host.top+r[1])+'px';
   frame.style.width=(r[2]-r[0])+'px';frame.style.height=(r[3]-r[1])+'px';
   return r;
  }
  canvas.addEventListener('pointerdown',event=>{
   if(!region||!allowRegion()||!event.isPrimary||event.button!==0||gesture)return;
   gesture={id:event.pointerId,start:local(event),merge:event.shiftKey||event.ctrlKey||event.metaKey};
   try{canvas.setPointerCapture(event.pointerId)}catch{}
   consume(event);paintRegion(event);
  },true);
  canvas.addEventListener('pointermove',event=>{
   if(gesture?.id!==event.pointerId)return;
   consume(event);paintRegion(event);
  },true);
  canvas.addEventListener('pointerup',event=>{
   if(gesture?.id!==event.pointerId)return;
   consume(event);const r=paintRegion(event),add=gesture.merge;
   clearGesture();
   if(r[2]-r[0]<3||r[3]-r[1]<3)return;
   if(!allowRegion()){clearRegion();sync();return}
   const {doc,results,chosen}=model();
   const hits=candidates().filter(n=>selectBounds(n,doc,results,project).some(box=>overlaps(box,r))).map(n=>n.id);
   replaceSelection(add?[...new Set([...chosen,...hits])]:hits);status(hits.length+' nó(s) encontrado(s) na região.');
  },true);
  for(const eventName of ['pointercancel','lostpointercapture'])canvas.addEventListener(eventName,event=>{
   if(gesture?.id===event.pointerId){consume(event);clearGesture();}
  },true);
  canvas.addEventListener('keydown',event=>{
   if(event.key==='Escape'&&region){consume(event);clearRegion();sync();}
  });
  function branchFlags(source){
   const nodes=new Map(source.nodes.map(node=>[node.id,node])),memo=new Map();
   for(const id of nodes.keys()){
    if(memo.has(id))continue;
    const chain=[];let at=id;
    while(at!==null&&!memo.has(at)){chain.push(at);at=nodes.get(at).parent}
    let protect=at!==null&&memo.get(at);
    for(let i=chain.length-1;i>=0;i--){const node=chain[i];protect=protect||locked.has(node);memo.set(node,protect);}
   }
   return {nodes,memo};
  }
  function guard(beforeDoc,beforeResults,afterDoc,afterResults){
   if(!locked.size)return;
   // Both documents have already passed the host validator (unique, existing
   // parents and no cycles). Compare model data separately from world transforms.
   const before=branchFlags(beforeDoc), after=branchFlags(afterDoc);
   const same=(a,b)=>a===b||JSON.stringify(a)===JSON.stringify(b);
   const visual=doc=>doc.visual;
   const forbid=()=>{throw Error('Edição recusada: a operação afeta um nó bloqueado. Desbloqueie antes de editar.')};
   for(const [id,protectedBefore] of before.memo){
    if(!protectedBefore)continue;
    if(!same(before.nodes.get(id),after.nodes.get(id))||
       !same(beforeResults.world.get(id),afterResults.world.get(id))||
       !same(owned(visual(beforeDoc)?.sprites,id),owned(visual(afterDoc)?.sprites,id))||
       !same(owned(visual(beforeDoc)?.motion?.tracks,id),owned(visual(afterDoc)?.motion?.tracks,id)))forbid();
   }
   for(const [id,protectedAfter] of after.memo)if(protectedAfter&&!before.memo.get(id))forbid();
  }
  return Object.freeze({visible,pickable,canDrag,flags,decorate,setDisabled,clearDisabled,sync,reset,rename,guard});
 }
 Object.defineProperty(globalThis,'MossrailSceneSelection',{value:Object.freeze({connect})});
})();
