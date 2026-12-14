'use strict';
const eps=1e-9, rad=Math.PI/180;
const len=(x,y)=>Math.hypot(x,y), dot=(u,v)=>u[0]*v[0]+u[1]*v[1];
function unit(x,y){const n=len(x,y);return n>eps?[x/n,y/n]:null}
function inv(m,x,y){
 if(!m)return [x,y];
 const [a,b,c,d]=m,det=a*d-b*c;
 return Math.abs(det)>eps?[(d*x-c*y)/det,(-b*x+a*y)/det]:null;
}
function linear(m){
 return m.slice(0,4);
}
function recover(p,a,b,local){
 const u=inv(p,...a),v=inv(p,...b);
 if(!u||!v)throw Error('O pai tem escala nula; não dá para editar no espaço global.');
 const x=len(...u),y=len(...v);
 if(x<eps||y<eps||Math.abs(dot(u,v))/x/y>1e-8)throw Error('Esse ajuste global criaria cisalhamento. Use o espaço local.');
 const sx=Math.sign(local.scale[0]||1)*x;
 const sy=(u[0]*v[1]-u[1]*v[0])/sx;
 const angle=Math.atan2(u[1]/sx,u[0]/sx)/rad;
 const turn=Math.round((local.rotation_degrees-angle)/360);
 return {...local,rotation_degrees:angle+turn*360,scale:[sx,sy]};
}
function transform(s,dx,dy){
 const {node,p,m,center,start,global,kind,axis,direction,zoom}=s;
 const l=node.local;
 if(kind==='move'){
  const d=dot([dx,dy],direction)/zoom, shift=inv(p,d*direction[0],d*direction[1]);
  if(!shift)throw Error('O pai tem escala nula; a posição não pode ser ajustada.');
  return {...l,position:[l.position[0]+shift[0],l.position[1]+shift[1]]};
 }
 if(kind==='rotate'){
  const u=[start[0]-center[0],start[1]-center[1]],v=[u[0]+dx,u[1]+dy];
  const a=global?u:inv(p,...u),b=global?v:inv(p,...v);
  if(!a||!b||len(...b)<eps)throw Error('Ângulo indefinido.');
  const d=Math.atan2(a[0]*b[1]-a[1]*b[0],dot(a,b));
  if(!global)return {...l,rotation_degrees:l.rotation_degrees+d/rad};
  const c=Math.cos(d),n=Math.sin(d),rot=(x,y)=>[c*x-n*y,n*x+c*y];
  const [i,j,k,o]=linear(m);
  return recover(p,rot(i,j),rot(k,o),l);
 }
 const i=axis==='x'?0:1,adjust=Math.max(.05,1+dot([dx,dy],direction)/54);
 if(!global){const scale=[...l.scale];scale[i]*=adjust;return {...l,scale}}
 const [a,b,c,d]=linear(m);
 return recover(p,i?[a,b*adjust]:[a*adjust,b],i?[c,d*adjust]:[c*adjust,d],l);
}
function install(api){
 const canvas=document.querySelector('#canvas'),controls=document.createElement('div');
 controls.className='scene-gizmo-controls';
 const mode=document.createElement('select'),space=document.createElement('select');
 mode.id='scene-gizmo-mode';space.id='scene-gizmo-space';
 mode.setAttribute('aria-label','Ferramenta de transformação');space.setAttribute('aria-label','Espaço da transformação');
 for(const [v,t] of [['off','Gizmos'],['move','Posição'],['rotate','Rotação'],['scale','Escala']])mode.add(new Option(t,v));
 space.add(new Option('Global','global'));space.add(new Option('Local','local'));space.disabled=true;
 controls.append(mode,space);document.querySelector('.workspace-tools').append(controls);
 const handles=[];
 let pending=null;
 for(const axis of ['x','y']){
  const h=document.createElement('button');h.type='button';h.className='scene-gizmo-handle';h.id='scene-gizmo-'+axis;h.dataset.axis=axis;h.hidden=true;
  canvas.after(h);handles.push(h);
  h.onpointerdown=e=>{
   if(e.button!==0||pending||!h.pose)return;
   pending={...h.pose,id:e.pointerId,start:[e.clientX,e.clientY]};
   h.setPointerCapture(e.pointerId);e.preventDefault();
  };
  h.onpointercancel=h.onlostpointercapture=e=>{if(pending?.id===e.pointerId)pending=null};
  h.onpointerup=e=>{
   if(pending?.id!==e.pointerId)return;
   const state=pending;pending=null;
   const dx=e.clientX-state.start[0],dy=e.clientY-state.start[1];
   if(Math.hypot(dx,dy)>=2)apply(state,dx,dy);
  };
  h.onkeydown=e=>{
   const d={ArrowLeft:[-4,0],ArrowRight:[4,0],ArrowUp:[0,-4],ArrowDown:[0,4]}[e.key];
   if(d&&h.pose){apply({...h.pose,start:h.pose.client},...d);e.preventDefault()}
  };
 }
 function apply(p,dx,dy){
  try{api.apply(p.node.id,transform(p,dx,dy))}
  catch(e){api.status(e.message,true)}
 }
 function refresh(){
  const s=api.inspect(),kind=mode.value,global=space.value==='global';
  space.disabled=kind==='off';
  for(const [i,h] of handles.entries()){
   h.hidden=!s||kind==='off'||(kind==='rotate'&&i===1);
   if(h.hidden){h.pose=null;continue}
   const {m,center}=s;
   const d=kind==='rotate'?[0,-1]:global?(i?[0,1]:[1,0]):unit(m[2*i],m[2*i+1]);
   if(!d){h.hidden=true;h.pose=null;continue}
   const x=center[0]+54*d[0],y=center[1]+54*d[1];
   h.hidden=x<18||y<18||x>canvas.clientWidth-18||y>canvas.clientHeight-18;
   h.style.left=x+'px';h.style.top=y+'px';
   h.textContent=kind==='rotate'?'Girar':i?'Y':'X';
   h.setAttribute('aria-label',kind==='rotate'?'Girar nó':(kind==='move'?'Mover ':'Escalar ')+h.textContent);
   const b=canvas.getBoundingClientRect();
   h.pose={...s,center:[center[0]+b.left,center[1]+b.top],client:[x+b.left,y+b.top],direction:d,kind,global,axis:i?'y':'x'};
  }
 }
 mode.onchange=space.onchange=()=>api.paint();
 refresh();return {refresh};
}
globalThis.MossrailEditorSceneGizmos=Object.freeze({install});
