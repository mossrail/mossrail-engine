/* Editor-only palette/terminal: trusted route table, not an OS shell. */
(function(root){
'use strict';
const ROUTES=Object.freeze([
 ['scene','Mostrar cena','#stage-scene','edição palco'],
 ['preview','Mostrar prévia','#stage-preview','visualizar palco'],
 ['assets','Abrir navegador de assets','#tab-assets','projeto recursos ativos'],
 ['timeline','Abrir linha de animação','#tab-timeline','poses tempo'],
 ['console','Abrir console do editor','#tab-console','registros mensagens'],
 ['fit','Enquadrar cena','#fit','zoom câmera'],
 ['undo','Desfazer alteração','#undo','histórico voltar'],
 ['redo','Refazer alteração','#redo','histórico avançar'],
 ['export','Exportar cena JSON','#export','salvar download'],
 ['help','Listar comandos permitidos',null,'ajuda lista'],
 ['clear','Limpar saída do terminal',null,'log apagar'],
].map(([id,label,target,aliases])=>Object.freeze({id,label,target,aliases})));
const byId=new Map(ROUTES.map(route=>[route.id,route]));
const normalize=s=>String(s).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim();
function install(){
 const d=root.document;
 if(!d||d.getElementById('mrcw-dialog'))return false;
 const stage=d.getElementById('stage-scene'), file=d.querySelector('.file-menu');
 if(!stage||!file)return false;
 const tools=file.querySelector('[data-run="fit-art"]')?.closest('details')||[...file.querySelectorAll('details')].at(-1);
 const menu=tools?.querySelector('.menu-actions');
 if(!menu)return false;
 const make=(tag,attrs={},text='')=>{
  const element=d.createElement(tag);
  for(const [key,val] of Object.entries(attrs))element.setAttribute(key,String(val));
  if(text)element.textContent=text;
  return element;
 };
 const entry=make('button',{id:'mrcw-entry',type:'button','aria-haspopup':'dialog','aria-controls':'mrcw-dialog',
  'aria-keyshortcuts':'Control+Shift+P Meta+Shift+P'},'Paleta e terminal');
 menu.append(entry);
 const dialog=make('dialog',{id:'mrcw-dialog',class:'mrcw-dialog','aria-labelledby':'mrcw-title','aria-describedby':'mrcw-hint'});
 const top=make('div',{class:'mrcw-top'});
 const closeButton=make('button',{type:'button',id:'mrcw-close','aria-label':'Fechar comandos'},'Fechar');
 const hint=make('p',{id:'mrcw-hint','class':'mrcw-hint'},'Ações do editor. Não é um terminal do sistema.');
 top.append(make('h2',{id:'mrcw-title'},'Comandos da Mossrail'),closeButton);
 const tabs=make('div',{class:'mrcw-tabs',role:'tablist','aria-label':'Modo de comando'});
 function tab(mode,label){
  return make('button',{type:'button',id:'mrcw-'+mode+'-tab',role:'tab','aria-controls':'mrcw-'+mode,
   'aria-selected':'false',tabindex:-1},label);
 }
 const paletteTab=tab('palette','Paleta'), terminalTab=tab('terminal','Terminal');
 tabs.append(paletteTab,terminalTab);
 const palette=make('section',{id:'mrcw-palette',role:'tabpanel','aria-labelledby':'mrcw-palette-tab'});
 const term=make('section',{id:'mrcw-terminal',role:'tabpanel','aria-labelledby':'mrcw-terminal-tab',hidden:''});
 const search=make('input',{id:'mrcw-search',type:'search',maxlength:96,autocomplete:'off',
  placeholder:'Ex.: prévia, ativos, desfazer','aria-controls':'mrcw-results'});
 const matches=make('p',{id:'mrcw-matches',role:'status','aria-live':'polite',class:'mrcw-hint'});
 const list=make('ul',{id:'mrcw-results',class:'mrcw-results','aria-label':'Comandos encontrados'});
 const notice=make('p',{id:'mrcw-feedback',role:'status','aria-live':'polite',class:'mrcw-feedback'});
 palette.append(make('label',{for:'mrcw-search'},'Buscar ações pelo nome'),search,matches,list,notice);
 const form=make('form',{class:'mrcw-form',autocomplete:'off'});
 const input=make('input',{id:'mrcw-input',type:'text',maxlength:96,spellcheck:'false',autocapitalize:'none',
  autocomplete:'off',placeholder:'help, preview, undo…'});
 const submit=make('button',{type:'submit'},'Executar');
 const log=make('pre',{id:'mrcw-log',class:'mrcw-log',role:'log','aria-live':'polite','aria-label':'Saída dos comandos',tabindex:0});
 form.append(make('label',{for:'mrcw-input'},'Um comando por vez'),input,submit);
 term.append(form,log);
 dialog.append(top,hint,tabs,palette,term);
 d.body.append(dialog);

 let prior=null,selectionMode='palette',lines=[];
 function appendLog(text){
  lines.push(String(text).slice(0,256));
  if(lines.length>32)lines=lines.slice(-32);
  log.textContent=lines.join('\n');log.scrollTop=log.scrollHeight;
 }
 function enabled(route){
  const target=route.target?d.querySelector(route.target):null;
  return !route.target||Boolean(target&&!target.disabled&&target.getAttribute('aria-disabled')!=='true');
 }
 function execute(token){
  // The route ID is never used as a selector, URL, or script source.
  const route=byId.get(token);
  if(!route)return 'Comando não reconhecido. Use help para ver a lista.';
  if(!enabled(route))return 'Indisponível agora: '+route.label+'.';
  if(route.id==='help')return 'Permitidos: '+ROUTES.map(r=>r.id).join(', ')+'.';
  if(route.id==='clear'){lines=[];log.textContent='';return 'Saída limpa.';}
  const status=d.getElementById('status'), before=status?.textContent;
  try{d.querySelector(route.target).click();}
  catch{return 'Não foi possível acionar: '+route.label+'.';}
  const updated=status?.textContent;
  return updated&&updated!==before?updated:'Ação acionada: '+route.label+'.';
 }
 function resultButtons(){return [...list.querySelectorAll('button:not(:disabled)')]}
 function render(){
  const words=normalize(search.value).split(/\s+/u).filter(Boolean);
  const result=ROUTES.filter(r=>words.every(word=>normalize([r.id,r.label,r.aliases].join(' ')).includes(word)));
  const items=result.map(r=>{
   const li=make('li'), b=make('button',{type:'button','data-mrcw-route':r.id});
   b.append(make('span',{},r.label),make('kbd',{},r.id));
   b.disabled=!enabled(r);
   li.append(b);return li;
  });
  list.replaceChildren(...items);
  matches.textContent=result.length?String(result.length)+' ações encontradas.':'Nenhuma ação encontrada.';
 }
 function runPalette(token){
  notice.textContent=execute(token);
  render();
  // Replacing filtered items should never drop focus out of the modal.
  const now=[...list.querySelectorAll('button')].find(b=>b.dataset.mrcwRoute===token&&!b.disabled);
  (now||search).focus();
 }
 function showMode(mode,focusPane=true){
  selectionMode=mode;
  for(const [pane,button,selected] of [[palette,paletteTab,mode==='palette'],[term,terminalTab,mode==='terminal']]){
   pane.hidden=!selected;button.tabIndex=selected?0:-1;button.setAttribute('aria-selected',String(selected));
  }
  if(mode==='palette')render();
  if(focusPane)(mode==='palette'?search:input).focus();
 }
 function open(mode){
  if(!dialog.open){
   const active=d.activeElement;
   prior=active===entry?tools.querySelector('summary'):active;
   tools.open=false;
   search.value='';notice.textContent='';
   dialog.showModal();
  }
  showMode(mode);
 }
 function close(){
  if(!dialog.open)return;
  dialog.close();
  const candidate=prior;
  prior=null;
  if(candidate&&candidate!==d.body&&candidate.isConnected&&candidate.getClientRects().length&&!candidate.disabled)
   candidate.focus();
  else stage.focus();
 }
 entry.addEventListener('click',()=>open('palette'));
 closeButton.addEventListener('click',close);
 paletteTab.addEventListener('click',()=>showMode('palette'));
 terminalTab.addEventListener('click',()=>showMode('terminal'));
 tabs.addEventListener('keydown',event=>{
  if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;
  event.preventDefault();
  const mode=event.key==='Home'?'palette':event.key==='End'?'terminal':selectionMode==='palette'?'terminal':'palette';
  showMode(mode,false);(mode==='palette'?paletteTab:terminalTab).focus();
 });
 dialog.addEventListener('cancel',event=>{event.preventDefault();close()});
 search.addEventListener('input',render);
 search.addEventListener('keydown',event=>{
  if(event.isComposing||!['Enter','ArrowDown'].includes(event.key))return;
  event.preventDefault();
  const first=resultButtons()[0];
  if(!first){notice.textContent='Nenhuma ação disponível.';return;}
  if(event.key==='Enter')runPalette(first.dataset.mrcwRoute);
  else first.focus();
 });
 list.addEventListener('keydown',event=>{
  if(!['ArrowDown','ArrowUp','Home','End'].includes(event.key))return;
  const items=resultButtons(),i=items.indexOf(event.target);
  if(i<0)return;
  event.preventDefault();
  const n=event.key==='Home'?0:event.key==='End'?items.length-1:
          event.key==='ArrowDown'?Math.min(i+1,items.length-1):i-1;
  (items[n]||search).focus();
 });
 list.addEventListener('click',event=>{
  const target=event.target.closest('button[data-mrcw-route]');
  if(target&&!target.disabled)runPalette(target.dataset.mrcwRoute);
 });
 form.addEventListener('submit',event=>{
  event.preventDefault();
  const typed=input.value.trim();
  if(!typed)return;
  const token=typed.toLowerCase();
  input.value='';
  if(token==='clear'){execute(token);input.focus();return;}
  appendLog('> '+typed.slice(0,96));
  appendLog(typed.length<=32&&/^[a-z]+$/.test(token)?execute(token):
   'Sintaxe inválida. Digite somente um comando de help, sem parâmetros.');
  input.focus();
 });
 root.addEventListener('keydown',event=>{
  if(event.defaultPrevented||event.isComposing||event.repeat||event.altKey||
     !(event.ctrlKey||event.metaKey)||!event.shiftKey||event.key.toLowerCase()!=='p')return;
  event.preventDefault();open('palette');
 });
 return true;
}
root.MossrailEditorCommands=Object.freeze({install});
if(root.document.readyState==='loading')root.document.addEventListener('DOMContentLoaded',install,{once:true});
else install();
})(window);
