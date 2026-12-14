/* Staged, offline, read-only handoff from the Editor Tools menu. */
(()=>{
'use strict';
const SHA=/^[a-f0-9]{64}$/,TX=/^[0-9]{20}-[a-f0-9]{16}$/;
const MAX_SCENE=8*1024*1024,MAX_RECEIPT=128*1024,MAX_NODES=16384,MAX_QUEUE=32,MAX_COORD=1e9;
const fields={position:'Posição local',scale:'Escala local',rotation_degrees:'Rotação local (graus)'};
const pairs={position:[0,0],scale:[1,1],rotation_degrees:0};
const encoding=new TextEncoder();
const object=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const own=(o,k)=>Object.hasOwn(o,k);
const typedHash=x=>typeof x==='string'&&SHA.test(x);
const typedTx=x=>typeof x==='string'&&TX.test(x);
const hasText=x=>typeof x==='string'&&!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(x);
const validId=x=>hasText(x)&&encoding.encode(x).length>=1&&encoding.encode(x).length<=128;
const validPath=x=>hasText(x)&&x.length<=512&&!/[<>:\\]/.test(x)&&x.endsWith('.json')&&
 x.split('/').length<=24&&x.split('/').every(p=>p&&!p.startsWith('.')&&encoding.encode(p).length<=180&&
 !/^(credentials|secrets|google-services)\.json$|^key\.properties$|\.(pem|key|p12|jks|keystore|env)$/i.test(p));
function require(test,message){if(!test)throw Error(message);}
async function read(input,max,missingMessage){
 const file=input.files?.[0];
 require(file,missingMessage);
 require(file.size>0&&file.size<=max,'Arquivo vazio ou fora do limite.');
 return await file.arrayBuffer();
}
function decode(bytes){
 let s;
 try{s=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes);}catch{throw Error('UTF-8 inválido.');}
 // Reject duplicate JSON keys before selecting a transform or validating a receipt.
 const stack=[];
 for(let i=0;i<s.length;i++){
  if(s[i]==='{')stack.push(new Set());
  else if(s[i]==='[')stack.push(null);
  else if(s[i]==='}'||s[i]===']')stack.pop();
  else if(s[i]==='"'){
   const start=i;
   while(++i<s.length){if(s[i]==='"')break;if(s[i]==='\\')i++;}
   let next=i+1;while(/[ \t\n\r]/.test(s[next]??'')) next++;
   const active=stack.at(-1);
   if(s[next]===':'&&active instanceof Set){
    let key;
    try{key=JSON.parse(s.slice(start,i+1));}catch{throw Error('JSON inválido.');}
    require(!active.has(key),'JSON com chaves repetidas.');
    active.add(key);
   }
  }
  require(stack.length<=64,'JSON excede a profundidade permitida.');
 }
 try{return JSON.parse(s);}catch{throw Error('JSON inválido.');}
}
const number=v=>typeof v==='number'&&Number.isFinite(v)&&Math.abs(v)<=MAX_COORD;
const pair=v=>Array.isArray(v)&&v.length===2&&v.every(number);
function coordinate(input){
 const value=input.value.trim();
 require(/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(value)&&number(Number(value)),
  'Use um número finito entre -1.000.000.000 e 1.000.000.000.');
 return Number(value);
}
async function revision(bytes){
 require(globalThis.crypto?.subtle,'SHA-256 indisponível neste navegador.');
 return [...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(c=>c.toString(16).padStart(2,'0')).join('');
}
function sceneNodes(bytes){
 const doc=decode(bytes);
 require(object(doc)&&doc.version===1&&Array.isArray(doc.nodes)&&doc.nodes.length>0&&doc.nodes.length<=MAX_NODES,
  'Selecione uma cena de grafo v1 com 1 a 16.384 nós.');
 const nodes=new Map();
 for(const n of doc.nodes){
  require(object(n)&&validId(n.id)&&!nodes.has(n.id),'IDs inválidos ou repetidos na cena.');
  const src=n.local;
  require(src===undefined||object(src),'Transformação local inválida na cena.');
  const local={};
  for(const k of Object.keys(fields)){
   const v=src&&own(src,k)?src[k]:pairs[k];
   require(k==='rotation_degrees'?number(v):pair(v),'Transformação local inválida na cena.');
   local[k]=v;
  }
  nodes.set(n.id,local);
 }
 return nodes;
}
function explainReceipt(doc,baseline){
 require(object(doc)&&doc.schema==='mossrail.editor-edit-result/v1'&&typeof doc.ok==='boolean',
  'Selecione um recibo Mossrail de entrega de edição v1.');
 if(!doc.ok){
  const d=doc.diagnostic;
  require(object(d)&&typeof d.code==='string'&&/^MR_[A-Z0-9_]{1,64}$/.test(d.code),
   'Recibo de erro fora do contrato.');
  if(d.code==='MR_CONFLICT'||d.code==='MR_REVISION'){
   const current=typedHash(d.current_revision)?' Revisão atual declarada: '+d.current_revision+'.':'';
   return 'Conflito de revisão no recibo. Não sobrescreva. Reinspecione a cena, fixe os novos bytes e refaça a proposta.'+current;
  }
  return 'Edição recusada no recibo ('+d.code+'). Nenhuma alteração é feita por este painel.';
 }
 const r=doc.result;
 require(object(r)&&r.schema===1&&validPath(r.path),'Resposta de transação fora do contrato.');
 const noChange=r.changed===false&&r.dry_run!==true&&typedHash(r.revision);
 const preview=r.dry_run===true&&typedHash(r.before)&&typedHash(r.after);
 const committed=typedTx(r.transaction)&&typedHash(r.before)&&typedHash(r.after)&&r.dry_run!==true;
 require(noChange||preview||committed,'Resposta de transação sem revisão verificável no formato.');
 const before=noChange?r.revision:r.before,after=noChange?r.revision:r.after;
 const mismatch=baseline&&(r.path!==baseline.path||before!==baseline.revision);
 const warning=mismatch?' O caminho ou revisão do recibo não corresponde à base fixada.':'';
 const label=noChange?'O recibo declara que não houve mudança.':preview?'O recibo relata apenas a prévia; nada foi aplicado.':
  'O recibo declara transação '+r.transaction+'.';
 return label+' Caminho: '+r.path+'. Revisão anterior: '+before+'. Revisão posterior: '+after+'.'+warning;
}
function mount(){
 const menu=[...document.querySelectorAll('.file-menu details')].find(d=>d.querySelector('summary')?.textContent.trim()==='Ferramentas');
 const actions=menu?.querySelector('.menu-actions');
 if(!actions||document.getElementById('scene-open-collab-handoff'))return;
 const el=(tag,label,attr={})=>{
  const node=document.createElement(tag);if(label)node.textContent=label;
  for(const [k,v] of Object.entries(attr))node.setAttribute(k,v);
  return node;
 };
 const id=k=>'collab-handoff-'+k;
 const button=(k,label)=>el('button',label,{id:id(k),type:'button'});
 const input=(k,attrs)=>el('input',null,{id:id(k),...attrs});
 const field=(label,control)=>{const box=el('label',label);box.append(control);return box;};
 const launch=el('button','Preparar entrega de edição',{id:'scene-open-collab-handoff',type:'button'});
 actions.append(launch);
 const dlg=el('dialog',null,{id:'collab-handoff',class:'mr-prefab-plan','aria-labelledby':id('title')});
 Object.assign(dlg.style,{maxHeight:'88dvh',overflow:'auto'});
 const scene=input('scene',{type:'file',accept:'.json,application/json'});
 const path=input('path',{type:'text',maxlength:'512',autocomplete:'off'});
 const rev=input('revision',{type:'text',maxlength:'64',autocomplete:'off',spellcheck:'false'});
 const choose=el('select',null,{id:id('node')});
 const space=el('select',null,{id:id('field')});
 for(const [k,v] of Object.entries(fields))space.append(el('option',v,{value:k}));
 const x=input('x',{type:'text',inputmode:'decimal',maxlength:'32',autocomplete:'off'});
 const y=input('y',{type:'text',inputmode:'decimal',maxlength:'32',autocomplete:'off'});
 const xWrap=field('X',x),yWrap=field('Y',y);
 const check=button('pin','Conferir e fixar revisão');
 const queue=button('queue','Adicionar alteração');
 const rows=el('ol',null,{id:id('rows'),'aria-label':'Operações locais na fila'});
 const clear=button('clear','Limpar fila'),save=button('download','Baixar entrega JSON');
 const finish=button('close','Fechar');
 const status=el('output',null,{id:id('status'),role:'status'});
 const receipt=input('receipt',{type:'file',accept:'.json,application/json'});
 const readReceipt=button('read-receipt','Ler recibo');
 const receiptStatus=el('output',null,{id:id('receipt-status'),role:'status'});
 dlg.append(el('h2','Colaboração · preparar edição',{id:id('title')}),
  el('p','Use os bytes da cena e o SHA-256 exato da inspeção. A fila prepara uma proposta; não aplica nada ao editor, ao arquivo ou ao projeto.'),
  field('Arquivo local da cena',scene),field('Caminho relativo no projeto',path),
  field('Revisão esperada (SHA-256 da inspeção)',rev),check,
  field('Nó da cena fixada',choose),field('Transformação local a editar',space),xWrap,yWrap,
  queue,rows,clear,save,status,el('h3','Recibo de uma entrega externa'),
  el('p','Abra a resposta JSON gerada fora do editor. O arquivo não autentica o remetente nem autoriza nova edição.'),
  field('Arquivo de recibo',receipt),readReceipt,receiptStatus,finish);
 (document.querySelector('main')||document.body).append(dlg);
 let pin=null,operations=[],sequence=0,receiptSequence=0;
 function state(){
  choose.disabled=space.disabled=x.disabled=y.disabled=queue.disabled=!pin;
  clear.disabled=save.disabled=operations.length===0;
  rows.replaceChildren(...operations.map(op=>{
   const [key,value]=Object.entries(op.local)[0];
   return el('li',op.id+' · '+fields[key]+': '+(Array.isArray(value)?value.join(', '):value));
  }));
 }
 function renderFields(){
  const k=space.value;
  yWrap.hidden=k==='rotation_degrees';yWrap.style.display=yWrap.hidden?'none':'';
  xWrap.firstChild.textContent=k==='rotation_degrees'?'Graus':'X';
  const queued=operations.find(op=>op.id===choose.value&&own(op.local,k));
  const value=queued?.local[k]??pin?.nodes.get(choose.value)?.[k];
  x.value=Array.isArray(value)?String(value[0]):value===undefined?'':String(value);
  y.value=Array.isArray(value)?String(value[1]):'';
 }
 function drop(){
  ++sequence;pin=null;operations=[];check.disabled=false;
  choose.replaceChildren();renderFields();state();
 }
 for(const control of [scene,path,rev])control.addEventListener('input',()=>{
  const had=pin!==null||operations.length>0;
  if(control===scene&&scene.files?.[0]&&!path.value)path.value=scene.files[0].name;
  drop();status.textContent=had?'A base mudou; revise o SHA-256 e monte outra fila.':'';
 });
 choose.onchange=space.onchange=renderFields;
 check.onclick=async()=>{
  drop();const ticket=sequence;check.disabled=true;
  try{
   const address=path.value,expected=rev.value;
   require(validPath(address),'Informe um caminho JSON relativo ao projeto, sem atalhos ou caminhos privados.');
   require(typedHash(expected),'Informe o SHA-256 exato da inspeção (64 caracteres hexadecimais minúsculos).');
   const bytes=await read(scene,MAX_SCENE,'Selecione o arquivo local da cena.');
   const actual=await revision(bytes);
   require(actual===expected,'SHA-256 não confere. A fila permanece bloqueada; use a cena exata da inspeção.');
   const nodes=sceneNodes(bytes);
   if(ticket!==sequence)return;
   pin={path:address,revision:expected,nodes};
   // Thousands of nodes are valid but options are built in one fragment.
   const options=document.createDocumentFragment();
   for(const name of nodes.keys())options.append(el('option',name,{value:name}));
   choose.replaceChildren(options);status.textContent='Revisão fixada pelo SHA-256 dos bytes locais; nenhuma alteração aplicada.';
   renderFields();state();
  }catch(error){if(ticket===sequence)status.textContent=error.message;}
  finally{if(ticket===sequence)check.disabled=false;}
 };
 queue.onclick=()=>{
  try{
   require(pin&&pin.nodes.has(choose.value),'Fixe uma revisão e selecione um nó válido.');
   const k=space.value;require(own(fields,k),'Transformação não reconhecida.');
   const value=k==='rotation_degrees'?coordinate(x):[coordinate(x),coordinate(y)];
   const operation={op:'set_local',id:choose.value,local:{[k]:value}};
   const index=operations.findIndex(op=>op.id===operation.id&&own(op.local,k));
   if(index>=0)operations[index]=operation;
   else{require(operations.length<MAX_QUEUE,'Fila limitada a 32 alterações.');operations.push(operation);}
   status.textContent='Proposta atualizada: '+operations.length+' operação(ões) em fila. Nenhuma gravação efetuada.';
   state();
  }catch(error){status.textContent=error.message;}
 };
 clear.onclick=()=>{operations=[];renderFields();state();status.textContent='Fila limpa; a revisão fixada continua disponível.';};
 save.onclick=()=>{
  if(!pin||!operations.length)return;
  const data={schema:'mossrail.editor-edit/v1',path:pin.path,expected_revision:pin.revision,operations};
  const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)+'\n'],{type:'application/json'}));
  el('a',null,{href:url,download:'mossrail-entrega-edicao.json'}).click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
  status.textContent='Entrega baixada para revisão e aplicação manual fora do editor.';
 };
 receipt.addEventListener('input',()=>{++receiptSequence;receiptStatus.textContent='';});
 readReceipt.onclick=async()=>{
  const ticket=++receiptSequence;
  try{
   const data=decode(await read(receipt,MAX_RECEIPT,'Selecione um recibo de edição.'));
   if(ticket===receiptSequence)receiptStatus.textContent=explainReceipt(data,pin)+' Recibo não autenticado.';
  }catch(error){if(ticket===receiptSequence)receiptStatus.textContent=error.message;}
 };
 finish.onclick=()=>dlg.close();
 dlg.addEventListener('close',()=>{
  ++receiptSequence;scene.value=path.value=rev.value=receipt.value='';receiptStatus.textContent=status.textContent='';
  drop();menu.querySelector('summary')?.focus();
 });
 launch.onclick=()=>{menu.open=false;dlg.showModal();scene.focus();};
 state();
}
globalThis.MossrailEditorCollabHandoff=Object.freeze({mount});
})();
