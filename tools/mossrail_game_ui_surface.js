(function(g){
'use strict';
const css=`
 [data-mrui-surface]{position:relative;isolation:isolate;--mrui-safe-top:env(safe-area-inset-top,0px);
 --mrui-safe-right:env(safe-area-inset-right,0px);--mrui-safe-bottom:env(safe-area-inset-bottom,0px);
 --mrui-safe-left:env(safe-area-inset-left,0px)}
 [data-mrui-safe],.mrui-safe-probe{padding:var(--mrui-safe-top) var(--mrui-safe-right) var(--mrui-safe-bottom) var(--mrui-safe-left)}
 [data-mrui-anchor]{position:absolute;transform:translate(-50%,-50%)}
 [data-mrui-culled]{visibility:hidden!important;pointer-events:none!important}
 [data-mrui-surface][data-mrui-theme=high]{--mr-accent:#ffec58;--mr-surface:#030305;color:#fff!important;background:#030305!important}
 [data-mrui-surface][data-mrui-motion=reduced] *{animation-duration:.01ms!important;transition-duration:.01ms!important;scroll-behavior:auto!important}
`;
function project(point,matrix,viewport){
 if(!Array.isArray(point)||point.length!==3||!point.every(Number.isFinite)||
    !(Array.isArray(matrix)||ArrayBuffer.isView(matrix))||matrix.length!==16||
    !Array.prototype.every.call(matrix,Number.isFinite)||!viewport)return null;
 const {width,height,x=0,y=0}=viewport;
 if(![width,height,x,y].every(Number.isFinite)||width<=0||height<=0)return null;
 const q=[0,1,2,3].map(i=>matrix[i]*point[0]+matrix[4+i]*point[1]+matrix[8+i]*point[2]+matrix[12+i]);
 if(!q.every(Number.isFinite)||q[3]<=1e-9||q.slice(0,3).some(a=>Math.abs(a)>q[3]))return null;
 return {x:x+width*(.5+.5*q[0]/q[3]),y:y+height*(.5-.5*q[1]/q[3]),depth:q[2]/q[3]};
}
const rect=r=>({x:r.left,y:r.top,width:r.width,height:r.height});
function mount(root){
 if(!root?.ownerDocument||root.hasAttribute('data-mrui-surface'))throw new TypeError('Expected unmounted HUD.');
 const doc=root.ownerDocument,v=doc.defaultView, style=doc.createElement('style');
 style.textContent=css;doc.head.append(style);
 root.dataset.mruiSurface='';
 const probe=doc.createElement('span');probe.className='mrui-safe-probe';probe.setAttribute('aria-hidden','true');
 probe.style.cssText='position:absolute;visibility:hidden;pointer-events:none;width:0;height:0;inset:0 auto auto 0';root.append(probe);
 const anchors=new Map();
 function setOptions({theme,reducedMotion}={}){
  if(theme!==undefined){if(!['default','high'].includes(theme))throw new TypeError('Invalid HUD theme.');root.dataset.mruiTheme=theme;}
  if(reducedMotion!==undefined){if(typeof reducedMotion!=='boolean')throw new TypeError('Expected reduced-motion boolean.');root.dataset.mruiMotion=reducedMotion?'reduced':'system';}
 }
 function position(el,point,matrix){
  if(el===root||!root.contains(el))throw new TypeError('Expected HUD descendant.');
  if(!anchors.has(el))anchors.set(el,[el.style.left,el.style.top,el.hasAttribute('data-mrui-anchor'),el.hasAttribute('data-mrui-culled')]);
  const p=project(point,matrix,{width:root.clientWidth,height:root.clientHeight});
  el.toggleAttribute('data-mrui-culled',p===null);el.dataset.mruiAnchor='';
  if(p){el.style.left=p.x+'px';el.style.top=p.y+'px';}
  return p;
 }
 function inspect(){
  const outer=root.getBoundingClientRect(), ps=v.getComputedStyle(probe);
  const safe=Object.fromEntries(['top','right','bottom','left'].map(k=>[k,parseFloat(ps.getPropertyValue('padding-'+k))||0]));
  const clip=(a,b,x)=>x?(a.left<b.left-.5||a.right>b.right+.5):(a.top<b.top-.5||a.bottom>b.bottom+.5);
  return {dpr:v.devicePixelRatio,bounds:rect(outer),safe,theme:root.dataset.mruiTheme||'default',
   reducedMotion:root.dataset.mruiMotion==='reduced'||!!v.matchMedia?.('(prefers-reduced-motion:reduce)').matches,
   elements:[...root.querySelectorAll('[data-mrui-id]')].slice(0,512).map(el=>{
    const b=el.getBoundingClientRect();
    let hidden=!el.getClientRects().length||!b.width||!b.height;
    let clipped=clip(b,outer,1)||clip(b,outer,0)||b.left<-.5||b.top<-.5||b.right>v.innerWidth+.5||b.bottom>v.innerHeight+.5;
    for(let p=el;p;p=p.parentElement){
     const s=v.getComputedStyle(p);
     hidden||=s.display==='none'||s.visibility==='hidden'||s.visibility==='collapse'||+s.opacity===0;
     if(p!==el){const a=p.getBoundingClientRect();clipped||=(s.overflowX!=='visible'&&clip(b,a,1))||(s.overflowY!=='visible'&&clip(b,a,0));}
    }
    return {id:el.dataset.mruiId,bounds:rect(b),active:el===doc.activeElement||el.contains(doc.activeElement),hidden:!!hidden,clip:clipped};
   })};
 }
 function dispose(){
  for(const [el,[l,t,anchor,out]] of anchors){el.style.left=l;el.style.top=t;el.toggleAttribute('data-mrui-anchor',anchor);el.toggleAttribute('data-mrui-culled',out);}
  anchors.clear();probe.remove();style.remove();
  for(const k of ['surface','theme','motion'])root.removeAttribute('data-mrui-'+k);
 }
 return {setOptions,position,inspect,dispose};
}
const api={mount,project};
if(typeof module!=='undefined'&&module.exports)module.exports=api;else g.MossrailGameUISurface=api;
})(globalThis);
