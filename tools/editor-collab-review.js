/* Read-only collaboration receipts; mounted by the actual scene editor. */
(()=>{
'use strict';
const MAX_RECEIPT=512*1024,MAX_WITNESS=8*1024*1024;
const SHA256=/^[a-f0-9]{64}$/,SHA1=/^[a-f0-9]{40}$/,TX=/^[0-9]{20}-[a-f0-9]{16}$/;
const KINDS=new Set(['file','executable','absent','tree','symlink','gitlink','unreadable','not-read']);
const CHANGE=new Set(['added','deleted','modified','mode-only','unchanged','absent','blocked']);
const OPS=new Set(['add','set_local','set_collider2d','reparent','rename','remove']);
const OWN=(o,k)=>Object.hasOwn(o,k);
const object=o=>o!==null&&typeof o==='object'&&!Array.isArray(o);
const keys=(o,required,optional=[])=>object(o)&&required.every(k=>OWN(o,k))&&
 Object.keys(o).every(k=>required.includes(k)||optional.includes(k));
const text=(v,n)=>typeof v==='string'&&v.length>0&&[...v].length<=n&&!/[\p{Cc}\p{Cf}\p{Cs}]/u.test(v);
const digest=(v,re)=>typeof v==='string'&&re.test(v);
const safePath=v=>text(v,512)&&!/[\\:<>]/.test(v)&&v.split('/').every(p=>p&&
 !p.startsWith('.')&&!/^(credentials|secrets|google-services)\.json$|^key\.properties$|\.(pem|key|p12|jks|keystore|env)$/i.test(p));
const int=(n,min,max)=>Number.isSafeInteger(n)&&n>=min&&n<=max;
const ASSERT=(value,reason='Estrutura fora do contrato do recibo.')=>{if(!value)throw Error(reason);};
const encoder=new TextEncoder();
async function sha(bytes){
 ASSERT(globalThis.crypto?.subtle,'SHA-256 indisponível neste navegador.');
 return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
}
function decode(bytes){
 let s;
 try{s=new TextDecoder('utf-8',{fatal:true}).decode(bytes);}catch{throw Error('UTF-8 inválido.');}
 // Cap nesting and reject duplicate object keys; do not reinterpret embedded strings.
 const stack=[];
 for(let i=0;i<s.length;i++){
  const c=s[i];
  if(c==='{')stack.push(new Set());
  else if(c==='[')stack.push(null);
  else if(c==='}'||c===']')stack.pop();
  else if(c==='"'){
   const start=i;
   while(++i<s.length){if(s[i]==='"')break;if(s[i]==='\\')i++;}
   let j=i+1;while(/[ \n\r\t]/.test(s[j]??''))j++;
   if(s[j]===':'&&stack.at(-1) instanceof Set){
    let k;
    try{k=JSON.parse(s.slice(start,i+1));}catch{throw Error('JSON inválido.');}
    ASSERT(!stack.at(-1).has(k),'Chaves JSON repetidas não são permitidas.');
    stack.at(-1).add(k);
   }
  }
  ASSERT(stack.length<=64,'JSON excede a profundidade permitida.');
 }
 try{return JSON.parse(s);}catch{throw Error('JSON inválido.');}
}
function ascii(s){
 return JSON.stringify(s).replace(/[\u007f-\uffff]/g,c=>'\\u'+c.charCodeAt(0).toString(16).padStart(4,'0'));
}
function canon(v){
 if(Array.isArray(v))return '['+v.map(canon).join(',')+']';
 if(object(v))return '{'+Object.keys(v).sort().map(k=>ascii(k)+':'+canon(v[k])).join(',')+'}';
 return ascii(v);
}
function describeEntry(entry){
 ASSERT(keys(entry,['kind'],['status','sha256','git_blob_sha1','bytes'])&&KINDS.has(entry.kind));
 if(entry.kind==='file'||entry.kind==='executable'){
  ASSERT(keys(entry,['kind','sha256','git_blob_sha1','bytes'])&&digest(entry.sha256,SHA256)&&
   digest(entry.git_blob_sha1,SHA1)&&int(entry.bytes,0,8*1024*1024));
  return entry;
 }
 ASSERT(keys(entry,['kind'],['status'])&&(!OWN(entry,'status')||
  ['blocked-ancestor','unsupported-mode','unsafe-or-changed'].includes(entry.status)));
 return entry;
}
const OPERATOR_SCHEMA='mossrail.approval-operator/v1';
const SUBJECT=/^[A-Za-z0-9][A-Za-z0-9_.@-]{0,95}$/;
const SETTINGS=new Set(['node_order','visual_settings','motion_settings','document_metadata']);
async function inspectOperator(obj,base){
 const message='Relatório de revisão fora do contrato.';
 if(obj.ok===false){
  ASSERT(keys(obj,['schema','ok','diagnostic'])&&object(obj.diagnostic)&&
   digest(obj.diagnostic.code,/^MR_[A-Z0-9_]{1,64}$/),message);
  return {...base,kind:'approval-operator-review',status:'Revisão recusada ('+obj.diagnostic.code+
   '). Relatório não autenticado; não concede aprovação nem aplica alterações.',diagnostic_code:obj.diagnostic.code};
 }
 ASSERT(keys(obj,['schema','ok','issued','review_sha256','review'],['expires_at'])&&obj.ok===true&&
  typeof obj.issued==='boolean'&&digest(obj.review_sha256,SHA256),message);
 ASSERT(obj.issued?int(obj.expires_at,0,Number.MAX_SAFE_INTEGER):!OWN(obj,'expires_at'),message);
 const r=obj.review;
 ASSERT(keys(r,['project','actor','method','path','before','after','request_sha256','ttl','effect'],['workspace_sha256'])&&
  digest(r.project,SUBJECT)&&digest(r.actor,SUBJECT)&&['scene.apply','scene.revert'].includes(r.method)&&
  safePath(r.path)&&digest(r.before,SHA256)&&digest(r.after,SHA256)&&digest(r.request_sha256,SHA256)&&
  int(r.ttl,1,300)&&(!OWN(r,'workspace_sha256')||digest(r.workspace_sha256,SHA256)),message);
 const effect=r.effect;
 const revert=r.method==='scene.revert';
 const fields=['operations','kinds','nodes','affected_nodes','affected_nodes_truncated'];
 if(revert)fields.push('transaction');
 ASSERT(keys(effect,fields,['settings_changed','operation_details'])&&int(effect.operations,revert?0:1,revert?0:256)&&
  Array.isArray(effect.kinds)&&effect.kinds.length>0&&effect.kinds.length<=OPS.size&&
  new Set(effect.kinds).size===effect.kinds.length&&
  (revert?effect.kinds.length===1&&effect.kinds[0]==='revert'&&digest(effect.transaction,TX):
   effect.kinds.every(v=>OPS.has(v))&&effect.kinds.length<=effect.operations),message);
 if(OWN(effect,'operation_details')){
  const details=effect.operation_details;
  ASSERT(Array.isArray(details)&&details.length===effect.operations,message);
  const nodeId=v=>typeof v==='string'&&v.length>0&&encoder.encode(v).length<=128&&!/[\p{Cc}\p{Cs}]/u.test(v);
  for(const row of details){
   ASSERT(object(row)&&nodeId(row.id)&&OPS.has(row.op)&&effect.kinds.includes(row.op),message);
   const required=['op','id'],optional=[];
   if(row.op==='rename')required.push('new_id');
   if(row.op==='reparent')required.push('parent');
   if(row.op==='add')optional.push('parent');
   if(row.op==='remove')optional.push('cascade');
   ASSERT(keys(row,required,optional)&&(!OWN(row,'new_id')||nodeId(row.new_id))&&
    (!OWN(row,'parent')||row.parent===null||nodeId(row.parent))&&
    (!OWN(row,'cascade')||typeof row.cascade==='boolean'),message);
  }
  ASSERT(revert||new Set(details.map(row=>row.op)).size===effect.kinds.length,message);
 }
 const counts=effect.nodes;
 const countFields=['before','after','added','removed','changed'];
 ASSERT(keys(counts,countFields)&&countFields.every(k=>int(counts[k],0,16384))&&
  Array.isArray(effect.affected_nodes)&&effect.affected_nodes.length<=24&&
  effect.affected_nodes.every(n=>text(n,128)&&encoder.encode(n).length<=128)&&
  typeof effect.affected_nodes_truncated==='boolean',message);
 const settings=effect.settings_changed??[];
 ASSERT(Array.isArray(settings)&&settings.length<=SETTINGS.size&&settings.every(k=>SETTINGS.has(k))&&
  new Set(settings).size===settings.length,message);
 const hash_matches=await sha(encoder.encode(canon(r)))===obj.review_sha256;
 const phase=obj.issued?'O relatório declara emissão.':'O relatório declara somente revisão, sem emissão.';
 const integrity=hash_matches?'SHA-256 da revisão confere.':'SHA-256 da revisão não confere.';
 return {...base,kind:'approval-operator-review',
  status:phase+' '+integrity+' Relatório não autenticado; não concede aprovação nem aplica alterações.',
  issued_claim:obj.issued,expires_at_claim:obj.issued?obj.expires_at:null,
  project:r.project,actor:r.actor,method:r.method,path:r.path,ttl_seconds:r.ttl,
  revisions:{before:r.before,after:r.after},review_sha256:obj.review_sha256,hash_matches,request_sha256:r.request_sha256,
  ...(OWN(r,'workspace_sha256')?{workspace_sha256:r.workspace_sha256}:{}),
  effect:{operations:effect.operations,kinds:effect.kinds,nodes:counts,affected_nodes_listed:effect.affected_nodes.length,
   affected_nodes_truncated:effect.affected_nodes_truncated,settings_changed:settings,
   ...(revert?{transaction:effect.transaction}:{})}};
}
const MERGE_SCHEMA='mossrail.collab-merge-plan/v1';
const MERGE_REF='refs/heads/mossrail/';
const MERGE_DECISION=new Set(['unchanged','local-only','incoming-only','same-change','conflict','blocked']);
const gitOid=v=>digest(v,SHA1)&&v!=='0'.repeat(40);
function mergePath(path){
 return text(path,1024)&&!/[\\:<>]/.test(path)&&path.split('/').length<=32&&path.split('/').every(p=>
  p&&!p.startsWith('.')&&p.normalize('NFC')===p&&encoder.encode(p).length<=255&&
  !/^(credentials|secrets|google-services)\.json$|^key\.properties$|\.(pem|key|p12|jks|keystore|env)$/i.test(p));
}
function codepointOrder(a,b){
 const x=Array.from(a),y=Array.from(b);
 for(let i=0;i<Math.min(x.length,y.length);i++){
  if(x[i]!==y[i])return x[i].codePointAt(0)-y[i].codePointAt(0);
 }
 return x.length-y.length;
}
function mergeEntry(entry,message){
 ASSERT(object(entry),message);
 const kind=entry.kind;
 if(kind==='absent'){
  ASSERT(keys(entry,['kind']),message);
  return {kind};
 }
 if(OWN(entry,'status')){
  const status=entry.status;
  ASSERT(keys(entry,['kind','status'])&&(
   status==='blocked-ancestor'&&['file','executable','symlink','gitlink'].includes(kind)||
   status==='unsupported-mode'&&['tree','symlink','gitlink'].includes(kind)),message);
  return {kind,status};
 }
 ASSERT((kind==='file'||kind==='executable')&&keys(entry,['kind','sha256','git_blob_sha1','bytes'])&&
  digest(entry.sha256,SHA256)&&digest(entry.git_blob_sha1,SHA1)&&int(entry.bytes,0,8*1024*1024),message);
 return {kind,sha256:entry.sha256,git_blob_sha1:entry.git_blob_sha1,bytes:entry.bytes};
}
function mergeDecision(base,local,incoming){
 if(base.status||local.status||incoming.status)return 'blocked';
 const [a,b,c]=[base,local,incoming].map(canon);
 if(b===c)return a===b?'unchanged':'same-change';
 if(a===c)return 'local-only';
 if(a===b)return 'incoming-only';
 return 'conflict';
}
async function inspectMerge(obj,base){
 const message='Plano de mesclagem fora do contrato.';
 ASSERT(keys(obj,['schema','ref','base_oid','local_oid','incoming_oid','rows','conflicts','blocked','plan_sha256'])&&
  typeof obj.ref==='string'&&obj.ref.startsWith(MERGE_REF)&&
  [obj.base_oid,obj.local_oid,obj.incoming_oid].every(gitOid)&&digest(obj.plan_sha256,SHA256)&&
  Array.isArray(obj.rows)&&int(obj.rows.length,1,128)&&int(obj.conflicts,0,obj.rows.length)&&
  int(obj.blocked,0,obj.rows.length),message);
 const branch=obj.ref.slice(MERGE_REF.length);
 ASSERT(/^[a-z0-9_][a-z0-9_.-]{0,79}$/.test(branch)&&!branch.includes('..')&&
  !branch.endsWith('.')&&!branch.endsWith('.lock'),message);
 let previous=null,conflicts=0,blocked=0,consistent=true;
 const rows=obj.rows.map(row=>{
  ASSERT(keys(row,['path','decision','base','local','incoming'])&&mergePath(row.path)&&
   (!previous||codepointOrder(previous,row.path)<0)&&MERGE_DECISION.has(row.decision),message);
  const {path,decision}=row;
  previous=path;
  if(decision==='conflict')conflicts++;
  if(decision==='blocked')blocked++;
  const sides=['base','local','incoming'].map(k=>mergeEntry(row[k],message));
  if(decision!==mergeDecision(...sides))consistent=false;
  return {path,decision,base:sides[0],local:sides[1],incoming:sides[2]};
 });
 const shape_matches=consistent&&conflicts===obj.conflicts&&blocked===obj.blocked;
 const {plan_sha256,...statement}=obj;
 const encoded=encoder.encode(canon(statement));
 ASSERT(encoded.length+96<=MAX_RECEIPT,message);
 const hash_matches=(await sha(encoded))===plan_sha256;
 const status=(hash_matches?'SHA-256 do plano confere.':'SHA-256 do plano não confere.')+
  ' Conflitos: '+conflicts+' · bloqueios: '+blocked+'.'+
  (shape_matches?'':' As decisões ou totais declarados não correspondem às entradas.')+
  ' Plano não autenticado; nenhuma alteração é aplicada.';
 return {...base,kind:'git-merge-plan',status,plan_sha256,hash_matches,shape_matches,
  ref:obj.ref,base_oid:obj.base_oid,local_oid:obj.local_oid,incoming_oid:obj.incoming_oid,
  conflicts,blocked,rows};
}
async function inspect(bytes,witness){
 const obj=decode(bytes);
 const input_sha256=await sha(bytes);
 const base={input_sha256,authenticated:false};
 if(obj?.schema===OPERATOR_SCHEMA)return inspectOperator(obj,base);
 if(obj?.schema===MERGE_SCHEMA)return inspectMerge(obj,base);
 if(Array.isArray(obj)){
  ASSERT(obj.length>0&&obj.length<=256,'Plano precisa de 1 a 256 operações.');
  const operations=Object.create(null);
  for(const row of obj){
   ASSERT(object(row)&&OPS.has(row.op)&&text(row.id,128),'Tipo de operação ou ID fora do contrato.');
   operations[row.op]=1+(operations[row.op]??0);
  }
  return {...base,kind:'scene-operation-plan',status:'somente tipos contabilizados; plano não validado para execução',
          operations};
 }
 if(obj?.schema==='mossrail.collab-git/v1'){
  const fields=['schema','ok','commit_oid','tree_oid','rows','git_object_format','scope','snapshot','identity','receipt_sha256'];
  ASSERT(keys(obj,fields,['branch_provenance'])&&typeof obj.ok==='boolean'&&digest(obj.commit_oid,SHA1)&&digest(obj.tree_oid,SHA1)&&
   digest(obj.receipt_sha256,SHA256)&&Array.isArray(obj.rows)&&int(obj.rows.length,1,128)&&
   ['git_object_format','scope','snapshot','identity'].every(k=>text(obj[k],240)));
  const branch=obj.branch_provenance;
  if(OWN(obj,'branch_provenance')){
   ASSERT(keys(branch,['ref','commit_oid','source'])&&branch.commit_oid===obj.commit_oid&&branch.source==='local loose ref'&&
    typeof branch.ref==='string'&&branch.ref.startsWith('refs/heads/'));
   const segments=branch.ref.slice(11).split('/');
   ASSERT(branch.ref.length<=251&&segments.length<=16&&segments.every(part=>/^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$/.test(part)&&
    !part.includes('..')&&!part.endsWith('.')&&!part.endsWith('.lock'))&&segments[0]!=='refs'&&branch.ref!=='refs/heads/HEAD');
  }
  const seen=new Set();
  for(const row of obj.rows){
   ASSERT(keys(row,['path','change','baseline','worktree'])&&safePath(row.path)&&CHANGE.has(row.change)&&!seen.has(row.path));
   seen.add(row.path);describeEntry(row.baseline);describeEntry(row.worktree);
  }
  const {receipt_sha256,...statement}=obj;
  const matches=(await sha(encoder.encode(canon(statement))))===receipt_sha256;
  return {...base,kind:'git-review',status:matches?'SHA-256 interno confere; autoria e commit não autenticados':
          'SHA-256 interno não confere; não use este recibo como evidência',
          receipt_sha256,hash_matches:matches,commit:obj.commit_oid,tree:obj.tree_oid,
          branch_claim:branch?.ref??null,
          changes:obj.rows.map(row=>({path:row.path,change:row.change,baseline:row.baseline,worktree:row.worktree}))};
 }
 if(obj?.schema===1&&OWN(obj,'transaction')){
  ASSERT(keys(obj,['schema','transaction','path','before','after','actor','operations','reverts'])&&
   digest(obj.transaction,TX)&&safePath(obj.path)&&digest(obj.before,SHA256)&&digest(obj.after,SHA256)&&
   text(obj.actor,96)&&int(obj.operations,0,256)&&(obj.reverts===null||digest(obj.reverts,TX)));
  const matched={before:null,after:null};
  for(const name of ['before','after'])if(witness[name])matched[name]=(await sha(witness[name]))===obj[name];
  const tested=Object.values(matched).filter(x=>x!==null);
  const result=tested.includes(false)?'Pelo menos uma revisão não confere':
   tested.length===2?'Os dois arquivos correspondem aos hashes declarados':
   tested.length===1?'Uma revisão confere; a outra não foi verificada':'Revisões declaradas, sem arquivos para conferir';
  return {...base,kind:'scene-transaction',status:result+'; ator declarado, não autenticado',
   transaction:obj.transaction,path:obj.path,actor:obj.actor,operations:obj.operations,reverts:obj.reverts,
   revisions:{before:obj.before,after:obj.after},witnesses_match:matched};
 }
 throw Error('Use um recibo Git Mossrail, um recibo de transação, um relatório de revisão de aprovação, um plano de mesclagem ou um plano JSON de operações.');
}
function mount(){
 const menu=[...document.querySelectorAll('.file-menu details')].find(d=>d.querySelector('summary')?.textContent.trim()==='Ferramentas');
 const actions=menu?.querySelector('.menu-actions');
 if(!actions||document.getElementById('scene-open-collab-review'))return;
 const make=(tag,label,attrs={})=>{
  const el=document.createElement(tag);if(label)el.textContent=label;
  for(const [key,value] of Object.entries(attrs))el.setAttribute(key,value);
  return el;
 };
 const button=(id,label)=>make('button',label,{id,type:'button'});
 const launcher=button('scene-open-collab-review','Inspecionar colaboração');
 actions.append(launcher);
 const dialog=make('dialog',null,{id:'collab-review','aria-labelledby':'collab-review-title'});
 Object.assign(dialog.style,{maxWidth:'min(92vw, 46rem)',maxHeight:'86dvh',overflow:'auto'});
 const title=make('h2','Colaboração · revisão local',{id:'collab-review-title'});
 const desc=make('p','Abra um recibo local. Nenhum arquivo é aplicado, nenhuma conta é autenticada e nenhum link é aberto.');
 const project=make('input',null,{id:'collab-review-project',type:'text',maxlength:'96',autocomplete:'off'});
 const file=(suffix,label)=>{
  const input=make('input',null,{id:'collab-review-'+suffix,type:'file',accept:'.json,application/json'});
  return [input,field(input,label)];
 };
 function field(input,label){
  const l=make('label',label);Object.assign(l.style,{display:'grid',gap:'4px',margin:'8px 0'});l.append(input);return l;
 }
 const [receipt,r]=file('receipt','Recibo ou plano JSON');
 const [before,b]=file('before','Arquivo da revisão anterior (opcional, para transações)');
 const [after,a]=file('after','Arquivo da revisão posterior (opcional, para transações)');
 const read=button('collab-review-inspect','Inspecionar'),download=button('collab-review-download','Baixar inspeção'),
  close=button('collab-review-close','Fechar');
 const state=make('p',null,{id:'collab-review-status',role:'status'});
 const output=make('pre',null,{id:'collab-review-report',tabindex:'0','aria-label':'Resumo da inspeção'});
 Object.assign(output.style,{whiteSpace:'pre-wrap',overflowWrap:'anywhere',maxHeight:'34dvh',overflow:'auto'});
 dialog.append(title,desc,field(project,'Projeto (rótulo local, opcional)'),r,b,a,read,download,close,state,output);
 (document.querySelector('main')||document.body).append(dialog);
 let report=null,sequence=0;
 function clear(){
  ++sequence;report=null;output.textContent='';state.textContent='';download.disabled=true;read.disabled=false;
 }
 for(const field of [project,receipt,before,after])field.addEventListener('input',clear);
 const load=(input,limit,required=false)=>{
  const f=input.files?.[0];
  ASSERT(f||!required,'Selecione um recibo ou plano local.');
  if(!f)return null;
  ASSERT(f.size>0&&f.size<=limit,'Arquivo vazio ou acima do limite permitido.');
  return f.arrayBuffer();
 };
 read.onclick=async()=>{
  clear();const stamp=sequence;read.disabled=true;
  try{
   const name=project.value.trim();
   ASSERT(!name||/^[\p{L}\p{N} _.-]{1,96}$/u.test(name),'Use apenas letras, números, espaços e ._- no rótulo.');
   const bytes=await load(receipt,MAX_RECEIPT,true);
   const wire=decode(bytes); // Only a scene transaction requests optional witnesses.
   const witnesses=wire?.schema===1&&OWN(wire,'transaction')?
    {before:await load(before,MAX_WITNESS),after:await load(after,MAX_WITNESS)}:{};
   const view=await inspect(bytes,witnesses);
   if(stamp!==sequence)return;
   report={schema:'mossrail.editor-collab-inspection/v1',project_label:name||null,...view};
   state.textContent=report.status;output.textContent=JSON.stringify(report,null,2);download.disabled=false;
  }catch(error){if(stamp===sequence)state.textContent=error.message;}
  finally{if(stamp===sequence)read.disabled=false;}
 };
 download.onclick=()=>{
  if(!report)return;
  const blob=new Blob([JSON.stringify(report,null,2)+'\n'],{type:'application/json'});
  const url=URL.createObjectURL(blob),link=make('a',null,{download:'mossrail-inspecao-local.json',href:url});
  link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 };
 close.onclick=()=>dialog.close();
 dialog.addEventListener('close',()=>{clear();receipt.value='';before.value='';after.value='';project.value='';menu.querySelector('summary')?.focus();});
 launcher.onclick=()=>{menu.open=false;clear();dialog.showModal();receipt.focus();};
}
globalThis.MossrailEditorCollabReview=Object.freeze({mount});
})();
