/* Editor-only world-space snapping. Pure geometry functions are also testable in Node. */
(function(root){
'use strict';
const COLORS=Object.freeze({grid:'#abe7d7',vertex:'#f2c985',surface:'#95c6fa'});
const LABELS=Object.freeze({off:'Sem encaixe',grid:'Grade',vertex:'Vértice',surface:'Superfície'});
const RANGE_PX=12,MAX_NODES=16384;
const finite=xs=>Array.isArray(xs)&&xs.every(Number.isFinite);
const transform=(m,x,y)=>m?[m[0]*x+m[2]*y+m[4],m[1]*x+m[3]*y+m[5]]:[x,y];
function localPoint(m,x,y){
 if(!m)return [x,y];
 const [a,b,c,d,ox,oy]=m,det=a*d-b*c;
 if(!Number.isFinite(det)||Math.abs(det)<1e-11)return null;
 x-=ox;y-=oy;
 const point=[(d*x-c*y)/det,(a*y-b*x)/det];
 return finite(point)?point:null;
}
function rectangle(x,y,w,h,m=null){
 return [[x,y],[x+w,y],[x+w,y+h],[x,y+h]].map(p=>transform(m,...p));
}
function buildGeometry(mode,{nodes,world,physics,sprites,exclude}={}){
 if(!['vertex','surface'].includes(mode)||!Array.isArray(nodes)||!(world instanceof Map))return null;
 const vertices=[],edges=[],excluded=exclude??new Set();
 const add=(quad,id,source)=>{
  if(!quad.every(finite))return;
  if(mode==='vertex')for(const [x,y] of quad)vertices.push({x,y,id,source});
  if(mode!=='surface')return;
  for(let i=0;i<quad.length;i++){
   const [x,y]=quad[i],[u,v]=quad[(i+1)%quad.length],dx=u-x,dy=v-y,length=dx*dx+dy*dy;
   if(!Number.isFinite(length)||length<1e-18)continue;
   edges.push({x,y,u,v,dx,dy,length,minX:Math.min(x,u),maxX:Math.max(x,u),
    minY:Math.min(y,v),maxY:Math.max(y,v),id,source});
  }
 };
 for(let i=0;i<Math.min(nodes.length,MAX_NODES);i++){
  const n=nodes[i];
  if(!n||excluded.has(n.id))continue;
  const m=world.get(n.id);
  if(!finite(m)||m.length!==6)continue;
  const box=physics?.get(n.id)?.box;
  if(finite(box)&&box.length===4&&box[2]>0&&box[3]>0)add(rectangle(...box),n.id,'collider');
  const art=sprites&&Object.hasOwn(sprites,n.id)?sprites[n.id]:null;
  if(art&&finite(art.pivot)&&art.pivot.length===2&&art.frame_width>0&&art.frame_height>0)
   add(rectangle(-art.pivot[0],-art.pivot[1],art.frame_width,art.frame_height,m),n.id,'sprite');
  if(mode==='vertex')vertices.push({x:m[4],y:m[5],id:n.id,source:'pivot'});
 }
 return {mode,vertices,edges};
}
function findSnap(mode,step,{position,parent,geometry,zoom,bypass}={}){
 if(bypass||!finite(position)||position.length!==2||
     (parent!==null&&parent!==undefined&&(!finite(parent)||parent.length!==6)))return null;
 const [x,y]=transform(parent,...position);
 if(!Number.isFinite(x)||!Number.isFinite(y))return null;
 let hit=null;
 if(mode==='grid'){
  if(!Number.isInteger(step)||step<1||step>1024)return null;
  hit={x:Math.round(x/step)*step,y:Math.round(y/step)*step,source:'grid'};
 }else if(geometry?.mode===mode&&['vertex','surface'].includes(mode)&&Number.isFinite(zoom)&&zoom>0){
  const radius=RANGE_PX/zoom;
  let best=radius*radius;
  const consider=(a,b,item)=>{
   const dx=a-x,dy=b-y,distance=dx*dx+dy*dy;
   if(distance>best||hit&&distance===best)return;
   best=distance;hit={x:a,y:b,id:item.id,source:item.source};
  };
  if(mode==='vertex'){
   for(const item of geometry.vertices){
    if(Math.abs(item.x-x)>radius||Math.abs(item.y-y)>radius)continue;
    consider(item.x,item.y,item);
   }
  }else{
   for(const line of geometry.edges){
    if(x<line.minX-radius||x>line.maxX+radius||y<line.minY-radius||y>line.maxY+radius)continue;
    const f=Math.max(0,Math.min(1,((x-line.x)*line.dx+(y-line.y)*line.dy)/line.length));
    consider(line.x+f*line.dx,line.y+f*line.dy,line);
   }
  }
 }
 if(!hit)return null;
 const target=localPoint(parent,hit.x,hit.y);
 if(!target)return null;
 return {position:target,world:[hit.x,hit.y],mode,source:hit.source,target:hit.id??null};
}
function install(){
 const d=root.document,host=d?.querySelector('.workspace-tools');
 if(!host||d.getElementById('mossrail-snap-tools'))return null;
 function label(text,input){
  const item=d.createElement('label');item.append(d.createTextNode(text+' '),input);return item;
 }
 const panel=d.createElement('div');panel.id='mossrail-snap-tools';panel.setAttribute('role','group');
 panel.setAttribute('aria-label','Encaixe de movimento');
 const select=d.createElement('select');select.id='mossrail-snap-mode';select.title='Encaixe no mundo durante o arrasto. Alt desativa temporariamente.';
 for(const [mode,title] of Object.entries(LABELS)){
  const option=d.createElement('option');option.value=mode;option.textContent=title;select.append(option);
 }
 const grid=d.createElement('input');grid.id='mossrail-snap-step';grid.type='number';grid.inputMode='numeric';
 grid.min='1';grid.max='1024';grid.step='1';grid.value='16';grid.title='Espaçamento da grade em unidades do mundo';
 const gridLabel=label('Passo',grid);gridLabel.hidden=true;
 const hint=d.createElement('output');hint.id='mossrail-snap-hint';hint.setAttribute('aria-live','polite');hint.hidden=true;
 panel.append(label('Encaixe',select),gridLabel,hint);host.append(panel);
 let current=null,step=16;
 function show(hit){
  const before=current;current=hit;
  hint.hidden=!hit;
  hint.dataset.mode=hit?.mode??'';hint.dataset.target=hit?.target??'';
  // Don't announce every fractional point along a surface as a new event.
  if(before?.mode===hit?.mode&&before?.target===hit?.target)return;
  hint.textContent=hit?(LABELS[hit.mode]+(hit.target?' · '+hit.target:'')):'';
 }
 function changed(){
  gridLabel.hidden=select.value!=='grid';show(null);
  d.dispatchEvent(new Event('mossrail:scene-snap-change'));
 }
 select.addEventListener('change',changed);
 grid.addEventListener('change',()=>{
  const value=grid.valueAsNumber;
  if(Number.isInteger(value)&&value>=1&&value<=1024)step=value;
  grid.value=String(step);changed();
 });
 return Object.freeze({
  capture:args=>buildGeometry(select.value,args),
  adjust(args){const hit=findSnap(select.value,step,args);show(hit);return hit;},
  clear:()=>show(null),
  gridStep:()=>select.value==='grid'?step:null,
  draw(ctx,toScreen){
   if(!current)return;
   const [x,y]=toScreen(...current.world);
   if(!Number.isFinite(x)||!Number.isFinite(y))return;
   ctx.save();ctx.setLineDash([]);ctx.strokeStyle=COLORS[current.mode];ctx.lineWidth=1.5;
   ctx.beginPath();ctx.moveTo(x-8,y);ctx.lineTo(x-3,y);ctx.moveTo(x+3,y);ctx.lineTo(x+8,y);
   ctx.moveTo(x,y-8);ctx.lineTo(x,y-3);ctx.moveTo(x,y+3);ctx.lineTo(x,y+8);
   ctx.stroke();ctx.restore();
  }
 });
}
const math=Object.freeze({buildGeometry,findSnap});
if(typeof module==='object'&&module.exports)module.exports=math;
else{
 const start=()=>{
  const instance=install();
  if(instance)Object.defineProperty(root,'MossrailSceneSnap',{value:instance});
 };
 if(root.document?.readyState==='loading')root.document.addEventListener('DOMContentLoaded',start,{once:true});
 else start();
}
})(globalThis);
