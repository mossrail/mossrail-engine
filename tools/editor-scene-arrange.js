/* Serializable scene arrangement operations on a validated editor snapshot. */
(function(root){
'use strict';
const copy=value=>JSON.parse(JSON.stringify(value));
const encoder=new TextEncoder();
const tracksOf=doc=>doc.visual?.motion?.tracks;
const own=(obj,key)=>obj&&Object.hasOwn(obj,key);
const nonzero=(m)=>Math.abs(m[0]*m[3]-m[1]*m[2])>1e-12;
function fail(message){throw Error(message)}
function offset(node,tracks,delta){
 const shift=local=>{local.position=[local.position[0]+delta[0],local.position[1]+delta[1]]};
 shift(node.local);
 if(own(tracks,node.id))for(const pose of tracks[node.id])shift(pose.local);
}
function distinct(label,names){
 for(let count=1;;count++){
  const suffix=count===1?' cópia':' cópia · '+count;let head='';
  for(const c of label){
   if(encoder.encode(head+c+suffix).length>128)break;
   head+=c;
  }
  const id=head+suffix;
  if(!names.has(id)){names.add(id);return id;}
 }
}
function edit(snapshot,op){
 const doc=copy(snapshot.doc), table=new Map(doc.nodes.map(node=>[node.id,node]));
 const names=new Set(table.keys()), selected=new Set(snapshot.selected.filter(id=>table.has(id)));
 const tracks=tracksOf(doc);
 const chosen=doc.nodes.filter(node=>selected.has(node.id));
 const roots=chosen.filter(node=>{
  for(let id=node.parent;id!==null;id=table.get(id).parent)if(selected.has(id))return false;
  return true;
 });
 const primary=roots.find(node=>node.id===snapshot.primary)??roots.at(-1);
 const finish=(nodes,preferred)=>({doc,selected:nodes.map(n=>n.id),primary:preferred??nodes.at(-1)?.id??null});
 const required=n=>{
  if(roots.length<n)fail('Selecione pelo menos '+n+' ramos independentes.');
  if(typeof snapshot.locked==='function'&&roots.some(node=>snapshot.locked(node.id)))fail('Há ramos bloqueados na seleção.');
 };
 const capacity=extra=>{if(doc.nodes.length+extra>16384)fail('A cena atingiria o limite de nós.')};
 if(op==='group'){
  required(2);capacity(1);
  const parent=roots[0].parent;
  if(roots.some(node=>node.parent!==parent))fail('Agrupe somente ramos com o mesmo pai direto.');
  let i=1;while(names.has('Grupo '+i))i++;
  const [x,y]=roots.reduce((p,n)=>[p[0]+n.local.position[0]/roots.length,p[1]+n.local.position[1]/roots.length],[0,0]);
  const group={id:'Grupo '+i,parent,local:{position:[x,y],rotation_degrees:0,scale:[1,1]}};
  doc.nodes.splice(doc.nodes.indexOf(roots[0]),0,group);
  for(const node of roots){node.parent=group.id;offset(node,tracks,[-x,-y]);}
  return finish([group]);
 }
 if(op==='ungroup'){
  required(1);
  if(roots.length!==1)fail('Selecione somente um grupo.');
  const group=roots[0],l=group.local;
  if(!/^Grupo [1-9][0-9]*$/.test(group.id)||group.collider2d||own(doc.visual?.sprites,group.id)||own(tracks,group.id)||
       l.rotation_degrees%360!==0||l.scale[0]!==1||l.scale[1]!==1)
   fail('Só é possível desagrupar um organizador sem escala, rotação, sprite, colisor ou trilha.');
  const children=doc.nodes.filter(n=>n.parent===group.id);
  if(!children.length)fail('O grupo não contém nós.');
  if(typeof snapshot.locked==='function'&&children.some(node=>snapshot.locked(node.id)))fail('Há filhos bloqueados no grupo.');
  for(const n of children){n.parent=group.parent;offset(n,tracks,l.position);}
  doc.nodes=doc.nodes.filter(n=>n!==group);
  return finish(children);
 }
 if(op==='duplicate'){
  required(1);
  const children=new Map(doc.nodes.map(n=>[n.id,[]]));
  for(const n of doc.nodes)if(n.parent!==null)children.get(n.parent).push(n);
  const pending=[...roots], ids=new Set();
  while(pending.length){const n=pending.pop();ids.add(n.id);for(const c of children.get(n.id))pending.push(c);}
  capacity(ids.size);
  const source=doc.nodes.filter(n=>ids.has(n.id)), renames=new Map();
  for(const n of source)renames.set(n.id,distinct(n.id,names));
  const cloned=source.map(n=>({...copy(n),id:renames.get(n.id),parent:renames.get(n.parent)??n.parent}));
  for(const field of [doc.visual?.sprites,tracks]){
   if(!field)continue;
   for(const [old,id] of renames)if(own(field,old))field[id]=copy(field[old]);
  }
  doc.nodes.push(...cloned);
  const clonedRoots=roots.map(n=>({id:renames.get(n.id)}));
  return finish(clonedRoots,renames.get(primary.id));
 }
 if(!['align-x','align-y','spread-x','spread-y'].includes(op))fail('Ação de arranjo desconhecida.');
 const spread=op.startsWith('spread-'), axis=op.endsWith('-x')?0:1;
 required(spread?3:2);
 const position=n=>snapshot.world.get(n.id)[4+axis];
 const sorted=roots.slice().sort((a,b)=>position(a)-position(b));
 const first=position(sorted[0]),last=position(sorted.at(-1));
 for(const [i,node] of sorted.entries()){
  const delta=(spread? first+(last-first)*i/(sorted.length-1):position(primary))-position(node);
  if(delta===0)continue;
  const w=[axis===0?delta:0,axis===1?delta:0],mat=node.parent===null?[1,0,0,1]:snapshot.world.get(node.parent);
  if(!nonzero(mat))fail('Não é possível mover através de um pai com escala degenerada.');
  const [a,b,c,d]=mat,det=a*d-b*c;
  offset(node,tracks,[(d*w[0]-c*w[1])/det,(a*w[1]-b*w[0])/det]);
 }
 return finish(chosen,snapshot.primary);
}
const ACTIONS=[
 ['align-x','Alinhar X','Pivôs na mesma coluna que a seleção principal.'],
 ['align-y','Alinhar Y','Pivôs na mesma linha que a seleção principal.'],
 ['spread-x','Distribuir X','Espaçar pivôs em X; preserva as duas pontas.'],
 ['spread-y','Distribuir Y','Espaçar pivôs em Y; preserva as duas pontas.'],
 ['group','Agrupar','Criar um organizador para ramos com o mesmo pai.'],
 ['ungroup','Desagrupar','Remover o organizador, preservando os filhos.'],
 ['duplicate','Duplicar ramos','Materializar cópias independentes com poses e colisores.'],
 ['instantiate','Instanciar ramo de arquivo','Abre o importador de ramo, como cópia editável.'],
];
function install({snapshot,apply,status,locked}){
 const d=root.document;
 if(d.getElementById('ms-arrange-dialog'))return false;
 const menu=d.querySelector('.file-menu [data-run="undo"]')?.closest('details');
 const actions=menu?.querySelector('.menu-actions');
 if(!actions||typeof snapshot!=='function'||typeof apply!=='function')return false;
 function el(tag,text,id){
  const e=d.createElement(tag);if(text)e.textContent=text;if(id)e.id=id;
  if(tag==='button')e.type='button';return e;
 }
 const entry=el('button','Organizar seleção','ms-arrange-open');
 entry.setAttribute('aria-haspopup','dialog');entry.setAttribute('aria-controls','ms-arrange-dialog');
 const panel=el('dialog','','ms-arrange-dialog');panel.className='ms-arrange-dialog';
 panel.setAttribute('aria-labelledby','ms-arrange-title');
 const top=el('div');top.className='ms-arrange-top';
 const close=el('button','Fechar','ms-arrange-close');
 top.append(el('h2','Organizar seleção','ms-arrange-title'),close);
 const count=el('p','','ms-arrange-selection');
 const grid=el('div');grid.className='ms-arrange-grid';
 const feedback=el('p','','ms-arrange-feedback');feedback.setAttribute('role','status');
 function dismiss(){panel.close();menu.querySelector('summary')?.focus();}
 function refresh(){const state=snapshot();count.textContent=state.selected.length+' nós selecionados · alinhamento pelo pivô no mundo.';}
 const labels={
  'align-x':'Alinhamento aplicado em X.','align-y':'Alinhamento aplicado em Y.',
  'spread-x':'Distribuição aplicada em X.','spread-y':'Distribuição aplicada em Y.',
  group:'Grupo criado.',ungroup:'Grupo removido.',duplicate:'Ramos duplicados.',
 };
 for(const [op,name,hint] of ACTIONS){
  const b=el('button','', 'ms-arrange-'+op),t=el('small',hint);
  b.append(el('strong',name),t);
  b.setAttribute('aria-label',name);
  b.onclick=()=>{
   try{
    if(op==='instantiate'){
     const action=d.getElementById('prefab-import');if(!action||action.disabled)fail('O importador de ramo não está disponível.');
     dismiss();action.click();return;
    }
    const result=edit({...snapshot(),locked},op);
    apply(result,labels[op]);
    feedback.textContent=d.getElementById('status')?.textContent||labels[op];
    refresh();
   }catch(e){feedback.textContent=e.message;if(typeof status==='function')status(e.message,true);}
  };
  grid.append(b);
 }
 entry.onclick=()=>{menu.open=false;feedback.textContent='';refresh();panel.showModal();close.focus();};
 panel.addEventListener('cancel',event=>{event.preventDefault();dismiss();});
 close.onclick=dismiss;
 panel.append(top,count,grid,feedback);
 actions.append(entry);d.body.append(panel);
 return true;
}
const api=Object.freeze({edit,install});
if(typeof module==='object'&&module.exports)module.exports=api;
else root.MossrailEditorSceneArrange=api;
})(globalThis);
