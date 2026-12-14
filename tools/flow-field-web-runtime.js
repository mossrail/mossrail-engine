/* Oficina Web: masked vector fields, spline banks, and continuous speed transport. */
(function(root){
'use strict';
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
const mod=(x,n)=>((x%n)+n)%n;
const frac=x=>x-Math.floor(x);
const rand=n=>frac(Math.sin(n*127.1+9.71)*43758.5453);
function create(mask,w,h,{zone=1,guides=[],count=46,speed=11,seed=1,spread=23,accelY=null}={}){
 const inside=(x,y)=>{x=Math.round(x);y=Math.round(y);return x>=0&&x<w&&y>=0&&y<h&&mask[y*w+x]===zone;};
 const free=(x,y)=>inside(x-1,y)&&inside(x+1,y)&&inside(x,y-1)&&inside(x,y+1)&&inside(x,y);
 const segments=[];
 for(const path of guides)for(let i=1;i<path.length;i++){
  const [x,y]=path[i-1],[x2,y2]=path[i],dx=x2-x,dy=y2-y,n=Math.hypot(dx,dy);
  if(n)segments.push([x,y,dx,dy,n]);
 }
 if(!segments.length)return {traces:[],draw(){}};
 const vectors=new Float32Array(w*h*2), wet=[];
 for(let y=2;y<h-2;y++)for(let x=2;x<w-2;x++){
  if(!free(x,y))continue;
  let ax=0,ay=0,total=0;
  for(const [sx,sy,dx,dy,n] of segments){
   const u=clamp(((x-sx)*dx+(y-sy)*dy)/(n*n),0,1);
   const d=(x-sx-dx*u)**2+(y-sy-dy*u)**2;
   const gain=1/((16+d)**2);
   ax+=gain*dx/n;ay+=gain*dy/n;total+=gain;
  }
  const i=y*w+x;let margin=1;
  for(let d=2;d<=5;d++){if(!inside(x+d,y)||!inside(x-d,y)||!inside(x,y+d)||!inside(x,y-d))break;margin=d;}
  const acceleration=accelY?(.55+1.3*clamp((y-accelY[0])/(accelY[1]-accelY[0]),0,1)) : 1;
  const gain=(.38+.62*margin/5)*speed*acceleration/total;
  vectors[i*2]=ax*gain;vectors[i*2+1]=ay*gain;
  if((x+y*2)%5===0)wet.push([x,y]);
 }
 const traces=[];
 for(let i=0;i<count&&wet.length;i++){
  let [x,y]=wet[Math.floor(rand(i+seed*37)*wet.length)];
  const line=[[x,y]];
  for(let step=0;step<spread;step++){
   const k=(Math.round(y)*w+Math.round(x))*2,dx=vectors[k]*.12,dy=vectors[k+1]*.12;
   if(Math.abs(dx)+Math.abs(dy)<.02)break;
   if(free(x+dx,y+dy)){x+=dx;y+=dy;}
   else if(free(x+dx,y)&&Math.abs(dx)>.18)x+=dx;
   else if(free(x,y+dy)&&Math.abs(dy)>.18)y+=dy;
   else break;
   line.push([x,y]);
  }
  if(line.length>=5)traces.push({line,phase:rand(seed+i*3.2),tone:i%3,len:2+i%5});
 }
 function draw(ctx,t,{color='#a3cfb6',shadow='#38595a',strength=.45,quiet=false}={}){
  ctx.save();
  for(let i=0;i<traces.length;i++){
   if(quiet&&i%2)continue;
   const {line,phase,len,tone}=traces[i],u=mod(t/(line.length*.12)+phase,1),k=Math.floor(u*(line.length-1));
   const alpha=strength*Math.sin(Math.PI*u)*(tone===0?1:.64);
   ctx.globalAlpha=alpha;
   ctx.fillStyle=tone===2?shadow:color;
   for(let j=Math.max(0,k-len);j<=k;j++){
    const [x,y]=line[j];if(inside(x,y))ctx.fillRect(Math.round(x),Math.round(y),1,1);
   }
  }
  ctx.restore();
 }
 return {traces,draw,vectorAt(x,y){const at=(Math.round(y)*w+Math.round(x))*2;return inside(x,y)?[vectors[at],vectors[at+1]]:[0,0];}};
}

function reachField(w,upper,lower){
 if(!Number.isInteger(w)||w<2||w>4096||[upper,lower].some(nodes=>!Array.isArray(nodes)||nodes.length<2||
  nodes.some((p,i)=>!Array.isArray(p)||p.length!==2||p.some(v=>!Number.isFinite(v))||i>0&&p[0]<=nodes[i-1][0])))
   throw new Error('Invalid Oficina river nodes');
 const sample=(nodes,x)=>{
  let i=1;while(i<nodes.length-1&&x>nodes[i][0])i++;
  const a=nodes[i-1],b=nodes[i],prev=nodes[Math.max(0,i-2)],next=nodes[Math.min(i+1,nodes.length-1)];
  const dx=b[0]-a[0],t=clamp((x-a[0])/dx,0,1),u=t*t,v=u*t;
  const ta=(b[1]-prev[1])/(b[0]-prev[0])*dx,tb=(next[1]-a[1])/(next[0]-a[0])*dx;
  return (2*v-3*u+1)*a[1]+(v-2*u+t)*ta+(-2*v+3*u)*b[1]+(v-u)*tb;
 };
 const lo=Array.from({length:w},(_,x)=>sample(upper,x)),hi=Array.from({length:w},(_,x)=>sample(lower,x));
 const atX=x=>clamp(Math.round(x),0,w-1);
 const wet=(x,y,pad=0)=>x>=0&&x<w&&y>=lo[atX(x)]-pad&&y<=hi[atX(x)]+pad;
 const center=(x,lane=.5)=>lo[atX(x)]+(hi[atX(x)]-lo[atX(x)])*lane;
 const travel=[0];
 for(let x=0;x<w;x++)travel.push(travel[x]+1/clamp(36/(hi[x]-lo[x]),.61,1.62));
 const advect=(start,distance)=>{
  const i=Math.floor(start),f=start-i;
  const v=mod(travel[i]+(travel[i+1]-travel[i])*f+distance,travel[w]);
  let a=0,b=w;
  while(b-a>1){const m=(a+b)>>1;if(travel[m]<=v)a=m;else b=m;}
  return a+(v-travel[a])/(travel[a+1]-travel[a]);
 };

 return {lo,hi,atX,wet,center,advect};
}
const api=Object.freeze({create,reachField,clamp,mod,rand});
if(typeof module==='object'&&module.exports)module.exports=api;else root.OficinaFlowField=api;
})(typeof window==='object'?window:globalThis);
