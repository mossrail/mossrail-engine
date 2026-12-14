/* MossCanvas / MossGraph deterministic document kernel, Node and browser. */
((publish)=>{
'use strict';
const schema='mossrail.creative-core/v1';
const keys=(x,fields)=>x!==null&&typeof x==='object'&&!Array.isArray(x)&&
  Object.keys(x).sort().join(',')===fields.slice().sort().join(',');
const own=(x,k)=>Object.prototype.hasOwnProperty.call(x,k);
const num=(x,a,b)=>Number.isInteger(x)&&x>=a&&x<=b;
const id=x=>typeof x==='string'&&/^[a-z][a-z0-9-]{0,31}$/.test(x)&&!['constructor','prototype'].includes(x);
const rgba=x=>Array.isArray(x)&&x.length===4&&x.every(v=>num(v,0,255));
const clone=x=>JSON.parse(JSON.stringify(x));
function assert(ok,msg){if(!ok)throw Error(msg);}
function canonical(x){
  if(Array.isArray(x))return '['+x.map(canonical).join(',')+']';
  if(x!==null&&typeof x==='object')return '{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}';
  return JSON.stringify(x);
}
const registry=Object.freeze({MossCanvas:['type','w','h','rgba'],MossGraph:['type','w','h','nodes','output','spatial']});
const types=Object.freeze({canvas:['kind','source'],move:['kind','in','x','y'],
  plane3d:['kind','in','x','y','z'],over:['kind','bottom','top']});
const transforms=['rx','ry','rz','sx','sy','sz'];
function nodeShape(n){
  if(!n||!own(types,n.kind))return false;
  const optional=['move','plane3d'].includes(n.kind)?transforms.filter(k=>own(n,k)):[];
  return keys(n,[...types[n.kind],...optional])&&optional.every(k=>k[0]==='r'?num(n[k],-180,180):num(n[k],10,300));
}
function deps(n){return n.kind==='canvas'?[]:n.kind==='over'?[n.bottom,n.top]:[n.in];}
function validate(s){
  assert(keys(s,['schema','workspace','active','documents'])&&s.schema===schema&&
    ['2d','3d','hybrid'].includes(s.workspace)&&id(s.active),'Bad creative document schema.');
  const d=s.documents;
  assert(d&&typeof d==='object'&&!Array.isArray(d)&&Object.keys(d).length<=16&&own(d,s.active),'Missing active document.');
  const names=Object.keys(d);
  for(const k of names){
    const doc=d[k];
    assert(id(k)&&doc&&own(registry,doc.type)&&keys(doc,registry[doc.type])&&num(doc.w,1,128)&&num(doc.h,1,128),'Bad typed document.');
    if(doc.type==='MossCanvas'){
      assert(Array.isArray(doc.rgba)&&doc.rgba.length===doc.w*doc.h*4&&doc.rgba.every(v=>num(v,0,255)),'Bad canvas pixels.');
      continue;
    }
    const graph=doc.nodes;
    assert(graph&&typeof graph==='object'&&!Array.isArray(graph)&&id(doc.output)&&own(graph,doc.output)&&id(doc.spatial)&&own(graph,doc.spatial)&&
      Object.keys(graph).length<=24,'Bad graph root.');
    const visited=new Set(),pending=new Set();
    function walk(q){
      assert(id(q)&&own(graph,q),'Unknown dependency.');
      if(visited.has(q))return;
      assert(!pending.has(q),'Graph cycle.');
      pending.add(q);
      const g=graph[q];
      assert(nodeShape(g),'Unexpected graph node.');
      if(g.kind==='canvas')assert(id(g.source)&&own(d,g.source)&&d[g.source].type==='MossCanvas','Bad canvas source.');
      if(g.kind==='move'||g.kind==='plane3d'){
        assert(num(g.x,-128,128)&&num(g.y,-128,128),'Invalid offset.');
        if(g.kind==='plane3d')assert(num(g.z,-128,128),'Invalid plane depth.');
      }
      deps(g).forEach(walk);pending.delete(q);visited.add(q);
    }
    Object.keys(graph).forEach(walk);
  }
  assert((d[s.active].type==='MossCanvas')===(s.workspace==='2d'),'Active document does not match workspace.');
  return s;
}
function blend(dst, top){
  const out=new Uint8Array(dst);
  for(let i=0;i<out.length;i+=4){
    const sa=top[i+3], da=dst[i+3], a=sa*255+da*(255-sa);
    if(a===0)continue;
    for(let c=0;c<3;c++)out[i+c]=Math.round((top[i+c]*sa*255+dst[i+c]*da*(255-sa))/a);
    out[i+3]=Math.round(a/255);
  }
  return out;
}
function blit(buf,bw,bh,w,h,dx,dy){
  const out=new Uint8Array(w*h*4);
  for(let y=0;y<bh;y++)for(let x=0;x<bw;x++){
    const u=x+dx,v=y+dy;
    if(u<0||v<0||u>=w||v>=h)continue;
    const a=(y*bw+x)*4;
    out.set(buf.subarray(a,a+4),(v*w+u)*4);
  }
  return out;
}
function affine(buf,w,h,n,x,y){
  if(!transforms.some(k=>own(n,k)&&n[k]!==((k[0]==='s')?100:0)))return blit(buf,w,h,w,h,x,y);
  let lx=w,ly=h,hx=-1,hy=-1;
  for(let v=0;v<h;v++)for(let u=0;u<w;u++)if(buf[(v*w+u)*4+3]){
    lx=Math.min(lx,u);ly=Math.min(ly,v);hx=Math.max(hx,u);hy=Math.max(hy,v);
  }
  const out=new Uint8Array(w*h*4);if(hx<0)return out;
  const ox=(lx+hx)/2,oy=(ly+hy)/2, a=(n.rz??0)*Math.PI/180,c=Math.cos(a),s=Math.sin(a);
  const squeeze=v=>Math.sign(v||1)*Math.max(.03,Math.abs(v));
  const sx=squeeze((n.sx??100)/100*Math.cos((n.ry??0)*Math.PI/180));
  const sy=squeeze((n.sy??100)/100*Math.cos((n.rx??0)*Math.PI/180));
  for(let v=0;v<h;v++)for(let u=0;u<w;u++){
    const ax=u-x-ox,ay=v-y-oy;
    const px=Math.round((c*ax+s*ay)/sx+ox),py=Math.round((-s*ax+c*ay)/sy+oy);
    if(px>=0&&px<w&&py>=0&&py<h){const i=(py*w+px)*4;out.set(buf.subarray(i,i+4),(v*w+u)*4);}
  }
  return out;
}
class Studio{
  constructor(s){this.s=validate(clone(s));this.memo=new Map();this.timeline=[];this.cursor=0;this.snapshots=new Map([[0,canonical(this.s)]]);}
  state(){return clone(this.s);}
  serialized(){return canonical(this.s);}
  change(edits){
    assert(Array.isArray(edits)&&edits.length>=1&&edits.length<=32,'Bad transaction size.');
    const doc=this.state(), forward=[],inverse=[];
    for(const ed of edits){
      let ob=doc,k,old,v;
      assert(ed&&typeof ed.op==='string','Bad operation.');
      if(ed.op==='pixel'){
        assert(keys(ed,['op','doc','x','y','rgba'])&&id(ed.doc)&&own(doc.documents,ed.doc)&&rgba(ed.rgba),'Bad pixel edit.');
        const m=doc.documents[ed.doc];
        assert(m.type==='MossCanvas'&&num(ed.x,0,m.w-1)&&num(ed.y,0,m.h-1),'Pixel out of bounds.');
        const off=(ed.y*m.w+ed.x)*4;
        old=m.rgba.slice(off,off+4);m.rgba.splice(off,4,...ed.rgba);
        forward.push(clone(ed));inverse.unshift({...ed,rgba:old});continue;
      }
      if(ed.op==='field'){
        assert(keys(ed,['op','doc','node','key','value'])&&id(ed.doc)&&id(ed.node)&&own(doc.documents,ed.doc),'Bad field edit.');
        const m=doc.documents[ed.doc];
        assert(m.type==='MossGraph'&&own(m.nodes,ed.node),'Missing graph node.');
        ob=m.nodes[ed.node];k=ed.key;
        const optional=transforms.includes(k)&&['move','plane3d'].includes(ob.kind);
        assert(optional||['x','y','z','in','top','bottom','source'].includes(k)&&own(ob,k),'Read-only or unknown field.');
        old=own(ob,k)?ob[k]:null;v=ed.value;
        inverse.unshift({...ed,value:old});
        if(optional&&v===null){delete ob[k];forward.push(clone(ed));continue;}
      }else if(ed.op==='workspace'){
        assert(keys(ed,['op','workspace','active']),'Invalid workspace switch.');
        inverse.unshift({op:'workspace',workspace:doc.workspace,active:doc.active});
        doc.workspace=ed.workspace;doc.active=ed.active;forward.push(clone(ed));continue;
      }else throw Error('Unknown operation.');
      ob[k]=v;forward.push(clone(ed));
    }
    return {doc:validate(doc),forward,inverse};
  }
  transact(edits){
    assert(this.cursor<128,'History limit; export a new base snapshot.');
    const t=this.change(edits);this.s=t.doc;
    this.timeline.splice(this.cursor);this.timeline.push({forward:t.forward,inverse:t.inverse});
    for(const n of this.snapshots.keys())if(n>this.cursor)this.snapshots.delete(n);
    this.cursor++;
    if(this.cursor%8===0)this.snapshots.set(this.cursor,this.serialized());
    return this.serialized();
  }
  undo(){if(this.cursor){this.s=this.change(this.timeline[this.cursor-1].inverse).doc;this.cursor--;}return this.serialized();}
  redo(){if(this.cursor<this.timeline.length){this.s=this.change(this.timeline[this.cursor].forward).doc;this.cursor++;}return this.serialized();}
  restoreSnapshot(at){
    assert(this.snapshots.has(at),'Snapshot not present.');
    this.s=validate(JSON.parse(this.snapshots.get(at)));this.cursor=at;return this.serialized();
  }
  evaluate(){
    const doc=this.s.documents[this.s.active], stats={calculated:[],reused:[]};
    if(doc.type==='MossCanvas')return {w:doc.w,h:doc.h,rgba:Uint8Array.from(doc.rgba),stats};
    const local=new Map(), w=doc.w,h=doc.h;
    const nodes=doc.nodes;
    const walk=k=>{
      if(local.has(k))return local.get(k);
      const n=nodes[k], args=deps(n).map(walk);
      const source=n.kind==='canvas'?this.s.documents[n.source]:null;
      const sig=canonical([w,h,n,source,args.map(x=>x.entry)]);
      // Parent signatures depend on child generation IDs, not duplicated pixel payloads.
      const address=this.s.active+':'+k;let cache=this.memo.get(address);
      if(cache&&cache.sig===sig){stats.reused.push(k);}
      else{
        let raw;
        if(source)raw=blit(Uint8Array.from(source.rgba),source.w,source.h,w,h,0,0);
        else if(n.kind==='over')raw=blend(args[0].raw,args[1].raw);
        else {const z=n.kind==='plane3d'?Math.round(n.z*(n.sz??100)/100):0;raw=affine(args[0].raw,w,h,n,n.x+z,n.y-Math.trunc(z/2));}
        const entry=(this.generation=(this.generation||0)+1);
        cache={sig,entry,raw};this.memo.set(address,cache);stats.calculated.push(k);
      }
      local.set(k,cache);return cache;
    };
    return {w,h,rgba:new Uint8Array(walk(this.s.workspace==='3d'?doc.spatial:doc.output).raw),stats};
  }
}
publish({schema,registry,canonical,validate,Studio});
})(x=>{if(typeof module!=='undefined'&&module.exports)module.exports=x;else globalThis.MossCreative=x;});
