/* Game View: an importable WASM build in an isolated, offline player. */
(()=>{
"use strict";
const scene=document.querySelector('#palco');
const stage=scene?.querySelector('.viewport');
const bar=scene?.querySelector('.bar');
const original=document.querySelector('#stage-scene');
const preview=document.querySelector('#stage-preview');
if(!stage||!bar||!original||!preview) return;

const MAX_FILE=2*1024*1024;
const HOST="mossrail-game-view";
const importsAllowed=new Set(["proc_exit","fd_write","fd_close","fd_seek","fd_fdstat_get"]);
let wasm=null;
let frame=null;
let generation=0;
function create(tag,attributes,text){
 const e=document.createElement(tag);
 for(const [key,value] of Object.entries(attributes))e.setAttribute(key,value);
 if(text!==undefined)e.textContent=text;
 return e;
}
const tab=create('button',{id:'stage-game',type:'button','aria-pressed':'false','aria-controls':HOST},'Jogo');
bar.insertBefore(tab,preview.nextSibling);
const pane=create('div',{id:HOST,class:'mossrail-gamehost',hidden:'','aria-label':'Jogo executável'});
const actions=create('div',{class:'mossrail-gamehost-actions'});
const upload=create('input',{id:'game-build-input',type:'file',accept:'.html,text/html',hidden:''});
const activate=create('button',{id:'game-import',type:'button'},'Abrir build Web');
const reset=create('button',{id:'game-reset',type:'button',disabled:''},'Reiniciar');
const report=create('span',{id:'game-message',role:'status'},'Abra o index.html exportado pela Mossrail.');
actions.append(activate,reset,report,upload);
const display=create('div',{class:'mossrail-gamehost-display'});
pane.append(actions,display);stage.append(pane);

function choose(active){
 tab.setAttribute('aria-pressed',String(active));
 pane.hidden=!active;
 stage.classList.toggle('mossrail-game-active',active);
 if(active){
  for(const b of [original,preview])b.setAttribute('aria-pressed','false');
  if(wasm&&!frame) start();
 }else stop();
}
function stop(){
 if(frame){frame.remove();frame=null}
}
function start(){
 if(!wasm||pane.hidden)return;
 stop();
 // Only bytes of the WASM payload are taken from the input; use our own
 // reviewed player template and JS. Do not execute its input HTML or scripts.
 const html=PLAYER_TEMPLATE.replace('@OF_TITLE@','Mossrail · Jogo')
        .replace('@OF_WASM@',()=>wasm)
        .replace('@OF_JS@',()=>PLAYER_JS)
        .replace('<head>','<head><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'unsafe-inline\' \'wasm-unsafe-eval\'; style-src \'unsafe-inline\'; img-src data: blob:; media-src data: blob:; font-src data:; base-uri \'none\'; form-action \'none\'">');
 frame=create('iframe',{id:'mossrail-game-frame',title:'Jogo Mossrail',sandbox:'allow-scripts',referrerpolicy:'no-referrer'});
 frame.srcdoc=html;display.append(frame);
}
async function load(file){
 if(!file)return;
 const request=++generation;
 stop();wasm=null;reset.disabled=true;
 delete report.dataset.sourceType;delete report.dataset.sourceSha256;
 delete report.dataset.authenticated;delete report.dataset.htmlExecuted;
 report.dataset.importState='validating';
 try{
  if(file.size<16||file.size>MAX_FILE) throw Error('Build Web vazio ou acima de 2 MiB.');
  // Read the expected serialized payload only. Parsing a foreign HTML
  // tree could start loading resources even before it was attached.
  const source=await file.arrayBuffer();
  let input;
  try{input=new TextDecoder('utf-8',{fatal:true}).decode(source);}
  catch{throw Error('Build Web não está em UTF-8 válido.');}
  const marker='<script id="oficina-wasm" type="application/octet-stream">';
  const endTag='<'+'/script>';
  const first=input.indexOf(marker),last=input.indexOf(endTag,first+marker.length);
  if(first<0||last<0||input.indexOf(marker,first+marker.length)>=0)
    throw Error('O arquivo não contém um build WASM portátil da Mossrail.');
  const raw=input.slice(first+marker.length,last).trim();
  if(raw.length>MAX_FILE||!/^AGFzbQ[A-Za-z0-9+/]*={0,2}$/.test(raw))throw Error('Payload WASM inválido.');
  let module;
  try{module=await WebAssembly.compile(Uint8Array.from(atob(raw),c=>c.charCodeAt(0)));}
  catch{throw Error('Payload WASM inválido.');}
  const kinds=new Map(WebAssembly.Module.exports(module).map(row=>[row.name,row.kind]));
  if(kinds.get('memory')!=='memory'||!['_initialize','oficina_reset','oficina_step','oficina_rgba','oficina_audio','oficina_audio_samples',
       'oficina_report','oficina_report_size','oficina_frame','oficina_width','oficina_height'].every(k=>kinds.get(k)==='function')||
     WebAssembly.Module.imports(module).some(row=>row.module!=='wasi_snapshot_preview1'||
       row.kind!=='function'||!importsAllowed.has(row.name)))
      throw Error('A API deste módulo não é compatível com o player Mossrail.');
  if(!globalThis.crypto?.subtle)throw Error('A conferência SHA-256 exige um contexto seguro do navegador.');
  const digest=new Uint8Array(await crypto.subtle.digest('SHA-256',source));
  if(request!==generation)return;
  report.dataset.sourceType='portable-wasm-html';
  report.dataset.sourceSha256=Array.from(digest,n=>n.toString(16).padStart(2,'0')).join('');
  report.dataset.authenticated='false';report.dataset.htmlExecuted='false';
  report.dataset.importState='validated';
  wasm=raw;reset.disabled=false;report.textContent='Build carregado. Clique no jogo para usar os controles.';
  if(!pane.hidden)start();
 }catch(error){
  if(request===generation){
   report.dataset.importState='rejected';
   report.textContent=error?.message||'Não foi possível carregar este jogo.';
  }
 }
}
tab.addEventListener('click',()=>{
 // Pause the authored timeline before showing the live game canvas.
 original.click();
 choose(true);
});
for(const b of [original,preview]) b.addEventListener('click',()=>choose(false));
const chooser=new MutationObserver(()=>{
 if(!pane.hidden&&[original,preview].some(b=>b.getAttribute('aria-pressed')==='true'))choose(false);
});
for(const b of [original,preview])chooser.observe(b,{attributes:true,attributeFilter:['aria-pressed']});
activate.addEventListener('click',()=>upload.click());
reset.addEventListener('click',()=>start());
upload.addEventListener('change',()=>{const f=upload.files[0];upload.value='';void load(f)});
})();
