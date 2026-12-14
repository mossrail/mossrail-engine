/* Oficina Web: integer-grid FK, triangular field sampling and inverse RGBA deformation. */
(function(root){
'use strict';
const RAD=Math.PI/180;
const clamp=(x,a=0,b=1)=>Math.min(b,Math.max(a,x));
 function matrix(parent,ax,ay,deg,lift=0){
  const [a,b,c,d,e,f]=parent,r=deg*RAD,cs=Math.cos(r),sn=Math.sin(r),x=ax-ax*cs+ay*sn,y=ay-ax*sn-ay*cs-lift;
  return [a*cs+c*sn,b*cs+d*sn,-a*sn+c*cs,-b*sn+d*cs,a*x+c*y+e,b*x+d*y+f];
 }
 function transforms(order,joints,pose,box){
  const {l,t,sw,sh}=box,out={};
  for(const k of order){
   const part=joints[k],qx=l+sw*part.pivot[0],qy=t+sh*part.pivot[1];
   out[k]=matrix(out[part.parent]||[1,0,0,1,0,0],qx,qy,pose[k]||0,k==='body'?pose.lift||0:0);
  }
  return out;
 }
 // Every rectangular cell has two triangles. Weights are sampled only at
 // vertices, then interpolated in rest-space, never across sprite colors.
 function makeMesh(w,h,step=6){
  const axis=n=>{const a=[];for(let i=0;i<n-1;i+=step)a.push(i);a.push(n-1);return a};
  const x=axis(w),y=axis(h),vertices=[],triangles=[];
  for(const v of y)for(const u of x)vertices.push([u,v]);
  for(let j=0;j<y.length-1;j++)for(let i=0;i<x.length-1;i++){
   const a=j*x.length+i,b=a+1,c=a+x.length,d=c+1;
   triangles.push([a,b,c],[d,c,b]);
  }
  return {x,y,step,vertices,triangles,field:new Float32Array(vertices.length*2)};
 }
 function meshField(mesh,values,x,y,k){
  const {x:xs,y:ys,step}=mesh;
  const c=Math.min(xs.length-2,Math.floor(x/step)),r=Math.min(ys.length-2,Math.floor(y/step));
  const u=(x-xs[c])/Math.max(1,xs[c+1]-xs[c]),v=(y-ys[r])/Math.max(1,ys[r+1]-ys[r]);
  const a=(r*xs.length+c)*2+k,b=a+2,c0=a+2*xs.length,d=c0+2;
  return u+v<=1?values[a]*(1-u-v)+values[b]*u+values[c0]*v:values[d]*(u+v-1)+values[c0]*(1-u)+values[b]*(1-v);
 }

function inverseRgba({bx,by,bw,bh,land,pixels,flow,width:w},dest,repair=()=>-1){
 if(pixels.length<w*4||bw*bh*4!==dest.length||bw*bh*2!==flow.length)throw new Error('Invalid Oficina raster bounds');
     dest.fill(0);
     for(let y=0;y<bh;y++)for(let x=0;x<bw;x++){
      const i=y*bw+x,fx=flow[i*2],fy=flow[i*2+1];
      let sx=clamp(Math.round(x-fx),0,bw-1),sy=clamp(Math.round(y-fy),0,bh-1);
      // Second displacement probe approximates inverse of the deformed grid.
      const probe=(sy*bw+sx)*2;
      sx=Math.round(x-flow[probe])+bx;sy=Math.round(y-flow[probe+1])+by;
      if(sx<0||sx>=w||sy<0||sy>land)continue;
      const from=(sy*w+sx)*4;
      if(!pixels[from+3])continue;
      const to=i*4;const fill=repair(sx,sy);
      dest[to]=fill<0?pixels[from]:fill>>16;
      dest[to+1]=fill<0?pixels[from+1]:(fill>>8)&255;
      dest[to+2]=fill<0?pixels[from+2]:fill&255;
      dest[to+3]=pixels[from+3];
     }
 return dest;
}
const api=Object.freeze({matrix,transforms,makeMesh,meshField,inverseRgba});
if(typeof module==='object'&&module.exports)module.exports=api;else root.OficinaRaster=api;
})(typeof window==='object'?window:globalThis);
