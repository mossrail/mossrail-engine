/* Oficina Web: model-driven focus and modal choice controls; skins and labels belong to the game. */
((root)=>{
'use strict';
function index(key,i,count,{columns=1,horizontal=false,boundaries=true}={}){
 if(!Number.isInteger(i)||i<0||i>=count||count<1)return null;
 const offsets={ArrowUp:-columns,ArrowDown:columns};
 if(horizontal){offsets.ArrowLeft=-1;offsets.ArrowRight=1;}
 if(boundaries&&key==='Home')return 0;
 if(boundaries&&key==='End')return count-1;
 if(!Object.hasOwn(offsets,key))return null;
 return ((i+offsets[key])%count+count)%count;
}
function modalChoices({dialog,list,close,grid=()=>1,active=()=>true,onReturn=()=>{}}){
 let session=null;
 function dismiss(){if(dialog.open)dialog.close();}
 function open({opener,values,selected,make,choose}){
  if(dialog.open||session||!values.length)return false;
  const items=values.map((value,i)=>{
   const option=make(value,i,i===selected);
   option.addEventListener('click',()=>{
    if(!session||session.items!==items)return;
    session.chosen=value;choose(value,i);dismiss();
   });
   return option;
  });
  session={opener,items,chosen:undefined};
  list.replaceChildren(...items);
  dialog.showModal();
  opener.setAttribute('aria-expanded','true');
  (items[selected]||items[0]).focus();
  return true;
 }
 list.addEventListener('keydown',e=>{
  if(!session)return;
  const {items}=session,columns=grid(),i=items.indexOf(dialog.ownerDocument.activeElement);
  const next=index(e.key,i,items.length,{columns,horizontal:columns>1});
  if(next!==null){e.preventDefault();items[next].focus();}
 });
 close.addEventListener('click',dismiss);
 dialog.addEventListener('click',e=>{
  if(e.target!==dialog)return;
  const r=dialog.getBoundingClientRect();
  if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)dismiss();
 });
 dialog.addEventListener('close',()=>{
  if(!session)return;
  const {opener,chosen}=session;session=null;
  opener.setAttribute('aria-expanded','false');
  if(active()){opener.focus({preventScroll:true});onReturn(opener,chosen);}
 });
 return Object.freeze({open,dismiss});
}
// One hash routed surface. Containers, entry names, messaging and style are injected.
function panels(host,{views,actions,home,historyKey,before=()=>{},after=()=>{},cue=()=>{},blocked=()=>false,focusTitle}){
 const byName=new Map(views.map(view=>[view.dataset.screen,view]));
 const returnFocus=new Map();
 let current=home;
 if(!byName.has(home))throw new TypeError('Navigation home is missing');
 function show(moveFocus){
  const id=host.location.hash.slice(1),next=byName.has(id)?id:home;
  if(next===current&&moveFocus)return;
  const from=current;
  before({from,next});
  for(const [name,node] of byName)node.hidden=name!==next;
  const view=byName.get(next);
  if(moveFocus||next!==home){
   const restore=next===home&&returnFocus.get(from);
   (restore||focusTitle?.(view)||view.querySelector('h1'))?.focus({preventScroll:true});host.scrollTo(0,0);
  }
  current=next;after({from,next,view});
 }
 function back(){
  const history=host.history;
  if(history?.state?.[historyKey])history.back();
  else if(history?.replaceState){history.replaceState(null,'','#'+home);show(true);}
  else host.location.hash=home;
 }
 const moved=()=>show(true);
 host.addEventListener('hashchange',moved);host.addEventListener('popstate',moved);
 for(const control of actions)control.addEventListener('click',event=>{
  if(event.defaultPrevented||event.button!==0||event.ctrlKey||event.altKey||event.metaKey||event.shiftKey)return;
  const dest=control.dataset.open;
  if(dest===home){event.preventDefault();cue('back');back();return;}
  if(current===home){
   returnFocus.set(dest,control);
   if(host.history?.pushState){
    event.preventDefault();host.history.pushState({[historyKey]:true},'','#'+dest);show(true);
   }
  }
  cue('confirm');
 });
 host.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&current!==home&&!e.defaultPrevented&&!blocked()){
   e.preventDefault();cue('back');back();
  }
 });
 return Object.freeze({start:()=>show(false)});
}
// Native modal lifetime; game content, return actions and explicit focus are injected.
function dialogPort(node,{beforeOpen,afterOpen,afterClose,initialFocus,restoreFocus=false}={}){
 let origin=null,serial=0,closed=0;
 function open(options={}){
  if(!node||node.open||typeof node.showModal!=='function')return false;
  if(beforeOpen?.(options)===false)return false;
  origin=options.opener??node.ownerDocument?.activeElement??null;
  node.returnValue='';
  node.showModal();serial++;
  afterOpen?.(options);
  const target=typeof initialFocus==='function'?initialFocus():initialFocus;
  target?.focus({preventScroll:true});
  return true;
 }
 function dismiss(value){
  if(!node.open)return false;
  if(value===undefined)node.close();else node.close(value);
  return true;
 }
 node.addEventListener('close',()=>{
  if(closed===serial||node.open)return;
  closed=serial;
  const old=origin;origin=null;
  afterClose?.(node.returnValue);
  if(restoreFocus&&old?.isConnected)old.focus({preventScroll:true});
 });
 return Object.freeze({open,dismiss,get active(){return !!node.open;}});
}
// Keyboard and pointer pan/zoom share the same normalized viewport coordinates.
function viewport({surface,picture,controls,home=[.5,.5],zoom=[1,2],panStep=45,changed=()=>{}}){
 let level=zoom[0];
 const center=()=>[(surface.scrollLeft+surface.clientWidth/2)/(picture.offsetWidth||1),
                    (surface.scrollTop+surface.clientHeight/2)/(picture.offsetHeight||1)];
 function panTo(x,y){
  surface.scrollTo(Math.max(0,x*picture.offsetWidth-surface.clientWidth/2),
                   Math.max(0,y*picture.offsetHeight-surface.clientHeight/2));
 }
 function scale(next){
  if(!zoom.includes(next))return false;
  const [x,y]=level>zoom[0]?center():home;
  level=next;surface.dataset.scale=String(level);
  for(const control of controls())control.setAttribute('aria-pressed',String(+control.dataset.mapScale===level));
  if(level>zoom[0])panTo(x,y);else surface.scrollTo(0,0);
  changed(level);return true;
 }
 surface.addEventListener('keydown',e=>{
  const offsets={ArrowLeft:[-panStep,0],ArrowRight:[panStep,0],ArrowUp:[0,-panStep],ArrowDown:[0,panStep]};
  if(level>zoom[0]&&Object.hasOwn(offsets,e.key)){e.preventDefault();surface.scrollBy(...offsets[e.key]);}
 });
 return Object.freeze({scale,panTo});
}
// Disposable confirmation, with the accessible fallback confined to this platform adapter.
function confirmSurface({host,doc,dialog,cancel,accept,backdrop,blocked,origin,onAccept,active}){
 let closed=false,shade,wasInert,allowed=false;
 function dispose(){
  if(closed)return;
  closed=true;host.removeEventListener('hashchange',navigate);
  shade?.remove();dialog.remove();
  if(shade&&blocked)blocked.inert=wasInert;
  if(allowed){onAccept();return;}
  if(active())origin()?.focus({preventScroll:true});
 }
 function dismiss(confirmed=false){
  allowed=confirmed;
  if(typeof dialog.close==='function'&&!shade)dialog.close();
  dispose();
 }
 function navigate(){if(!active())dismiss();}
 cancel.addEventListener('click',()=>dismiss());accept.addEventListener('click',()=>dismiss(true));
 dialog.addEventListener('cancel',e=>{e.preventDefault();dismiss();});
 dialog.addEventListener('close',dispose);
 dialog.addEventListener('click',e=>{if(e.target===dialog)dismiss();});
 dialog.addEventListener('keydown',e=>{
  if(!shade)return;
  if(e.key==='Escape'){e.preventDefault();dismiss();}
  if(e.key==='Tab'){e.preventDefault();(doc.activeElement===cancel?accept:cancel).focus();}
 });
 doc.body.append(dialog);
 if(typeof dialog.showModal==='function')dialog.showModal();
 else{
  shade=backdrop();shade.setAttribute('aria-hidden','true');shade.addEventListener('click',()=>dismiss());
  doc.body.append(shade);dialog.setAttribute('open','');dialog.dataset.fallback='true';
  if(blocked){wasInert=!!blocked.inert;blocked.inert=true;}
 }
 host.addEventListener('hashchange',navigate);
 cancel.focus({preventScroll:true});
}
const api=Object.freeze({index,modalChoices,panels,dialogPort,viewport,confirmSurface});
if(typeof module==='object'&&module.exports)module.exports=api;else root.OficinaUI=api;
})(typeof window==='object'?window:globalThis);
