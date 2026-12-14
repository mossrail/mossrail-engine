(()=>{'use strict';
const MAX=256,BLANKS='._~-:+=?/|;!@#$%^&*()[]{}<>ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';
const dimension=v=>Number.isInteger(v)&&v>0&&v<=MAX;
const symbol=v=>typeof v==='string'&&/^[\x21-\x7e]$/.test(v);
const shade=v=>typeof v==='string'&&/^#[0-9a-f]{6}$/i.test(v);
function clone(src){
 if(!src||!dimension(src.tile)||!Array.isArray(src.rows)||src.rows.length>MAX||
    src.rows.some(r=>typeof r!=='string'||r.length>MAX||[...r].length!==r.length)||
    !src.palette||typeof src.palette!=='object'||Array.isArray(src.palette)||
    Object.entries(src.palette).some(([k,v])=>k.length!==1||!shade(v)))
  throw Error('Formato de terreno incompatível com edição: use o tilemap 2D de símbolos de 1 unidade.');
 return {tile:src.tile,rows:[...src.rows],palette:Object.assign(Object.create(null),src.palette)};
}
const blankFor=(m,prefer='.')=>[...new Set([prefer,...BLANKS])].find(c=>!Object.hasOwn(m.palette,c));
function size(map){return [Math.max(0,...map.rows.map(r=>r.length)),map.rows.length];}
function resize(src,w,h,tile,permitCrop=false){
 if(![w,h,tile].every(dimension))throw Error('Colunas, linhas e tamanho: use 1 a 256.');
 const out=src?clone(src):{tile,rows:[],palette:Object.assign(Object.create(null),{'#':'#77836e'})};
 if(!permitCrop&&out.rows.some((row,y)=>[...row].some((c,x)=>
       (x>=w||y>=h)&&Object.hasOwn(out.palette,c))))
  throw Error('O corte remove tiles visíveis. Marque “Permitir cortar tiles” para continuar.');
 const geom=size(out);
 const needsPad=h>geom[1]||out.rows.slice(0,h).some(r=>r.length<w);
 const pad=needsPad?blankFor(out):'';
 if(needsPad&&pad===undefined)throw Error('Reserve um símbolo da paleta para células vazias.');
 out.rows=Array.from({length:h},(_,i)=>(out.rows[i]??'').slice(0,w).padEnd(w,pad));
 out.tile=tile;
 return out;
}
function upsert(src,k,c){
 const out=clone(src);
 if(!symbol(k)||!shade(c))throw Error('Use um símbolo ASCII visível e uma cor no formato #RRGGBB.');
 out.palette[k]=c.toLowerCase();return out;
}
function removeColor(src,k){
 const out=clone(src);
 if(!Object.hasOwn(out.palette,k))throw Error('Símbolo não está na paleta.');
 if(out.rows.some(r=>r.includes(k)))throw Error('Este símbolo ainda pinta células. Troque os tiles antes de remover.');
 delete out.palette[k];return out;
}
function flood(src,x,y,k){
 const out=clone(src), grid=out.rows.map(r=>r.split(''));
 if(!Number.isInteger(x)||!Number.isInteger(y)||grid[y]?.[x]===undefined)throw Error('Coordenada fora do terreno.');
 // A visible brush must be registered. A null brush means clear to an unregistered symbol.
 const target=k===null?blankFor(out):k;
 if(target===undefined||(k!==null&&!Object.hasOwn(out.palette,target)))throw Error('Escolha um tile existente ou reserve um símbolo vazio.');
 const start=grid[y][x];
 if(start===target)return {map:out,cells:0};
 const queue=new Int32Array(MAX*MAX);
 let into=0,from=0;
 const visit=(a,b)=>{
  if(grid[b]?.[a]!==start)return;
  grid[b][a]=target;
  queue[into++]=b*MAX+a;
 };
 visit(x,y);
 while(from<into){
  const q=queue[from++], b=q>>8,a=q&255;
  visit(a-1,b);visit(a+1,b);visit(a,b-1);visit(a,b+1);
 }
 out.rows=grid.map(r=>r.join(''));
 return {map:out,cells:into};
}
function e(tag,text,attrs={}){
 const n=document.createElement(tag);if(text)n.textContent=text;
 for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);
 return n;
}
function b(title,id){return e('button',title,{type:'button',id});}
function label(box,title,control){const l=e('label',title);l.append(control);box.append(l);return control;}
let connected=false;
function mount({read,commit}){
 if(connected)return;
 const menu=document.querySelector('.file-menu [data-run="map-art"]')?.closest('details');
 const target=menu?.querySelector('.menu-actions');
 if(!target)return;
 connected=true;
 const trigger=b('Editar terreno 2D','mr-terrain-open');
 trigger.setAttribute('aria-haspopup','dialog');target.append(trigger);
 const form=e('dialog','',{id:'mr-terrain-dialog','aria-labelledby':'mr-terrain-title'});
 const header=e('div','',{class:'mr-terrain-line mr-terrain-head'});
 const close=b('Fechar','mr-terrain-close');
 header.append(e('strong','Terreno 2D',{id:'mr-terrain-title'}),close);form.append(header);
 const panel=e('div','',{class:'mr-terrain-content'});form.append(panel);
 const dims=e('fieldset');dims.append(e('legend','Grade de tiles'));
 const dimensionField=(title,id,n)=>label(dims,title,e('input','',{type:'number',id,min:'1',max:'256',step:'1',value:n}));
 const cols=dimensionField('Colunas','mr-terrain-cols','24'), rows=dimensionField('Linhas','mr-terrain-rows','16');
 const tile=dimensionField('Unidades por tile','mr-terrain-tile','16');
 const crop=label(dims,'Permitir cortar tiles',e('input','',{type:'checkbox',id:'mr-terrain-crop'}));
 const apply=b('Aplicar grade','mr-terrain-apply');dims.append(apply);panel.append(dims);
 const palette=e('fieldset');palette.append(e('legend','Paleta'));
 const kinds=label(palette,'Tiles cadastrados',e('select','',{id:'mr-terrain-colors'}));
 const key=label(palette,'Símbolo do tile',e('input','',{id:'mr-terrain-key',maxlength:'1',placeholder:'#'}));
 const color=label(palette,'Cor hexadecimal',e('input','',{id:'mr-terrain-color',maxlength:'7',placeholder:'#77836e'}));
 const set=b('Salvar cor','mr-terrain-color-set'),remove=b('Excluir cor não usada','mr-terrain-color-remove');
 palette.append(set,remove);panel.append(palette);
 const fill=e('fieldset');fill.append(e('legend','Preenchimento conectado'));
 const fx=label(fill,'Coluna X',e('input','',{id:'mr-terrain-fill-x',type:'number',min:'0',max:'255',value:'0'}));
 const fy=label(fill,'Linha Y',e('input','',{id:'mr-terrain-fill-y',type:'number',min:'0',max:'255',value:'0'}));
 const brush=label(fill,'Preencher com',e('select','',{id:'mr-terrain-fill-brush'}));
 const fillButton=b('Preencher','mr-terrain-fill');fill.append(fillButton);panel.append(fill);
 const out=e('p','',{id:'mr-terrain-status',role:'status'});panel.append(out);
 document.body.append(form);
 function sync(){
  const current=read(), w=current?size(current)[0]:24,h=current?.rows.length??16;
  cols.value=w||1;rows.value=h||1;tile.value=current?.tile??16;crop.checked=false;
  apply.textContent=current?'Aplicar grade':'Criar grade vazia';
  crop.disabled=!current;palette.disabled=fill.disabled=!current;
  const prev=kinds.value;
  kinds.replaceChildren(e('option','Escolha para editar',{value:''}));
  brush.replaceChildren(e('option','Apagar para porção vazia',{value:''}));
  for(const [k,v] of Object.entries(current?.palette??{})){
   const content=k+' · '+v;
   kinds.append(e('option',content,{value:k}));brush.append(e('option',content,{value:k}));
  }
  kinds.value=Array.from(kinds.options).some(o=>o.value===prev)?prev:'';
  if(kinds.value){key.value=kinds.value;color.value=current.palette[kinds.value];}
 }
 function safe(action){
  try{action();}catch(err){out.textContent=err.message;}
 }
 function update(next,label){
  commit(next,label);sync();out.textContent=label;
 }
 trigger.addEventListener('click',()=>{menu.open=false;sync();out.textContent='';form.showModal();});
 close.addEventListener('click',()=>form.close());
 form.addEventListener('close',()=>menu.querySelector('summary')?.focus());
 apply.addEventListener('click',()=>safe(()=>{
  const before=read(), next=resize(before,cols.valueAsNumber,rows.valueAsNumber,tile.valueAsNumber,crop.checked);
  update(next,before?'Grade de terreno atualizada.':'Grade de terreno criada.');
 }));
 kinds.addEventListener('change',()=>{
  const m=read();if(!m)return;
  const k=kinds.value;key.value=k;color.value=m.palette[k]??'';
 });
 set.addEventListener('click',()=>safe(()=>{
  update(upsert(read(),key.value,color.value),'Cor de terreno salva.');
 }));
 remove.addEventListener('click',()=>safe(()=>{
  update(removeColor(read(),key.value),'Cor de terreno excluída.');
  key.value=color.value='';
 }));
 fillButton.addEventListener('click',()=>safe(()=>{
  const {map,cells}=flood(read(),fx.valueAsNumber,fy.valueAsNumber,brush.value||null);
  if(cells)update(map,cells+' tiles preenchidos.');else out.textContent='Nenhum tile precisou mudar.';
 }));
}
globalThis.MossrailSceneTerrain=Object.freeze({mount,resize,upsert,removeColor,flood});
})();
