(function(g){
'use strict';
const control='button,input,select,textarea,a[href],[role=tab],[tabindex]', modalSelector='dialog[open],[role=dialog]:not(dialog)';
const arrows={ArrowLeft:-1,ArrowUp:-1,ArrowRight:1,ArrowDown:1};
function install(root,options={}){
 const doc=root.ownerDocument,view=doc.defaultView;
 const state={modal:null,opener:null,last:null,drag:null,pointer:null,dir:0,a:false,b:false};
 const status=doc.createElement('span'); status.setAttribute('role','status');status.setAttribute('aria-live','polite');
 status.style.cssText='position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap';root.append(status);
 const handlers=[];const on=(n,e,f,o)=>{n.addEventListener(e,f,o);handlers.push([n,e,f,o]);};
 const visible=n=>n?.isConnected&&!n.closest('[hidden],[inert],[aria-hidden=true]')&&n.getClientRects().length&&view.getComputedStyle(n).visibility!=='hidden';
 const eligible=n=>visible(n)&&!n.matches(':disabled,[aria-disabled=true]');
 const focus=n=>{if(eligible(n))n.focus({preventScroll:true});};
 const list=(s,t=false)=>[...s.querySelectorAll(t?'[role=tab]':control)].filter(n=>eligible(n)&&(t||n.tabIndex>=0));
 const nearest=(n,s)=>{const e=n?.closest?.(s);return root.contains(e)?e:null;};
 const dragtarget=(n,s)=>{const e=nearest(n,s);return eligible(e)?e:null;};
 function refresh(){
  const modal=[...root.querySelectorAll(modalSelector)].filter(visible).pop()||null;
  if(modal===state.modal)return;
  const before=state.modal;state.modal=modal;
  if(modal){if(!before)state.opener=state.last;if(modal.tabIndex<0)modal.tabIndex=-1;focus(list(modal)[0]||modal);}
  else{focus(eligible(state.opener)?state.opener:list(root)[0]);state.opener=null;}
 }
 function clear(){if(state.drag){delete state.drag.dataset.uiGrabbed;state.drag=null;status.textContent='';}}
 function arm(node){clear();state.drag=node;node.dataset.uiGrabbed='true';status.textContent='Item selecionado: '+(node.getAttribute('aria-label')||node.textContent.trim().slice(0,80));}
 function drop(node){
  if(!state.drag||!node)return false;
  const source=state.drag,from=source.dataset.dragId,to=node.dataset.dropId;
  clear();
  if(from!==to&&options.onDrop){options.onDrop(from,to);status.textContent='Item movido.';}
  focus(eligible(source)?source:node);return true;
 }
 function dismiss(){
  if(state.drag){const source=state.drag;clear();focus(source);return true;}
  if(!state.modal)return false;
  const m=state.modal;if(options.onDismiss)options.onDismiss(m);else if(m.open&&m.close)m.close();else m.hidden=true;
  refresh();return true;
 }
 function move(dir,edge=0){
  const at=doc.activeElement,strip=nearest(at,'[role=tab]')?.closest('[role=tablist]'), nodes=strip?list(strip,true):list(state.modal||root);
  if(!nodes.length)return false;
  const i=nodes.indexOf(at), next=edge===1?nodes.length-1:edge===-1?0:i<0?(dir>0?0:nodes.length-1):(i+dir+nodes.length)%nodes.length;
  focus(nodes[next]);if(strip&&nodes[next]!==at)nodes[next].click();return true;
 }
 on(doc,'focusin',e=>{
  const open=[...root.querySelectorAll(modalSelector)].filter(visible).pop();
  if(state.modal&&open&&!state.modal.contains(e.target)){focus(list(state.modal)[0]||state.modal);return;}
  if(root.contains(e.target)&&!state.modal&&!open)state.last=e.target;
 });
 on(root,'click',e=>{if(!state.modal){const el=nearest(e.target,control);if(eligible(el))state.last=el;}},true);
 on(root,'keydown',e=>{
  if(e.defaultPrevented||e.altKey||e.ctrlKey||e.metaKey)return;
  if(e.key==='Escape'&&dismiss()){e.preventDefault();return;}
  if(e.key==='Tab'&&state.modal){
   const nodes=list(state.modal), first=nodes[0]||state.modal, last=nodes.at(-1)||first;
   if(!nodes.includes(doc.activeElement)||(e.shiftKey?doc.activeElement===first:doc.activeElement===last)){e.preventDefault();focus(e.shiftKey?last:first);}
   return;
  }
  const at=e.target;if(at.matches?.('input,select,textarea')||at.isContentEditable)return;
  if((e.key===' '||e.key==='Enter')&&drop(dragtarget(at,'[data-drop-id]'))){e.preventDefault();return;}
  if(e.key===' '&&options.onDrop){const source=dragtarget(at,'[data-drag-id]');if(source){e.preventDefault();if(!e.repeat)arm(source);return;}}
  if(Object.hasOwn(arrows,e.key)&&move(arrows[e.key]))e.preventDefault();
  if((e.key==='Home'||e.key==='End')&&nearest(at,'[role=tab]')&&move(1,e.key==='Home'?-1:1))e.preventDefault();
 });
 on(root,'pointerdown',e=>{
  if(!options.onDrop||e.button!==0||e.isPrimary===false)return;
  const node=dragtarget(e.target,'[data-drag-id]');if(node)state.pointer={node,id:e.pointerId,x:e.clientX,y:e.clientY};
 });
 on(doc,'pointerup',e=>{
  const p=state.pointer;if(!p||e.pointerId!==p.id)return;state.pointer=null;
  if(Math.hypot(e.clientX-p.x,e.clientY-p.y)<6)return;
  const to=dragtarget(doc.elementFromPoint(e.clientX,e.clientY)||e.target,'[data-drop-id]');if(to){arm(p.node);drop(to);}
 });
 on(doc,'pointercancel',e=>{if(state.pointer?.id===e.pointerId)state.pointer=null;});
 function getPads(){try{return options.getGamepads?options.getGamepads():view.navigator.getGamepads?.()||[];}catch{return [];}}
 function poll(pads=getPads()){
  const pad=Array.from(pads||[]).find(p=>p&&p.connected!==false);
  const down=i=>!!(pad?.buttons?.[i]?.pressed||(typeof pad?.buttons?.[i]==='number'&&pad.buttons[i]>.5));
  const x=pad?.axes?.[0]||0,y=pad?.axes?.[1]||0;
  const dir=down(14)||down(12)?-1:down(15)||down(13)?1:Math.max(Math.abs(x),Math.abs(y))>=.6?Math.sign(Math.abs(x)>=Math.abs(y)?x:y):0;
  const a=down(0),b=down(1);
  if(visible(root)&&(root.contains(doc.activeElement)||doc.activeElement===doc.body||state.modal)){
   if(dir&&dir!==state.dir)move(dir);
   if(a&&!state.a){const at=doc.activeElement;if(root.contains(at)&&eligible(at)){if(!drop(dragtarget(at,'[data-drop-id]')))at.click();}else focus(list(state.modal||root)[0]);}
   if(b&&!state.b)dismiss();
  }
  Object.assign(state,{dir,a,b});
 }
 let raf=0,alive=true;
 const schedule=()=>{if(!raf&&alive)raf=view.requestAnimationFrame(loop);};
 function loop(){raf=0;const pads=getPads();poll(pads);if(Array.from(pads||[]).some(Boolean))schedule();}
 on(view,'gamepadconnected',schedule);if(Array.from(getPads()||[]).some(Boolean))schedule();
 const observer=new view.MutationObserver(refresh);observer.observe(root,{subtree:true,childList:true,attributes:true,attributeFilter:['open','hidden','aria-hidden']});refresh();
 return {poll,refresh,destroy(){alive=false;observer.disconnect();if(raf)view.cancelAnimationFrame(raf);for(const [n,e,f,o] of handlers)n.removeEventListener(e,f,o);clear();status.remove();}};
}
g.MossrailGameUIInput=Object.freeze({install});
})(globalThis);
