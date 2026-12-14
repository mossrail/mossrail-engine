/* Offline workbench: explicit file handoffs, no shell, eval, network, or HTML injection. */
(function(root){
'use strict';
const FILE_LIMIT=4*1024*1024, JOB_SCHEMA='mossrail.specialized-job/v1';
const RECEIPT='mossrail.specialized-receipt/v1', CATALOG='mossrail.specialized-catalog/v1';
const idOk=s=>typeof s==='string'&&/^[a-z][a-z0-9-]{0,63}$/.test(s);
const ident=s=>typeof s==='string'&&/^[a-z][a-z0-9_-]{0,47}$/.test(s);
const object=o=>o!==null&&typeof o==='object'&&!Array.isArray(o);
const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
function validTool(t){
 return object(t)&&idOk(t.id)&&idOk(t.group)&&typeof t.title==='string'&&t.title.length<=200
  &&object(t.job)&&t.job.schema===JOB_SCHEMA&&t.job.tool===t.id&&object(t.job.parameters)&&object(t.parameters)
  &&Object.keys(t.parameters).length<=16&&Object.keys(t.parameters).every(k=>ident(k)&&own(t.job.parameters,k));
}
function same(a,b){return a.length===b.length&&a.every((x,i)=>x===b[i]);}
function safePath(p){return typeof p==='string'&&p.length<=512&&p.length>0&&!p.startsWith('-')
 &&!/[\\:\u0000-\u001f\u007f]/.test(p)&&p.split('/').every(s=>s.length>0&&s.length<=180&&!s.startsWith('.'));}
function validateJob(raw,t){
 const job=JSON.parse(raw);
 if(!object(job)||job.schema!==JOB_SCHEMA||job.tool!==t.id||!object(job.parameters)
    ||!same(Object.keys(job).sort(),['parameters','schema','tool'])
    ||!same(Object.keys(job.parameters).sort(),Object.keys(t.parameters).sort())) throw Error('Job incompatível com a ferramenta.');
 for(const [k,type] of Object.entries(t.parameters)){
  const v=job.parameters[k];
  const ok=type==='json'?JSON.stringify(v).length<=4096:
   type==='label'?typeof v==='string'&&/^[A-Za-z][A-Za-z0-9_-]{0,63}$/.test(v):
   type==='sha256-or-null'?v===null||typeof v==='string'&&/^[0-9a-f]{64}$/.test(v):
   type==='file-or-null'?v===null||safePath(v):
   type==='file'||type==='directory'?safePath(v):
   object(type)&&Number.isInteger(v)&&v>=type.min&&v<=type.max;
  if(!ok)throw Error('Parâmetro inválido: '+k+'.');
 }
 return job;
}
function mount(){
 const d=root.document, file=d?.querySelector('.file-menu');
 const menu=file?.querySelector('[data-run="fit-art"]')?.closest('details')?.querySelector('.menu-actions')||
            [...(file?.querySelectorAll('details')||[])].at(-1)?.querySelector('.menu-actions');
 if(!menu||d.getElementById('mrex-open'))return false;
 const make=(tag,props={},txt)=>{const el=d.createElement(tag);for(const [k,v] of Object.entries(props))el.setAttribute(k,v);
  if(txt!==undefined)el.textContent=txt;return el;};
 const button=(id,label)=>make('button',{id,type:'button'},label);
 const entry=button('mrex-open','Ferramentas especializadas');
 entry.setAttribute('aria-haspopup','dialog');entry.setAttribute('aria-controls','mrex-dialog');
 menu.append(entry);
 const dlg=make('dialog',{id:'mrex-dialog',class:'mrcw-dialog mrex-dialog','aria-labelledby':'mrex-title'});
 const top=make('div',{class:'mrcw-top'});const close=button('mrex-close','Fechar');
 top.append(make('h2',{id:'mrex-title'},'Ferramentas especializadas'),close);
 const status=make('p',{id:'mrex-status',role:'status','aria-live':'polite',class:'mrcw-hint'});
 const control=(id,label,type,accept)=>{
  const input=make('input',{id,type,...(accept?{accept}:{})});
  const box=make('label',{for:id},label);box.append(input);return [box,input];
 };
 const [catBox,catFile]=control('mrex-catalog','Catálogo JSON','file','.json,application/json');
 const [receiptBox,resultFile]=control('mrex-receipt','Resultado JSON','file','.json,application/json');
 const [sourceBox,sourceFile]=control('mrex-source','Rascunho de dados JSON','file','.json,application/json');
 const tools=make('select',{id:'mrex-tool','aria-label':'Ferramenta'});
 const job=make('textarea',{id:'mrex-job',rows:'6',spellcheck:'false','aria-label':'Parâmetros do job',maxlength:'65536'});
 const draft=make('textarea',{id:'mrex-draft',rows:'6',spellcheck:'false','aria-label':'Editar rascunho de dados',maxlength:'262144'});
 const exportJob=button('mrex-export-job','Salvar job JSON'),exportDraft=button('mrex-export-draft','Salvar cópia do rascunho');
 const preview=make('pre',{id:'mrex-result',class:'mrcw-log',tabindex:'0','aria-label':'Resultado em texto'});
 const table=make('div',{id:'mrex-table',class:'mrex-table'});
 const summary=make('code',{id:'mrex-command'});
 const handoff=make('section',{class:'mrex-grid'});handoff.append(catBox,receiptBox,sourceBox);
 const paramForm=make('div',{id:'mrex-params',class:'mrex-grid'});
 const rawJob=make('details',{open:''});rawJob.append(make('summary',{},'JSON do job'),job);
 const jobs=make('fieldset'); jobs.append(make('legend',{},'Job de prévia'),tools,paramForm,rawJob,exportJob,summary);
 const drafts=make('details'); drafts.append(make('summary',{},'Editar cópia dos dados JSON'),draft,exportDraft);
 dlg.append(top,make('p',{class:'mrcw-hint'},'O editor prepara arquivos. A CLI executa a prévia local. Nenhum original é sobrescrito.'),
            handoff,jobs,drafts,status,table,preview);d.body.append(dlg);
 let byId=new Map(),prior=null;
 const notice=s=>{status.textContent=s;};
 async function fileJSON(input,max=FILE_LIMIT){
  const file=input.files?.[0];if(!file||file.size<2||file.size>max)throw Error('Selecione um JSON no tamanho permitido.');
  return file.text();
 }
 function catalog(c){
  if(!object(c)||c.schema!==CATALOG||!Array.isArray(c.tools)||c.tools.length===0||c.tools.length>64
     ||!c.tools.every(validTool)||new Set(c.tools.map(x=>x.id)).size!==c.tools.length)throw Error('Catálogo incompatível.');
  byId=new Map(c.tools.map(t=>[t.id,t]));
  const groups=new Map();
  for(const t of c.tools){
   if(!groups.has(t.group))groups.set(t.group,make('optgroup',{label:t.group}));
   groups.get(t.group).append(make('option',{value:t.id},t.title));
  }
  tools.replaceChildren(...groups.values());choose();
 }
 function showParameters(t){
  paramForm.replaceChildren();
  for(const [key,type] of Object.entries(t?.parameters||{})){
   if(type==='json'||type==='sha256-or-null')continue;
   const input=make('input',{id:'mrex-param-'+key,type:object(type)?'number':'text',autocomplete:'off'});
   if(object(type)){input.min=type.min;input.max=type.max;input.step=1;}else input.maxLength=512;
   input.value=t.job.parameters[key]??'';
   const label=make('label',{for:input.id},key);
   input.onchange=()=>{
    try{
     const draft=JSON.parse(job.value);
     if(!object(draft.parameters)||draft.tool!==t.id)throw Error('O job atual precisa ser corrigido primeiro.');
     const v=object(type)&&input.value!==''?input.valueAsNumber:type==='file-or-null'&&input.value===''?null:input.value;
     draft.parameters[key]=v;
     const clean=validateJob(JSON.stringify(draft),t);
     job.value=JSON.stringify(clean,null,2);
     notice('Parâmetros atualizados.');
    }catch(e){notice(e.message);}
   };
   label.append(input);paramForm.append(label);
  }
 }
 function choose(){
  const t=byId.get(tools.value);
  job.value=t?JSON.stringify(t.job,null,2):'';
  summary.textContent=t?'./mossrail specialized run '+t.id+' --job '+t.id+'.job.json':'./mossrail specialized catalog > ferramentas.json';
  exportJob.disabled=!t;
  showParameters(t);
  table.replaceChildren();preview.textContent='';
 }
 function download(data,name){
  const link=make('a',{download:name,href:URL.createObjectURL(new Blob([data+'\n'],{type:'application/json'}))});
  d.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
 }
 function renderReceipt(r){
  if(!object(r)||r.schema!==RECEIPT||r.mode!=='preview'||!idOk(r.tool)||!byId.has(r.tool)
     ||typeof r.result_sha256!=='string'||!/^[0-9a-f]{64}$/.test(r.result_sha256)||!own(r,'result'))
   throw Error('Resultado de prévia incompatível.');
  if(tools.value!==r.tool)throw Error('Selecione a ferramenta que gerou este resultado.');
  table.replaceChildren();
  const result=r.result;
  if(object(result)&&Array.isArray(result.columns)&&Array.isArray(result.rows)&&result.columns.length<=40&&result.columns.every(c=>typeof c==='string')){
   const grid=make('table');const th=make('thead');const header=make('tr');
   header.append(...result.columns.map(c=>make('th',{scope:'col'},c)));th.append(header);
   const tb=make('tbody');
   for(const row of result.rows.slice(0,128)){
    if(!Array.isArray(row)&&!object(row))continue;
    const tr=make('tr');
    for(const [i,c] of result.columns.entries()){
     const val=Array.isArray(row)?row[i]:own(row,c)?row[c]:null;
     const cell=make('td');
     if(r.tool==='data-table'&&c!=='id'&&object(row)&&typeof row.id==='string'
        &&['boolean','number','string'].includes(typeof val)
        &&typeof result.source_sha256==='string'&&/^[a-f0-9]{64}$/.test(result.source_sha256)){
      const type=typeof val==='boolean'?'checkbox':typeof val==='number'?'number':'text';
      const input=make('input',{type,'aria-label':row.id+' '+c});
      if(type==='checkbox')input.checked=val;
      else input.value=val;
      if(type==='text')input.maxLength=512;
      if(type==='number')input.step='any';
      input.onchange=()=>{
       try{
        const t=byId.get(r.tool),j=validateJob(job.value,t);
        if(j.parameters.path!==result.path||j.parameters.table!==result.table)
         throw Error('O job atual não aponta para os dados deste resultado.');
        const v=type==='checkbox'?input.checked:type==='number'?input.valueAsNumber:input.value;
        if(type==='number'&&!Number.isFinite(v))throw Error('Digite um número finito.');
        j.parameters.edit={id:row.id,column:c,value:v};
        j.parameters.expected_revision=result.source_sha256;
        job.value=JSON.stringify(j,null,2);
        notice('Célula preparada para prévia. O original não foi alterado.');
       }catch(e){notice(e.message);}
      };
      cell.append(input);
     }else cell.textContent=String(val??'').slice(0,512);
     tr.append(cell);
    }
    tb.append(tr);
   }
   grid.append(th,tb);table.append(grid);
  } else if(object(result)&&Array.isArray(result.edges)&&(Array.isArray(result.nodes)||Array.isArray(result.passes))){
   const list=make('ol');
   for(const e of result.edges.slice(0,128))if(object(e))list.append(make('li',{},String(e.source??e.from??'')+' → '+String(e.target??e.to??'')));
   table.append(list);
  }else if(object(result)&&(Array.isArray(result.frames)||Array.isArray(result.timeline?.frames))){
   const frames=(Array.isArray(result.timeline?.frames)?result.timeline.frames:result.frames).slice(0,4096);
   if(frames.length){
    const label=make('label',{for:'mrex-frame'},'Quadro do resultado');
    const cursor=make('input',{id:'mrex-frame',type:'range',min:0,max:frames.length-1,value:0});
    const detail=make('pre',{class:'mrcw-log',id:'mrex-frame-detail',tabindex:'0'});
    const show=()=>{detail.textContent=JSON.stringify(frames[Number(cursor.value)],null,2).slice(0,16384);};
    cursor.addEventListener('input',show);label.append(cursor);table.append(label,detail);show();
   }
  }
  preview.textContent=JSON.stringify(r,null,2).slice(0,256*1024);
  notice('Resultado carregado: '+r.tool+'.');
 }
 entry.onclick=()=>{prior=d.activeElement;entry.closest('details').open=false;dlg.showModal();catFile.focus();};
 close.onclick=()=>dlg.close();dlg.addEventListener('close',()=>{(prior?.closest('details')?.querySelector('summary')||prior)?.focus();});
 catFile.onchange=async()=>{try{catalog(JSON.parse(await fileJSON(catFile,256*1024)));notice('Catálogo carregado.');}catch(e){notice(e.message);}};
 resultFile.onchange=async()=>{try{renderReceipt(JSON.parse(await fileJSON(resultFile)));}catch(e){notice(e.message);}};
 sourceFile.onchange=async()=>{try{draft.value=JSON.stringify(JSON.parse(await fileJSON(sourceFile,256*1024)),null,2);drafts.open=true;notice('Cópia pronta para editar.');}catch(e){notice(e.message);}};
 tools.onchange=choose;
 exportJob.onclick=()=>{try{const t=byId.get(tools.value);const out=validateJob(job.value,t);download(JSON.stringify(out,null,2),t.id+'.job.json');notice('Job salvo para prévia local.');}catch(e){notice(e.message);}};
 exportDraft.onclick=()=>{try{const out=JSON.parse(draft.value);download(JSON.stringify(out,null,2),'mossrail-rascunho.json');notice('Cópia salva sem alterar o original.');}catch(e){notice(e.message);}};
 if(typeof SPECIALIZED_CATALOG!=='undefined')catalog(SPECIALIZED_CATALOG);else choose();
 return true;
}
if(root.document.readyState==='loading')root.document.addEventListener('DOMContentLoaded',mount,{once:true});else mount();
})(globalThis);
