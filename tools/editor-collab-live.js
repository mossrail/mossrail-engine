/* Local, explicit lane collaboration. The scene and actor are chosen by the host. */
(()=>{
'use strict';
const SHA=/^[a-f0-9]{64}$/,SUBJECT=/^[A-Za-z0-9][A-Za-z0-9_.@-]{0,95}$/;
const POLL=2500,TIMEOUT=8000,MAX_REPLY=512*1024,MAX_NODES=100;
const object=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const valid=(x,r)=>typeof x==='string'&&r.test(x);
const encoder=new TextEncoder();
const idOk=x=>typeof x==='string'&&x.length>0&&encoder.encode(x).length<=128&&!/[\p{Cc}\p{Cs}]/u.test(x);
const pathOk=x=>typeof x==='string'&&x.length<=512&&!/[<>:\\\p{Cc}\p{Cs}]/u.test(x)&&
 x.split('/').every(p=>p&&!p.startsWith('.'));
const finite=x=>typeof x==='number'&&Number.isFinite(x)&&Math.abs(x)<=1e9;
const pair=x=>Array.isArray(x)&&x.length===2&&x.every(finite);
const faults=Object.freeze({
 MR_CONFLICT:'Conflito de revisão. Sua proposta não sobrescreveu a cena.',
 MR_LIVE_AUTH:'Credencial da sessão recusada.',
 MR_PERMISSION:'A sessão não permite essa edição.',
 MR_POLICY_SCOPE:'A sessão não permite essa edição.',
 MR_POLICY_DENIED:'A política da sessão não permite esta ação.',
 MR_POLICY_OPERATION:'A sessão não permite essa operação.',
 MR_NODE_MISSING:'O nó não está mais disponível nessa revisão.',
 MR_BUSY:'Outro processo está usando a cena.',
 MR_APPROVAL_REQUIRED:'A política do host exige aprovação externa.'
});
class LiveError extends Error{
 constructor(code,current=null){super(code);this.code=code;this.current=current;}
}
function expect(ok){if(!ok)throw new LiveError('BAD_RESPONSE');}
async function payload(response){
 expect(response.headers.get('content-type')?.toLowerCase().startsWith('application/json'));
 const advertised=Number(response.headers.get('content-length'));
 expect(Number.isSafeInteger(advertised)&&advertised>=0&&advertised<=MAX_REPLY);
 expect(response.body);
 const reader=response.body.getReader(),parts=[];
 let len=0;
 try{
  for(;;){
   const {value,done}=await reader.read();
   if(done)break;
   len+=value.byteLength;expect(len<=MAX_REPLY);parts.push(value);
  }
 }catch(err){void reader.cancel().catch(()=>{});throw err;}
 const bytes=new Uint8Array(len);let i=0;
 for(const p of parts){bytes.set(p,i);i+=p.length;}
 let body;
 try{body=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));}catch{throw new LiveError('BAD_RESPONSE');}
 expect(object(body)&&typeof body.ok==='boolean');
 if(!body.ok){
  const d=body.diagnostic;
  if(response.status===401)throw new LiveError('MR_LIVE_AUTH');
  throw new LiveError(object(d)&&valid(d.code,/^MR_[A-Z0-9_]{1,64}$/)?d.code:'REJECTED',
                      valid(d?.current_revision,SHA)?d.current_revision:null);
 }
 expect(response.ok&&object(body.result));
 return body.result;
}
function readScene(v){
 expect(valid(v.actor,SUBJECT)&&pathOk(v.path)&&valid(v.revision,SHA)&&Array.isArray(v.nodes)&&v.nodes.length<=MAX_NODES);
 const nodes=new Map();
 for(const row of v.nodes){
  expect(object(row)&&idOk(row.id)&&!nodes.has(row.id)&&(row.parent===null||idOk(row.parent))&&object(row.local));
  const p=row.local.position??[0,0];
  expect(pair(p));
  nodes.set(row.id,{position:p});
 }
 return {actor:v.actor,path:v.path,revision:v.revision,nodes};
}
function readChange(v,base){
 expect(v.path===base.path&&v.schema===1);
 if(v.changed===false&&!v.transaction){
  expect(v.revision===base.revision);
  return {changed:false,revision:v.revision};
 }
 expect(valid(v.transaction,/^[0-9]{20}-[a-f0-9]{16}$/)&&v.actor===base.actor&&
  v.before===base.revision&&valid(v.after,SHA)&&v.after!==v.before);
 return {changed:true,revision:v.after};
}
function coordinate(field){
 const v=field.value.trim();
 if(!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(v)||!finite(Number(v)))
  throw new LiveError('BAD_INPUT');
 return Number(v);
}
function mount(){
 if(location.protocol!=='http:'||location.hostname!=='127.0.0.1'||location.origin!==('http://127.0.0.1'+(location.port?':'+location.port:'')))return;
 const menu=[...document.querySelectorAll('.file-menu details')].find(d=>d.querySelector('summary')?.textContent.trim()==='Ferramentas');
 const actions=menu?.querySelector('.menu-actions');
 if(!actions||document.getElementById('scene-open-collab-live'))return;
 const el=(tag,label,attrs={})=>{
  const x=document.createElement(tag);if(label)x.textContent=label;
  for(const [key,value] of Object.entries(attrs))x.setAttribute(key,value);
  return x;
 };
 const id=k=>'collab-live-'+k;
 const button=(k,label)=>el('button',label,{id:id(k),type:'button'});
 const input=(k,attrs)=>el('input',null,{id:id(k),...attrs});
 const label=(s,control)=>{const l=el('label',s);l.append(control);return l;};
 const opener=el('button','Colaboração local ao vivo',{id:'scene-open-collab-live',type:'button'});
 actions.append(opener);
 const panel=el('dialog',null,{id:'collab-live',class:'mr-prefab-plan','aria-labelledby':id('title')});
 Object.assign(panel.style,{maxHeight:'88dvh',overflow:'auto'});
 const field=input('token',{type:'password',maxlength:'64',autocomplete:'off',spellcheck:'false',autocapitalize:'off'});
 const connect=button('connect','Conectar e ler'),disconnect=button('disconnect','Desconectar');
 const refresh=button('refresh','Revisar cena atual e limpar proposta');
 const choose=el('select',null,{id:id('node')});
 const x=input('x',{type:'text',inputmode:'decimal',maxlength:'32',autocomplete:'off'});
 const y=input('y',{type:'text',inputmode:'decimal',maxlength:'32',autocomplete:'off'});
 const stage=button('stage','Preparar posição');
 const apply=button('apply','Aplicar posição preparada');
 const till=button('close','Fechar');
 const state=el('output',null,{id:id('status'),role:'status'});
 const pin=el('output',null,{id:id('pinned'),'aria-label':'Revisão fixada'});
 const latest=el('output',null,{id:id('observed'),'aria-label':'Última leitura observada'});
 const proposal=el('output',null,{id:id('draft'),'aria-label':'Proposta preparada'});
 panel.append(el('h2','Colaboração local ao vivo',{id:id('title')}),
  el('p','A sessão é local e pertence ao ator e à cena definidos pelo operador. Só conectar ou revisar fixa uma base. A leitura periódica não altera uma proposta.'),
  label('Credencial da sessão (somente em memória)',field),connect,disconnect,refresh,
  pin,latest,label('Nó da cena fixada',choose),label('Posição local X',x),label('Posição local Y',y),
  stage,proposal,apply,state,
  el('p','Desconectar interrompe a espera, mas não desfaz um envio que o servidor já recebeu.'),till);
 (document.querySelector('main')||document.body).append(panel);
 let secret='',base=null,observed=null,draft=null,blocked=false,busy=false,generation=0,timer=null,manual=null,background=null;
 function stateUI(){
  connect.disabled=Boolean(secret)||busy;
  field.disabled=Boolean(secret)||busy;
  disconnect.disabled=!secret&&!busy;
  refresh.disabled=!secret||busy;
  const edit=Boolean(base&&base.nodes.size&&!busy&&!blocked);
  choose.disabled=x.disabled=y.disabled=stage.disabled=!edit;
  apply.disabled=!(draft&&secret&&!busy&&!blocked);
  const show=s=>s.actor+' · '+s.path+' · '+s.revision;
  pin.textContent=base?'Base revisada: '+show(base):'Base revisada: nenhuma.';
  latest.textContent=observed?'Última observação: '+show(observed)+
   (base&&observed.revision!==base.revision?' · difere da base; proposta não refeita.':''):'Última observação: nenhuma.';
  proposal.textContent=draft?'Proposta: '+draft.id+' · posição '+draft.position.join(', ')+' · base '+draft.revision:'Proposta: nenhuma.';
 }
 function fields(){
  const p=base?.nodes.get(choose.value)?.position;
  x.value=p?String(p[0]):'';y.value=p?String(p[1]):'';
 }
 function selections(){
  const nodes=document.createDocumentFragment();
  for(const name of base?.nodes.keys()??[])nodes.append(el('option',name,{value:name}));
  choose.replaceChildren(nodes);fields();
 }
 function stopPoll(){
  clearTimeout(timer);timer=null;background?.abort();background=null;
 }
 function end(reason){
  generation++;stopPoll();manual?.abort();manual=null;
  secret='';field.value='';base=observed=draft=null;blocked=busy=false;
  selections();stateUI();state.textContent=reason;
 }
 async function api(request,controller){
  const deadline=setTimeout(()=>controller.abort(),TIMEOUT);
  try{
   return await payload(await fetch(location.origin+'/api/scene',{
    method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+secret},
    cache:'no-store',credentials:'omit',redirect:'error',referrerPolicy:'no-referrer',
    signal:controller.signal,body:JSON.stringify(request)
   }));
  }finally{clearTimeout(deadline);}
 }
 function poll(ticket){
  if(!panel.open||!secret||ticket!==generation||busy)return;
  clearTimeout(timer);
  timer=setTimeout(async()=>{
   timer=null;
   if(!panel.open||!secret||ticket!==generation||busy)return;
   const controller=new AbortController();background=controller;
   try{
    const snapshot=readScene(await api({action:'inspect'},controller));
    if(ticket!==generation||background!==controller)return;
    if(base&&(snapshot.actor!==base.actor||snapshot.path!==base.path)){
     end('A sessão mudou de ator ou de cena. Conecte novamente.');return;
    }
    const newlyStale=base&&snapshot.revision!==base.revision&&snapshot.revision!==observed?.revision;
    observed=snapshot;
    if(newlyStale&&draft&&!blocked)
     state.textContent='A revisão mudou. A proposta continua na base antiga; revise novamente ou o servidor recusará a revisão desatualizada.';
    stateUI();
   }catch(error){
    if(ticket===generation&&background===controller&&error.code==='MR_LIVE_AUTH'){
     end(faults.MR_LIVE_AUTH);return;
    }
   }finally{
    if(ticket===generation&&background===controller){background=null;poll(ticket);}
   }
  },POLL);
 }
 function message(error){
  return error instanceof LiveError&&(faults[error.code]||(
   error.code==='BAD_INPUT'?'Use X e Y numéricos, finitos, entre -1.000.000.000 e 1.000.000.000.':null))||
   'Não foi possível confirmar o resultado no servidor local.';
 }
 async function run(kind){
  if(busy||!secret)return;
  stopPoll();busy=true;stateUI();
  const ticket=++generation,controller=new AbortController();manual=controller;
  try{
   if(kind==='apply'){
    const result=readChange(await api({action:'apply',expected_revision:draft.revision,
     operations:[{op:'set_local',id:draft.id,local:{position:draft.position}}]},controller),base);
    if(ticket!==generation)return;
    blocked=true;draft=null;
    state.textContent=(result.changed?'Posição aplicada.':'O servidor não registrou mudança.')+
     ' Revisão informada: '+result.revision+'. Revise a cena atual antes de outra proposta.';
   }else{
    const snap=readScene(await api({action:'inspect'},controller));
    if(ticket!==generation)return;
    if(base&&(snap.actor!==base.actor||snap.path!==base.path)){
     end('A sessão mudou de ator ou de cena. Conecte novamente.');return;
    }
    base=observed=snap;draft=null;blocked=false;selections();
    state.textContent='Cena lida. A revisão mostrada é a base da próxima proposta.';
   }
  }catch(error){
   if(ticket!==generation)return;
   if(kind==='connect'||error.code==='MR_LIVE_AUTH'){end(message(error));return;}
   if(kind==='apply'){
    blocked=true;
    state.textContent=message(error)+(error.current?' Revisão atual informada: '+error.current+'.':'')+
      ' Revise a cena atual e prepare uma nova proposta antes de reenviar.';
   }else{
    state.textContent=message(error)+' A base anterior não mudou.';
   }
  }finally{
   if(ticket===generation){manual=null;busy=false;stateUI();poll(ticket);}
  }
 }
 connect.onclick=()=>{
  if(busy||secret)return;
  const credential=field.value;
  field.value='';
  if(!valid(credential,SHA)){state.textContent='Informe a credencial de 64 caracteres hexadecimais fornecida pelo operador.';return;}
  secret=credential;void run('connect');
 };
 disconnect.onclick=()=>{end('Sessão desconectada.');field.focus();};
 refresh.onclick=()=>void run('refresh');
 choose.onchange=fields;
 stage.onclick=()=>{
  if(!base||busy||blocked||!base.nodes.has(choose.value))return;
  try{
   draft={id:choose.value,revision:base.revision,position:[coordinate(x),coordinate(y)]};
   state.textContent='Proposta preparada. A posição ainda não foi aplicada.';stateUI();
  }catch(err){state.textContent=message(err);}
 };
 apply.onclick=()=>{if(draft&&!blocked)void run('apply');};
 till.onclick=()=>{end('');panel.close();};
 panel.addEventListener('cancel',()=>end(''));
 panel.addEventListener('close',()=>{end('');menu.querySelector('summary')?.focus();});
 opener.onclick=()=>{menu.open=false;panel.showModal();field.focus();};
 stateUI();
}
globalThis.MossrailEditorCollabLive=Object.freeze({mount});
})();
