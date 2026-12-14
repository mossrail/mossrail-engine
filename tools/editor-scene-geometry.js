(()=>{'use strict';
const LIMIT=1e6,MAX_FEATURES=32,MAX_POINTS=32;
const empty=()=>({version:1,splines:[],volumes:[]});
const number=v=>typeof v==='number'&&Number.isFinite(v)&&Math.abs(v)<=LIMIT;
const point=v=>Array.isArray(v)&&v.length===2&&v.every(number);
const obj=v=>v&&typeof v==='object'&&!Array.isArray(v);
const has=(v,keys)=>obj(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
const validId=id=>typeof id==='string'&&/^[a-z][a-z0-9-]{0,31}$/.test(id);
const name=n=>typeof n==='string'&&n===n.trim()&&n.length>=1&&n.length<=72&&!/[\u0000-\u001f\u007f]/.test(n);
function clean(src){
 if(!has(src,['version','splines','volumes'])||src.version!==1)throw Error('Geometria: esperado formato versão 1.');
 const out=empty(),ids=new Set();
 for(const kind of ['splines','volumes']){
  const rows=src[kind];
  if(!Array.isArray(rows)||rows.length>MAX_FEATURES)throw Error('Geometria: até 32 itens por tipo.');
  for(const v of rows){
   const spline=kind==='splines';
   if(!has(v,spline?['id','label','closed','points']:['id','label','min','max'])||
      !validId(v.id)||ids.has(v.id)||!name(v.label))throw Error('Geometria: ID ou nome inválido.');
   ids.add(v.id);
   if(spline){
    if(typeof v.closed!=='boolean'||!Array.isArray(v.points)||v.points.length<(v.closed?3:2)||
       v.points.length>MAX_POINTS||!v.points.every(point)||
       v.points.some((p,i)=>i>0&&p[0]===v.points[i-1][0]&&p[1]===v.points[i-1][1])||
       (v.closed&&v.points[0][0]===v.points.at(-1)[0]&&v.points[0][1]===v.points.at(-1)[1]))
     throw Error('Spline: use de 2 a 32 âncoras consecutivas distintas (3 ou mais se fechada).');
    out[kind].push({id:v.id,label:v.label,closed:v.closed,points:v.points.map(p=>[...p])});
   }else{
    if(!point(v.min)||!point(v.max)||!v.min.every((x,i)=>x<v.max[i]))
     throw Error('Volume 2D: largura e altura devem ser positivas.');
    out[kind].push({id:v.id,label:v.label,min:[...v.min],max:[...v.max]});
   }
  }
 }
 return out;
}
const d=(a,b)=>Math.hypot(b[0]-a[0],b[1]-a[1]);
function curve(points,closed=false){
 const n=points.length;
 if(n<2)return points.slice();
 if(n===2)return points.slice();
 const N=24,out=[[...points[0]]];
 const at=i=>points[closed?((i+n)%n):Math.max(0,Math.min(n-1,i))];
 for(let i=0;i<(closed?n:n-1);i++){
  const a=at(i-1),b=at(i),c=at(i+1),g=at(i+2);
  for(let j=1;j<=N;j++){
   const t=j/N,t2=t*t,t3=t*t2;
   out.push([0,1].map(k=>0.5*((2*b[k])+(-a[k]+c[k])*t+
        (2*a[k]-5*b[k]+4*c[k]-g[k])*t2+(-a[k]+3*b[k]-3*c[k]+g[k])*t3)));
  }
 }
 return out;
}
function length(points){return points.reduce((sum,p,i)=>sum+(i?d(points[i-1],p):0),0);}
const formatter=new Intl.NumberFormat('pt-BR',{maximumFractionDigits:3});
const fmt=n=>formatter.format(n);
const distance=(a,b)=>d(a,b);
let api=null;
function elem(tag,text,attrs={}){
 const node=document.createElement(tag);
 if(text)node.textContent=text;
 for(const [k,v] of Object.entries(attrs))node.setAttribute(k,v);
 return node;
}
const btn=(txt,id)=>elem('button',txt,{id,type:'button'});
function mount(bridge){
 if(api)return;
 const {canvas,read,worldAt,paint,preview,commit}=bridge,viewport=canvas?.parentElement;
 const menu=document.querySelector('.file-menu [data-run="fit-art"]')?.closest('details');
 if(!viewport||!menu?.querySelector('.menu-actions'))return;
 const tool=btn('Medidas e geometria','mr-geometry-open');
 menu.querySelector('.menu-actions').append(tool);
 tool.setAttribute('aria-controls','mr-geometry');
 tool.setAttribute('aria-expanded','false');
 const section=elem('section','',{id:'mr-geometry',hidden:'','aria-label':'Medidas e geometria da cena'});
 const top=elem('div','',{class:'mr-geo-line'});
 top.append(elem('strong','Geometria 2D'));
 const close=btn('Fechar','mr-geo-close');
 top.append(close);
 const mode=elem('select','',{id:'mr-geo-mode','aria-label':'Ferramenta de geometria'});
 for(const [id,title] of [['measure','Régua'],['splines','Spline'],['volumes','Volume 2D']])
  mode.append(elem('option',title,{value:id}));
 const info=elem('output','',{id:'mr-geo-info','aria-live':'polite'});
 const coords=elem('div','',{class:'mr-geo-line mr-geo-coordinates'});
 const x=elem('input','',{id:'mr-geo-x',type:'number',step:'any','aria-label':'Coordenada mundial X',placeholder:'X'});
 const y=elem('input','',{id:'mr-geo-y',type:'number',step:'any','aria-label':'Coordenada mundial Y',placeholder:'Y'});
 const add=btn('Adicionar','mr-geo-add');coords.append(x,y,add);
 const caption=elem('div','',{class:'mr-geo-line'});
 const title=elem('input','',{id:'mr-geo-label',maxlength:'72','aria-label':'Nome da geometria',placeholder:'Nome'});
 const closed=elem('input','',{id:'mr-geo-closed',type:'checkbox'});
 const closeLabel=elem('label','Fechar caminho',{id:'mr-geo-closed-label'});
 closeLabel.prepend(closed);caption.append(title,closeLabel);
 const controls=elem('div','',{class:'mr-geo-line'});
 const save=btn('Salvar','mr-geo-save'),remove=btn('Excluir','mr-geo-delete');
 const back=btn('Último ponto','mr-geo-back'),reset=btn('Nova','mr-geo-reset');
 controls.append(save,remove,back,reset);
 const library=elem('select','',{id:'mr-geo-library','aria-label':'Editar geometria existente'});
 const status=elem('output','',{id:'mr-geo-status',role:'status'});
 section.append(top,mode,coords,info,caption,controls,library,status);
 viewport.append(section);

 let draft=[], editing=null, recordRef, storedCurves=[], show=false;
 function data(){return read()??empty();}
 function volume(pts){
  if(pts.length!==2)return null;
  return {min:[Math.min(pts[0][0],pts[1][0]),Math.min(pts[0][1],pts[1][1])],
          max:[Math.max(pts[0][0],pts[1][0]),Math.max(pts[0][1],pts[1][1])]};
 }
 function sync(){
  const kind=mode.value,r=data(),ruler=kind==='measure',spline=kind==='splines';
  caption.hidden=library.hidden=save.hidden=remove.hidden=ruler;
  closeLabel.hidden=!spline;
  if(!ruler){
   library.replaceChildren(elem('option','Geometrias salvas',{value:''}));
   for(const a of r[kind])library.append(elem('option',a.label,{value:a.id}));
   library.value=editing??'';
  }
  remove.disabled=!editing;
  back.disabled=draft.length===0;
  save.disabled=ruler||draft.length<(spline?(closed.checked?3:2):2);
  const measured=ruler?(draft.length===2?'Distância: '+fmt(distance(...draft))+' u':'Coloque dois pontos.'):
       spline?(draft.length>=2?'Comprimento aprox.: '+fmt(length(curve(draft,closed.checked&&draft.length>=3)))+' u':'Coloque as âncoras.') :
       (draft.length===2?'Área 2D: '+fmt(Math.abs((draft[1][0]-draft[0][0])*(draft[1][1]-draft[0][1])))+' u²':'Coloque cantos opostos.');
  info.textContent=measured+' ('+draft.length+' pontos)';
 }
 function clear(){draft=[];editing=null;title.value='';closed.checked=false;status.textContent='';sync();}
 function append(p){
  if(!point(p)){status.textContent='Informe X e Y finitos entre −1.000.000 e 1.000.000.';return;}
  const spline=mode.value==='splines';
  if(spline&&draft.length===MAX_POINTS){status.textContent='Uma spline aceita até 32 âncoras.';return;}
  if(!spline&&draft.length===2)draft=[];
  draft.push(p);status.textContent='';sync();paint();
 }
 function changed(open){
  if(open&&preview()){mode.disabled=true;status.textContent='Volte à aba Cena para editar.';}
  else mode.disabled=false;
  show=open;section.hidden=!show;tool.setAttribute('aria-expanded',String(show));
  if(open)mode.focus();else{
   clear();menu.querySelector('summary')?.focus();
  }
  paint();
 }
 tool.addEventListener('click',()=>{menu.open=false;changed(!show);});
 close.addEventListener('click',()=>changed(false));
 document.addEventListener('keydown',e=>{if(show&&e.key==='Escape'&&section.contains(document.activeElement)){e.preventDefault();changed(false);}});
 mode.addEventListener('change',()=>{clear();paint();});
 closed.addEventListener('change',()=>{sync();paint();});
 add.addEventListener('click',()=>{if(!preview())append([x.valueAsNumber,y.valueAsNumber]);});
 canvas.addEventListener('pointerdown',e=>{
  if(!show||preview()||e.button!==0||!e.isPrimary)return;
  e.preventDefault();e.stopImmediatePropagation();
  const p=worldAt(e).map(v=>Math.round(v*1000)/1000);
  append(p);
 },true);
 back.addEventListener('click',()=>{draft.pop();sync();paint();});
 reset.addEventListener('click',()=>{clear();paint();});
 library.addEventListener('change',()=>{
  const a=data()[mode.value]?.find(q=>q.id===library.value);
  if(!a){clear();paint();return;}
  editing=a.id;title.value=a.label;closed.checked=!!a.closed;
  draft=(a.points??[a.min,a.max]).map(p=>[...p]);status.textContent='';sync();paint();
 });
 save.addEventListener('click',()=>{
  if(preview())return;
  try{
   const kind=mode.value,next=clean(data()),s=kind==='splines';
   let counter=1,id=editing;
   if(!id){
    const used=new Set([...next.splines,...next.volumes].map(v=>v.id));
    do{id=(s?'spline-':'volume-')+counter++;}while(used.has(id));
   }
   const label=title.value.trim()||(s?'Spline ':'Volume ')+id.split('-').at(-1);
   const shape=s?{id,label,closed:closed.checked,points:draft.map(p=>[...p])}:{id,label,...volume(draft)};
   const i=next[kind].findIndex(v=>v.id===id);
   if(i<0)next[kind].push(shape);else next[kind][i]=shape;
   const cleaned=clean(next);
   commit(cleaned,s?'Spline salva.':'Volume 2D salvo.');
   clear();
  }catch(e){status.textContent=e.message;}
 });
 remove.addEventListener('click',()=>{
  if(!editing||preview())return;
  const kind=mode.value,next=clean(data());
  next[kind]=next[kind].filter(v=>v.id!==editing);
  commit(next,'Geometria excluída.');clear();
 });

 function draw(g,sx,sy){
  const r=read();
  if(recordRef!==r){
   recordRef=r;storedCurves=(r?.splines??[]).map(s=>curve(s.points,s.closed));
   if(editing)clear();else sync();
  }
  const drawPath=(ps,color,fill=null)=>{
   if(!ps.length)return;
   g.beginPath();
   for(let i=0;i<ps.length;i++)g[i?'lineTo':'moveTo'](sx(ps[i][0]),sy(ps[i][1]));
   if(fill){g.closePath();g.fillStyle=fill;g.fill();}
   g.strokeStyle=color;g.stroke();
  };
  const drawVolume=(v,col,fill)=>{
   if(!v)return;
   const [l,t]=v.min,[r,b]=v.max;
   drawPath([[l,t],[r,t],[r,b],[l,b]],col,fill);
  };
  g.save();g.lineWidth=2;
  for(const {min,max} of r?.volumes??[])drawVolume({min,max},'#7cdccb','#7cdccb23');
  for(const ps of storedCurves)drawPath(ps,'#ffcd7b');
  if(show&&draft.length){
   g.setLineDash([4,3]);
   if(mode.value==='volumes')drawVolume(volume(draft),'#ebfaf8','#ebfaf823');
   else drawPath(mode.value==='splines'?curve(draft,closed.checked&&draft.length>=3):draft,'#ebfaf8');
   g.setLineDash([]);
   for(const p of draft){
    g.beginPath();g.arc(sx(p[0]),sy(p[1]),4,0,Math.PI*2);
    g.fillStyle='#191929';g.fill();g.strokeStyle='#ebfaf8';g.stroke();
   }
  }
  g.restore();
 }
 function syncPreview(){
  const blocked=preview();
  section.toggleAttribute('data-preview',blocked);
  if(blocked)status.textContent='Volte à aba Cena para usar a geometria.';
  else if(status.textContent==='Volte à aba Cena para usar a geometria.')status.textContent='';
  mode.disabled=blocked;
 }
 const observer=new MutationObserver(syncPreview);
 observer.observe(viewport,{attributes:true,attributeFilter:['data-mode']});
 api={draw};
 sync();syncPreview();
}
globalThis.MossrailSceneGeometry=Object.freeze({clean,mount,draw:(...a)=>api?.draw(...a),distance,curve,length});
})();
