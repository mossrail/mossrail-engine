(()=>{
'use strict';
function mount(){
 const el=(tag,text,attrs={})=>{
  const o=document.createElement(tag);
  if(text)o.textContent=text;
  for(const [k,v] of Object.entries(attrs))o.setAttribute(k,v);
  return o;
 };
 const menu=[...document.querySelectorAll('.file-menu details')].find(d=>d.querySelector('summary')?.textContent.trim()==='Editar');
 const launcher=el('button','Planejar instâncias ligadas',{type:'button',id:'prefab-plan-open'});
 menu.querySelector('.menu-actions').append(launcher);
 const ui=el('dialog',null,{class:'mr-prefab-plan','aria-labelledby':'prefab-plan-heading'});
 const title=el('h2','Instâncias ligadas · plano local',{id:'prefab-plan-heading'});
 const desc=el('p','Selecione os arquivos JSON e informe os caminhos deles relativos à raiz do projeto. O plano guarda as revisões; use a CLI para validar e materializar os vínculos.');
 const state=el('output',null,{role:'status',id:'prefab-plan-status'}),rows=el('ol',null,{id:'prefab-plan-rows'});
 const field=(name,label,attrs)=>{
  const o=el('input',null,{id:'prefab-plan-'+name,...attrs});
  const l=el('label',label);l.append(o);return [o,l];
 };
 const [base,b]=field('base','Arquivo da cena base',{type:'file',accept:'.json,application/json'});
 const [basePath,bp]=field('base-path','Caminho da cena base',{type:'text',maxlength:'240'});
 const [source,s]=field('source','Arquivo do ramo/prefab',{type:'file',accept:'.json,application/json'});
 const [sourcePath,sp]=field('source-path','Caminho do prefab',{type:'text',maxlength:'240'});
 const [id,n]=field('id','ID da instância',{type:'text',maxlength:'64'});
 const [parent,pa]=field('parent','ID do pai (opcional)',{type:'text',maxlength:'128'});
 const button=(k,label)=>el('button',label,{type:'button',id:'prefab-plan-'+k});
 const add=button('add','Adicionar referência'),save=button('save','Baixar plano'),clear=button('clear','Limpar referências'),close=button('close','Fechar');
 ui.append(title,desc,b,bp,s,sp,n,pa,add,clear,rows,save,close,state);
 document.querySelector('main').append(ui);
 let plan=[];
 async function verified(input,relative){
  const path=relative.value.trim();
  if(!path||path.includes('\\')||path.includes(':')||path.split('/').some(p=>!p||p==='.'||p==='..')||
     new TextEncoder().encode(path).length>240||/\p{Cc}/u.test(path))throw Error('Use um caminho relativo à raiz do projeto, sem .. ou prefixo de disco.');
  const file=input.files[0];
  if(!file||file.size>8*1024*1024)throw Error('Selecione um JSON local de até 8 MiB.');
  const contents=await file.arrayBuffer();
  const json=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(contents));
  if(json.version!==1||!Array.isArray(json.nodes))throw Error('O arquivo deve ser uma cena ou prefab versão 1 com nós.');
  if(!crypto.subtle)throw Error('A validação SHA-256 não está disponível neste navegador.');
  const hash=[...new Uint8Array(await crypto.subtle.digest('SHA-256',contents))].map(v=>v.toString(16).padStart(2,'0')).join('');
  return {path,sha256:hash};
 }
 const auto=(input,path)=>input.onchange=()=>{if(input.files[0])path.value=input.files[0].name};
 auto(base,basePath);auto(source,sourcePath);
 function repaint(){
  rows.replaceChildren(...plan.map(r=>el('li',r.id+' → '+r.source.path+(r.parent?' · pai: '+r.parent:''))));
  save.disabled=!plan.length;clear.disabled=!plan.length;
 }
 function run(op){
  return async()=>{add.disabled=true;save.disabled=true;clear.disabled=true;try{await op()}catch(e){state.textContent=e.message}finally{add.disabled=false;repaint()}};
 }
 add.onclick=run(async()=>{
  const name=id.value.trim(),target=parent.value.trim()||null;
  if(!/^[A-Za-z][A-Za-z0-9_-]{0,31}$/.test(name)||plan.some(r=>r.id===name)||plan.length>=32)
   throw Error('Use um ID único com até 32 letras ASCII, números, "_" ou "-"; máximo de 32 referências.');
  plan.push({id:name,parent:target,source:await verified(source,sourcePath)});
  state.textContent='Referência adicionada com revisão SHA-256.';
 });
 save.onclick=run(async()=>{
  const scene=await verified(base,basePath);
  const data={schema:'mossrail.linked-prefabs/v1',scene,instances:plan};
  const a=el('a',null,{download:'prefabs-linked.json'});
  const u=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)+'\n'],{type:'application/json'}));
  a.href=u;a.click();setTimeout(()=>URL.revokeObjectURL(u),1e3);
  state.textContent='Plano baixado. Guarde o JSON na raiz do projeto.';
 });
 clear.onclick=()=>{plan=[];state.textContent='Referências limpas.';repaint()};
 close.onclick=()=>ui.close();
 launcher.onclick=()=>{menu.open=false;state.textContent='';repaint();ui.showModal()};
}
globalThis.MossrailScenePrefabPlan=Object.freeze({mount});
})();
