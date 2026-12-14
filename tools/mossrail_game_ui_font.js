(function(g){
'use strict';
const clamp=(x,a,b)=>Math.min(b,Math.max(a,x));
const smooth=x=>{const t=clamp(x,0,1);return t*t*(3-2*t);};
function distance(mask,w,h){
 const out=new Float32Array(w*h);
 for(let y=0;y<h;y++)for(let x=0;x<w;x++){
  const here=mask[y*w+x];let best=65;
  for(let yy=-8;yy<=8;yy++)for(let xx=-8;xx<=8;xx++){
   const d=xx*xx+yy*yy;if(!d||d>=best)continue;
   const sx=x+xx,sy=y+yy,there=sx>=0&&sx<w&&sy>=0&&sy<h?mask[sy*w+sx]:0;
   if(there!==here)best=d;
  }
  out[y*w+x]=(here?1:-1)*(Math.sqrt(best)-.5);
 }
 return out;
}
function sample(data,w,h,x,y){
 const i=Math.floor(x),j=Math.floor(y),u=x-i,v=y-j;
 const at=(a,b)=>a>=0&&a<w&&b>=0&&b<h?data[b*w+a]:-1;
 return ((1-u)*at(i,j)+u*at(i+1,j))*(1-v)+((1-u)*at(i,j+1)+u*at(i+1,j+1))*v;
}
function draw(canvas,img,atlas,text,scale,mode){
 const doc=canvas.ownerDocument,tmp=doc.createElement('canvas');
 tmp.width=img.naturalWidth;tmp.height=img.naturalHeight;
 const source=tmp.getContext('2d',{willReadFrequently:true});source.drawImage(img,0,0);
 const glyphs=[...text].map(c=>Object.hasOwn(atlas.glyphs,c)?atlas.glyphs[c]:atlas.glyphs[atlas.fallback]);
 const pad=2;canvas.width=(pad*2+glyphs.reduce((s,o)=>s+o.advance,0))*scale;
 canvas.height=(atlas.line_height+pad*2)*scale;
 const ctx=canvas.getContext('2d');ctx.imageSmoothingEnabled=false;
 if(mode==='bitmap')canvas.style.imageRendering='pixelated';
 const cache=new Map();let x=pad;
 for(const glyph of glyphs){
  const [sx,sy,w,h]=glyph.rect;
  const [bx,by]=glyph.bearing;
  if(sx+w>tmp.width||sy+h>tmp.height)throw new RangeError('Glyph rectangle exceeds the source atlas.');
  if(mode==='bitmap'){ctx.drawImage(img,sx,sy,w,h,(x+bx)*scale,(pad+by)*scale,w*scale,h*scale);}
  else{
   if(!cache.has(glyph)){
    const rgba=source.getImageData(sx,sy,w,h).data,signed=distance(Uint8Array.from({length:w*h},(_,i)=>+(rgba[i*4+3]>=128)),w,h);
    const bmp=ctx.createImageData(w*scale,h*scale);
    for(let iy=0;iy<bmp.height;iy++)for(let ix=0;ix<bmp.width;ix++){
     const i=(iy*bmp.width+ix)*4;
     bmp.data[i]=bmp.data[i+1]=bmp.data[i+2]=255;
     bmp.data[i+3]=Math.round(255*smooth(.5+sample(signed,w,h,(ix+.5)/scale-.5,(iy+.5)/scale-.5)*scale));
    }
    cache.set(glyph,bmp);
   }
   ctx.putImageData(cache.get(glyph),(x+bx)*scale,(pad+by)*scale);
  }
  x+=glyph.advance;
 }
 canvas.dataset.atlasReady='true';
}
function create(doc,w,url){
 const c=doc.createElement('canvas'),text=w.text??'';
 c.setAttribute('role','img');c.setAttribute('aria-label',text);c.textContent=text;
 c.style.maxWidth='100%';c.style.height='auto';
 if(!url)return c;
 const image=new doc.defaultView.Image();
 image.onload=()=>{try{draw(c,image,w.atlas,text,w.scale??1,w.mode??'bitmap');}catch{c.dataset.atlasReady='error';}};
 image.onerror=()=>{c.dataset.atlasReady='error';};image.src=url;
 return c;
}
g.MossrailGameUIFont=Object.freeze({create});
})(globalThis);
