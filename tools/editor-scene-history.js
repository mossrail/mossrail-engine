/* Read-only view of accepted edits, plus explicit recovery through the scene transaction. */
(()=>{
"use strict";
const history=globalThis.MossrailSceneHistory;
const tools=[...document.querySelectorAll('.file-menu details')].find(e=>e.querySelector('summary')?.textContent.includes('Ferramentas'));
const menu=tools?.querySelector('.menu-actions');
if(!history||!menu) return;
function element(tag,id,text){
 const e=document.createElement(tag);if(id)e.id=id;if(text)e.textContent=text;return e;
}
function button(id,label){const e=element('button',id,label);e.type='button';return e}
const entry=button('mossrail-history-entry','Histórico e recuperação');
menu.append(entry);
const dlg=element('dialog','mossrail-history-dialog');
dlg.setAttribute('aria-labelledby','mossrail-history-title');
const title=element('h2','mossrail-history-title','Histórico da cena');
const state=element('p','mossrail-history-state');
const list=element('ol','mossrail-history-entries');
const backup=button('mossrail-history-recover','Restaurar backup');
const undo=button('mossrail-history-undo','Desfazer');
const redo=button('mossrail-history-redo','Refazer');
const close=button('mossrail-history-close','Fechar');
const buttons=element('div','mossrail-history-actions');
buttons.append(undo,redo,backup,close);
dlg.append(title,state,list,buttons);document.body.append(dlg);
function refresh(){
 const snapshot=history.inspect();
 state.textContent=snapshot.recovery?'Há um backup anterior válido.':'Sem backup anterior válido.';
 const rows=snapshot.entries.map(text=>element('li',null,text));
 list.replaceChildren(...rows);
 if(!rows.length)list.append(element('li',null,'Nenhuma edição nesta sessão.'));
 backup.disabled=!snapshot.recovery;undo.disabled=!snapshot.undo;redo.disabled=!snapshot.redo;
}
entry.addEventListener('click',()=>{
 if(tools)tools.open=false;
 refresh();dlg.showModal();close.focus();
});
backup.addEventListener('click',()=>{history.recover();refresh()});
undo.addEventListener('click',()=>{document.querySelector('#undo')?.click();refresh()});
redo.addEventListener('click',()=>{document.querySelector('#redo')?.click();refresh()});
close.addEventListener('click',()=>dlg.close());
dlg.addEventListener('close',()=>tools?.querySelector('summary')?.focus());
})();
