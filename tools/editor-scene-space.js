/* Geometry-only offline viewport for the native Space3D and Maquette formats. */
(function(root){
'use strict';
const FILE_LIMIT=8*1024*1024,HISTORY=12;
const FACES=[[0,1,2,3],[4,7,6,5],[0,4,5,1],[3,2,6,7],[0,3,7,4],[1,5,6,2]];
const LABELS={box:'Caixa',mesh:'Malha',spawn:'Jogador',sprite:'Billboard',anchor:'Âncora'};
const keys=(x)=>x&&typeof x==='object'&&!Array.isArray(x);
const own=(o,k)=>Object.hasOwn(o,k);
const range=(n,min,max)=>typeof n==='number'&&Number.isFinite(n)&&n>=min&&n<=max;
const v3=(x,limit=128)=>Array.isArray(x)&&x.length===3&&x.every(n=>range(n,-limit,limit));
const trip=(a,b,f)=>a.map((n,i)=>f(n,b[i]));
const add=(a,b)=>trip(a,b,(x,y)=>x+y),sub=(a,b)=>trip(a,b,(x,y)=>x-y);
const mul=(a,k)=>a.map(n=>n*k),dot=(a,b)=>a.reduce((s,n,i)=>s+n*b[i],0);
const copy=x=>JSON.parse(JSON.stringify(x));
const require=(x,message)=>{if(!x)throw Error(message)};
const text=x=>typeof x==='string'&&x.length>0&&x.length<=160&&!/[\u0000-\u001f\u007f]/.test(x);
const hex=x=>typeof x==='string'&&/^#[a-f0-9]{6}(?:ff)?$/i.test(x);
const angle=x=>x*Math.PI/180;
const overlap=(a,b)=>a.min.every((n,i)=>n<b.max[i]&&a.max[i]>b.min[i]);
const boxBounds=(at,half,height)=>({min:add(at,[-half,0,-half]),max:add(at,[half,height,half])});
function bounds(verts){
 const min=[Infinity,Infinity,Infinity],max=[-Infinity,-Infinity,-Infinity];
 for(const v of verts)for(let a=0;a<3;a++){min[a]=Math.min(min[a],v[a]);max[a]=Math.max(max[a],v[a]);}
 return {min,max};
}
const center=b=>mul(add(b.min,b.max),.5),extent=b=>sub(b.max,b.min);
function validate(doc){
 require(keys(doc)&&doc.version===1&&keys(doc.materials),'Esperado Space3D ou Maquete versão 1.');
 const mode=own(doc,'player')?'space3d':'maquette',space=mode==='space3d',limit=space?100:128;
 const top=space?['version','palette','materials','sky','camera','boxes','player','ticks','sprites']:
                  ['version','size','pixels_per_unit','light','materials','boxes','meshes','anchors','views','textures'];
 require(Object.keys(doc).every(k=>top.includes(k)),'Campos de raiz não pertencem a este formato nativo.');
 const mats=Object.entries(doc.materials);
 require(mats.length>=1&&mats.length<=32,'Esperado 1 a 32 materiais.');
 const mat=(x)=>text(x)&&own(doc.materials,x);
 if(space){
  require(Array.isArray(doc.palette)&&doc.palette.length>=3&&doc.palette.length<=64&&doc.palette.every(hex),'Paleta Space3D inválida.');
 }else{
  require(Array.isArray(doc.size)&&doc.size.length===2&&doc.size.every(n=>Number.isInteger(n)&&range(n,8,128))&&
          range(doc.pixels_per_unit,.125,32)&&v3(doc.light)&&doc.light.some(n=>n!==0)&&Array.isArray(doc.views)&&
          doc.views.length>=1&&doc.views.length<=16,'Configuração Maquete inválida.');
  const viewIds=new Set();
  for(const v of doc.views){
   require(keys(v)&&typeof v.id==='string'&&/^[A-Za-z0-9_-]{1,32}$/.test(v.id)&&!viewIds.has(v.id)&&
           range(v.yaw,-360,360)&&range(v.pitch,-89,89),'Vista nativa inválida.');
   viewIds.add(v.id);
  }
 }
 for(const [id,ramp] of mats)require(text(id)&&Array.isArray(ramp)&&ramp.length===3&&
  (space?ramp.every(n=>Number.isInteger(n)&&n>=0&&n<doc.palette.length):ramp.every(hex)),'Rampa de material inválida.');
 const boxes=doc.boxes??[];
 require(Array.isArray(boxes)&&boxes.length<=(space?128:32)&&(!space||boxes.length>=1),'Quantidade de caixas inválida.');
 const found=new Set();
 for(const b of boxes){
  require(keys(b)&&v3(b.min,limit)&&v3(b.max,limit)&&b.min.every((n,i)=>n<b.max[i])&&mat(b.material),
          'Caixa invertida, sem dimensão ou fora do limite nativo.');
  if(space){
   require(text(b.id)&&!found.has(b.id)&&(!own(b,'solid')||typeof b.solid==='boolean'),'Nome ou solidez de caixa inválido.');
   found.add(b.id);
  }
 }
 if(space){
  const p=doc.player;
  require(keys(p)&&v3(p.at,limit)&&mat(p.material)&&range(p.half??.3,.1,2)&&range(p.height??1.2,.4,4),'Ponto inicial inválido.');
  require(!boxes.some(b=>b.solid!==false&&overlap(b,boxBounds(p.at,p.half??.3,p.height??1.2))),
          'Jogador começa dentro de uma caixa sólida.');
  const sprites=doc.sprites??[];
  require(Array.isArray(sprites)&&sprites.length<=64,'Quantidade de billboards inválida.');
  for(const b of sprites)require(keys(b)&&v3(b.at,limit)&&Array.isArray(b.size)&&b.size.length===2&&
    b.size.every(x=>range(x,.1,12))&&typeof (b.file??b.asset)==='string','Billboard inválido.');
  if(own(doc,'camera')){
   const c=doc.camera;require(keys(c)&&['orthographic','perspective'].includes(c.projection??'perspective')&&
    range(c.yaw??0,-360,360)&&range(c.pitch??32,12,78)&&range(c.distance??7,2,30)&&range(c.fov??58,25,95),
    'Câmera de jogo inválida.');
  }
 }else{
  const meshes=doc.meshes??[],anchors=doc.anchors??{};
  require(Array.isArray(meshes)&&meshes.length<=32&&(meshes.length||boxes.length),'Esperadas caixas ou malhas.');
  for(const m of meshes){
   require(keys(m)&&Array.isArray(m.vertices)&&m.vertices.length>=3&&m.vertices.length<=256&&m.vertices.every(v=>v3(v,limit))&&
    Array.isArray(m.triangles)&&m.triangles.length>=1&&m.triangles.length<=384&&mat(m.material),'Malha nativa inválida.');
   for(const f of m.triangles)require(Array.isArray(f)&&f.length===3&&new Set(f).size===3&&
     f.every(i=>Number.isInteger(i)&&i>=0&&i<m.vertices.length),'Índice de triângulo inválido.');
  }
  require(meshes.reduce((n,m)=>n+m.triangles.length,boxes.length*12)<=384,'A maquete excede o orçamento nativo de 384 triângulos.');
  require(keys(anchors)&&Object.keys(anchors).length<=32&&Object.entries(anchors).every(([k,v])=>text(k)&&v3(v,limit)),
          'Âncoras de maquete inválidas.');
 }
 return mode;
}
function objects(doc,mode){
 if(!doc)return [];
 const world=mode==='space3d',out=[];
 for(const [i,b] of (doc.boxes??[]).entries())out.push({id:'box-'+i,kind:'box',label:world?b.id:'Caixa '+(i+1),
  index:i,at:center(b),size:extent(b),material:b.material});
 if(world){
  const p=doc.player;
  out.push({id:'spawn',kind:'spawn',label:'Ponto inicial',at:p.at,material:p.material});
  for(const [i,b] of (doc.sprites??[]).entries())out.push({id:'sprite-'+i,kind:'sprite',index:i,label:'Billboard '+(i+1),at:b.at});
 }else{
  for(const [i,b] of (doc.meshes??[]).entries()){
   const box=bounds(b.vertices);
   out.push({id:'mesh-'+i,kind:'mesh',index:i,label:'Malha '+(i+1),at:center(box),size:extent(box),material:b.material});
  }
  for(const [id,at] of Object.entries(doc.anchors??{}))out.push({id:'anchor-'+id,kind:'anchor',index:id,label:id,at});
 }
 return out;
}
function transformed(doc,mode,id,at,size,rotation=0){
 const node=objects(doc,mode).find(o=>o.id===id),limit=mode==='space3d'?100:128;
 require(node&&v3(at,limit)&&range(rotation,-360,360),'Transformação fora do limite nativo.');
 if(node.size){
  require(Array.isArray(size)&&size.length===3&&size.every((n,i)=>node.size[i]===0?n===0:range(n,Number.MIN_VALUE,limit*2)),
          'Dimensões devem ser positivas nos eixos existentes.');
 }
 const out=copy(doc);
 if(node.kind==='box'){
  require(rotation===0,'Caixas nativas são alinhadas aos eixos.');
  const box=out.boxes[node.index];box.min=sub(at,mul(size,.5));box.max=add(at,mul(size,.5));
 }else if(node.kind==='mesh'){
  const c=Math.cos(angle(rotation)),s=Math.sin(angle(rotation));
  const mesh=out.meshes[node.index];mesh.vertices=mesh.vertices.map(v=>{
   const [x,y,z]=sub(v,node.at).map((n,i)=>node.size[i]===0?0:n*size[i]/node.size[i]);
   return add(at,[x*c+z*s,y,-x*s+z*c]);
  });
 }else if(node.kind==='spawn')out.player.at=at;
 else if(node.kind==='sprite')out.sprites[node.index].at=at;
 else if(node.kind==='anchor')out.anchors[node.index]=at;
 validate(out);return out;
}
function boxVertices({min:a,max:b}){
 return [[a[0],a[1],a[2]],[b[0],a[1],a[2]],[b[0],b[1],a[2]],[a[0],b[1],a[2]],
         [a[0],a[1],b[2]],[b[0],a[1],b[2]],[b[0],b[1],b[2]],[a[0],b[1],b[2]]];
}
function camera(view,width,height){
 const a=angle(view.yaw),b=angle(view.pitch),eye=[Math.sin(a)*Math.cos(b),Math.sin(b),Math.cos(a)*Math.cos(b)];
 const right=[Math.cos(a),0,-Math.sin(a)],up=[-Math.sin(a)*Math.sin(b),Math.cos(b),-Math.cos(a)*Math.sin(b)];
 return {right,project(point){
  const v=sub(point,view.center),depth=dot(v,eye);
  const factor=view.projection==='perspective'?view.distance/(Math.max(.08,1-depth/view.distance)*view.distance):1;
  return [width*.5+dot(v,right)*view.scale*factor,height*.5-dot(v,up)*view.scale*factor,depth];
 }};
}
function inside(points,x,y){
 let hit=false;
 for(let i=0,j=points.length-1;i<points.length;j=i++){
  const [px,py]=points[i],[qx,qy]=points[j];
  if((py>y)!==(qy>y)&&x<(qx-px)*(y-py)/(qy-py)+px)hit=!hit;
 }
 return hit;
}
function install(){
 const d=root.document,$=id=>d.getElementById('mr-space-'+id),canvas=$('canvas');
 if(!canvas)return;
 const g=canvas.getContext('2d'),undo=[],redo=[];
 let doc=null,mode=null,chosen=null,filename='',parts=[],hits=[],drag=null;
 let view={center:[0,0,0],distance:10,scale:32,zoom:1,yaw:34,pitch:28,projection:'orthographic'};
 const dims=()=>[canvas.clientWidth,canvas.clientHeight];
 function status(text,error=false){$('status').textContent=text;$('status').dataset.error=String(error);}
 function make(tag,text){const e=d.createElement(tag);if(text)e.textContent=text;return e}
 function configure(refit=false){
  const pts=[];
  for(const o of parts){
   if(o.kind==='box')pts.push(...boxVertices(doc.boxes[o.index]));
   else if(o.kind==='mesh')pts.push(...doc.meshes[o.index].vertices);
   else if(o.kind==='spawn')pts.push(...boxVertices(boxBounds(o.at,doc.player.half??.3,doc.player.height??1.2)));
   else pts.push(o.at);
  }
  if(!pts.length)pts.push([-2,-2,-2],[2,2,2]);
  const box=bounds(pts),span=Math.max(...extent(box),1),[w,h]=dims();
  if(refit)view.zoom=1;
  view.center=center(box);view.scale=Math.min(w,h)*.65/span*view.zoom;view.distance=span*3;
 }
 function fill(vertices,style,stroke,width){
  g.beginPath();g.moveTo(vertices[0][0],vertices[0][1]);
  for(const p of vertices.slice(1))g.lineTo(p[0],p[1]);
  g.closePath();if(style){g.fillStyle=style;g.fill()}
  if(stroke){g.strokeStyle=stroke;g.lineWidth=width;g.stroke()}
 }
 function lines(a,b,color,width=1){
  g.strokeStyle=color;g.lineWidth=width;g.beginPath();g.moveTo(a[0],a[1]);g.lineTo(b[0],b[1]);g.stroke();
 }
 function paint(){
  const [w,h]=dims(),scale=Math.min(root.devicePixelRatio||1,2);
  if(!w||!h)return;
  if(canvas.width!==Math.round(w*scale)||canvas.height!==Math.round(h*scale)){
   canvas.width=Math.round(w*scale);canvas.height=Math.round(h*scale);
  }
  g.setTransform(scale,0,0,scale,0,0);g.fillStyle='#201c34';g.fillRect(0,0,w,h);
  const cam=camera(view,w,h),project=cam.project,world=mode==='space3d';
  const unit=Math.max(1,Math.pow(2,Math.floor(Math.log2(32/Math.max(view.scale,1e-9)))));
  const count=10,basex=Math.floor(view.center[0]/unit)*unit,basez=Math.floor(view.center[2]/unit)*unit;
  for(let i=-count;i<=count;i++){
   const x=basex+i*unit,z=basez+i*unit;
   lines(project([x,0,basez-count*unit]),project([x,0,basez+count*unit]),'#72638c44',.65);
   lines(project([basex-count*unit,0,z]),project([basex+count*unit,0,z]),'#72638c44',.65);
  }
  const draw=[],markers=[];
  function polygons(node,points,faces){
   const ps=points.map(project),ramp=doc.materials[node.material];
   faces.forEach((face,i)=>{
    const coords=face.map(j=>ps[j]),depth=coords.reduce((n,p)=>n+p[2],0)/coords.length;
    const base=ramp?.[i%3],color=world?(doc.palette[base]??'#766890'):(base??'#766890');
    draw.push({id:node.id,points:coords,depth,color:color.slice(0,7)+'aa'});
   });
  }
  for(const o of parts){
   if(o.kind==='box')polygons(o,boxVertices(doc.boxes[o.index]),FACES);
   else if(o.kind==='mesh'){const m=doc.meshes[o.index];polygons(o,m.vertices,m.triangles);}
   else if(o.kind==='spawn')polygons(o,boxVertices(boxBounds(o.at,doc.player.half??.3,doc.player.height??1.2)),FACES);
   else if(o.kind==='sprite'){
    const [sw,sh]=doc.sprites[o.index].size,a=add(o.at,mul(cam.right,sw*-.5)),b=add(o.at,mul(cam.right,sw*.5));
    const coords=[a,b,add(b,[0,sh,0]),add(a,[0,sh,0])].map(project);
    draw.push({id:o.id,points:coords,depth:coords[0][2],color:'#5f709777'});
   }else markers.push({id:o.id,p:project(o.at)});
  }
  hits=[];
  for(const row of draw.sort((a,b)=>a.depth-b.depth)){
   fill(row.points,row.color,row.id===chosen?'#f0c479':'#281f3f',row.id===chosen?1.65:.8);
   hits.push(row);
  }
  for(const {p:[x,y],id} of markers){
   const diamond=[[x,y-7],[x+7,y],[x,y+7],[x-7,y]];
   fill(diamond,'#7eb8b3',id===chosen?'#f0c479':'#281f3f',id===chosen?2:1);
   hits.push({id,points:diamond});
  }
  const o=parts.find(x=>x.id===chosen);
  if(o){
   const origin=project(o.at),len=Math.max(.08,25/view.scale);
   for(const [i,col] of ['#f18f89','#9ecf84','#9abefa'].entries()){
    let end=[...o.at];end[i]+=len;const p=project(end);lines(origin,p,col,1.8);
    g.font='11px system-ui';g.fillStyle=col;g.fillText('XYZ'[i],p[0]+3,p[1]-3);
   }
  }
 }
 function inspector(){
  const o=parts.find(x=>x.id===chosen);
  $('props').hidden=!o;$('selection').textContent=o?o.label:'Selecione um elemento.';
  if(!o)return;
  $('meta').textContent=LABELS[o.kind]+(o.material?' · '+o.material:'');
  $('position-label').textContent=o.size?'Centro mundial':'Posição mundial';
  for(const [i,key] of ['x','y','z'].entries())$(key).value=String(Math.round(o.at[i]*1e10)/1e10);
  $('size').hidden=!o.size;$('rotation-row').hidden=o.kind!=='mesh';$('rotation').disabled=o.kind!=='mesh';$('rotation').value='0';
  for(const [i,key] of ['w','h','d'].entries()){
   $(key).value=o.size?String(Math.round(o.size[i]*1e10)/1e10):'';$(key).disabled=!o.size||o.size[i]===0;
  }
 }
 function refresh(){
  parts=objects(doc,mode);
  if(!parts.some(o=>o.id===chosen))chosen=parts[0]?.id??null;
  $('mode').textContent=mode==='space3d'?'Space3D · '+parts.length+' elementos':
                         mode==='maquette'?'Maquete · '+parts.length+' elementos':'Nenhum arquivo aberto';
  $('undo').disabled=!undo.length;$('redo').disabled=!redo.length;$('export').disabled=!doc;
  $('list').replaceChildren(...parts.map(o=>{
   const button=make('button');button.type='button';button.setAttribute('aria-pressed',String(o.id===chosen));
   button.dataset.node=o.id;button.append(make('small',LABELS[o.kind]),d.createTextNode(o.label));
   button.addEventListener('click',()=>select(o.id,true));
   return button;
  }));
  inspector();paint();
 }
 function select(id,focus=false){
  chosen=id;refresh();
  if(focus)[...$('list').children].find(e=>e.dataset.node===id)?.focus({preventScroll:true});
 }
 function snapshot(){return {doc,chosen};}
 function remember(stack,entry){stack.push(entry);if(stack.length>HISTORY)stack.shift();}
 function restore(from,to,text){
  if(!from.length)return;
  remember(to,snapshot());({doc,chosen}=from.pop());refresh();status(text);
 }
 $('open').onclick=()=>$('file').click();
 $('file').addEventListener('change',async()=>{
  const f=$('file').files[0];$('file').value='';if(!f)return;
  try{
   require(f.size>0&&f.size<=FILE_LIMIT,'Arquivo vazio ou acima de 8 MiB.');
   const next=JSON.parse(await f.text()),kind=validate(next);
   doc=next;mode=kind;chosen=null;filename=f.name;undo.length=redo.length=0;
   parts=objects(doc,mode);view.yaw=34;view.pitch=28;view.projection='orthographic';$('projection').value=view.projection;
   configure(true);refresh();status('Abri '+filename+'.');
  }catch(e){status('Não abri: '+e.message,true);}
 });
 $('props').addEventListener('submit',e=>{
  e.preventDefault();
  const o=parts.find(x=>x.id===chosen);if(!o)return;
  try{
   const at=['x','y','z'].map(k=>$(k).valueAsNumber);
   const size=o.size?['w','h','d'].map((k,i)=>$(k).disabled?o.size[i]:$(k).valueAsNumber):null;
   const r=o.kind==='mesh'?$('rotation').valueAsNumber:0;
   const next=transformed(doc,mode,o.id,at,size,r);
   if(JSON.stringify(next)===JSON.stringify(doc)){status('Transformação já está aplicada.');return;}
   remember(undo,snapshot());redo.length=0;doc=next;refresh();status('Transformação aplicada a '+o.label+'.');
  }catch(e){status('Não apliquei: '+e.message,true);}
 });
 $('undo').onclick=()=>restore(undo,redo,'Transformação desfeita.');
 $('redo').onclick=()=>restore(redo,undo,'Transformação refeita.');
 $('export').onclick=()=>{
  if(!doc)return;
  const a=make('a'),uri=URL.createObjectURL(new Blob([JSON.stringify(doc,null,2)+'\n'],{type:'application/json'}));
  a.href=uri;a.download=filename.replace(/\.json$/i,'')+'.editado.json';a.click();setTimeout(()=>URL.revokeObjectURL(uri),1000);
  status('JSON nativo exportado.');
 };
 $('fit').onclick=()=>{configure(true);paint()};
 $('projection').onchange=()=>{view.projection=$('projection').value;paint()};
 function turn(amount){view.yaw=(view.yaw+amount)%360;paint()}
 $('turn-left').onclick=()=>turn(-15);$('turn-right').onclick=()=>turn(15);
 function zoom(z){const next=Math.max(.25,Math.min(8,view.zoom*z));view.scale*=next/view.zoom;view.zoom=next;paint()}
 $('zoom-in').onclick=()=>zoom(1.25);$('zoom-out').onclick=()=>zoom(.8);
 canvas.addEventListener('pointerdown',e=>{
  if(e.button!==0||drag)return;
  drag={id:e.pointerId,x:e.clientX,y:e.clientY,yaw:view.yaw,pitch:view.pitch,moved:false};
  canvas.setPointerCapture(e.pointerId);e.preventDefault();
 });
 canvas.addEventListener('pointermove',e=>{
  if(drag?.id!==e.pointerId)return;
  const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
  if(!drag.moved&&Math.hypot(dx,dy)<4)return;
  drag.moved=true;view.yaw=(drag.yaw-dx*.48)%360;view.pitch=Math.max(-75,Math.min(83,drag.pitch+dy*.38));paint();
 });
 canvas.addEventListener('pointerup',e=>{
  if(drag?.id!==e.pointerId)return;
  const prev=drag;drag=null;if(prev.moved)return;
  const b=canvas.getBoundingClientRect(),x=e.clientX-b.left,y=e.clientY-b.top;
  const found=[...hits].reverse().find(o=>inside(o.points,x,y));if(found)select(found.id);
 });
 canvas.addEventListener('pointercancel',()=>{drag=null});
 canvas.addEventListener('lostpointercapture',()=>{drag=null});
 canvas.addEventListener('wheel',e=>{if(!e.ctrlKey&&!e.metaKey)return;e.preventDefault();zoom(e.deltaY>0?.9:1.1)},{passive:false});
 root.addEventListener('keydown',e=>{
  if(!(e.ctrlKey||e.metaKey)||e.key.toLowerCase()!=='z'||['INPUT','SELECT','TEXTAREA'].includes(e.target.tagName))return;
  e.preventDefault();(e.shiftKey?$('redo'):$('undo')).click();
 });
 new ResizeObserver(()=>{configure();paint()}).observe(canvas);
 configure(true);refresh();
}
const api=Object.freeze({validate,objects,transformed,camera,bounds,boxVertices,inside});
if(typeof module==='object'&&module.exports)module.exports=api;
else if(root.document)install();
})(globalThis);
