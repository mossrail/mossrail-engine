/* Semantic journal, codex and dialogue controls. Narrative text remains data. */
(function(scope){
  'use strict';
  const PREFIX='mossrail-narrative-';
  const MOUNTS=new WeakMap();
  const CSS=`
#mossrail-narrative-panel{grid-column:1 / -1;min-width:0;padding:.7rem;border:1px solid var(--line,currentColor)}
#mossrail-narrative-panel h2,#mossrail-narrative-panel h3{margin:.2em 0 .4em}
#mossrail-narrative-panel h2{font-size:1.15em}
#mossrail-narrative-panel h3{font-size:1em}
#mossrail-narrative-panel p,#mossrail-narrative-panel li{margin:.3em 0;overflow-wrap:anywhere}
#mossrail-narrative-panel p[lang]{white-space:pre-line}
#mossrail-narrative-panel select{min-height:44px;max-width:100%;font:inherit;color:inherit;background:#172727;
  margin-inline-start:.5em;padding:.35em;border:1px solid currentColor}
#mossrail-narrative-panel button{max-width:100%;white-space:normal;overflow-wrap:anywhere}
#mossrail-narrative-panel :is(button,select):focus-visible{outline:3px solid var(--lime,#ffe56b);outline-offset:2px}
#mossrail-narrative-dialogue{border-top:1px solid var(--line,currentColor);padding-top:.5em;margin-top:.5em}
#mossrail-narrative-choices{display:flex;flex-wrap:wrap;gap:.4rem;margin:.45em 0}
#mossrail-narrative-subtitle{font-weight:650}
#mossrail-narrative-media audio{max-width:100%;margin:.4rem 0}
`;
  const QUEST_STATUS=Object.freeze({
    available:'Disponível',locked:'Bloqueada',active:'Em andamento',complete:'Concluída'
  });

  function mount(session,catalog,media,requestedLocale){
    const doc=scope.document;
    if(!doc || !session || !['inspect','choose','closeDialogue','startQuest'].every(k=>typeof session[k]==='function') ||
       !catalog || !['resolve','exportJSON','asset'].every(k=>typeof catalog[k]==='function') ||
       !media || typeof media.set!=='function') throw new TypeError('Narrativa local não configurada.');
    if(MOUNTS.has(doc)) return MOUNTS.get(doc);
    const exported=catalog.exportJSON();
    if(typeof exported!=='string'||exported.length>1024*1024) throw new TypeError('Catálogo narrativo inválido.');
    const raw=JSON.parse(exported), tags=Object.keys(raw.locales||{}).sort();
    if(!tags.length || tags.length>32 || !tags.includes(raw.fallback)) throw new TypeError('Idiomas narrativos inválidos.');
    const main=doc.querySelector('main')||doc.body;
    if(!main) throw new Error('Interface narrativa indisponível.');
    const el=(tag,attrs={},text)=>{
      const item=doc.createElement(tag);
      for(const [name,value] of Object.entries(attrs)) item.setAttribute(name,value);
      if(text!==undefined) item.textContent=text;
      return item;
    };
    const setText=(el,text)=>{if(el.textContent!==text) el.textContent=text;};
    const setAttr=(el,name,value)=>{if(el.getAttribute(name)!==value) el.setAttribute(name,value);};
    const button=(name,text)=>el('button',{type:'button',...(name?{id:PREFIX+name}:{})},text);
    let locale=tags.includes(requestedLocale)?requestedLocale:raw.fallback;
    const dir=lang=>typeof catalog.direction==='function' && catalog.direction(lang)==='rtl'?'rtl':'ltr';
    function paint(node,key,blank='',vars,fallback){
      const resolve=name=>typeof name==='string'&&name?catalog.resolve(locale,name,vars):null;
      let found=resolve(key);
      if((!found || found.missing) && fallback) found=resolve(fallback);
      const valid=found && !found.missing && typeof found.text==='string';
      const lang=valid&&found.locale?found.locale:locale;
      setAttr(node,'lang',lang);
      setAttr(node,'dir',dir(lang));
      setText(node,valid?found.text:blank);
      return Boolean(valid);
    }

    doc.head.append(el('style',{id:PREFIX+'css'},CSS));
    const element=el('section',{id:PREFIX+'panel','aria-labelledby':PREFIX+'heading'});
    const heading=el('h2',{id:PREFIX+'heading',tabindex:'-1'},'Narrativa');
    const picker=el('select',{id:PREFIX+'locale'});
    for(const tag of tags){
      let display=tag;
      try{display=new Intl.DisplayNames([tag],{type:'language'}).of(tag)+' · '+tag;}catch{}
      picker.append(el('option',{value:tag,lang:tag,dir:dir(tag)},display));
    }
    picker.value=locale;
    element.append(heading,el('label',{for:picker.id},'Idioma da narrativa'),picker);

    const journal=el('section',{id:PREFIX+'journal','aria-labelledby':PREFIX+'journal-heading'});
    const journalHeading=el('h3',{id:PREFIX+'journal-heading'},'Diário de missões');
    const quests=el('ul',{id:PREFIX+'quests'});
    journal.append(journalHeading,quests);
    const codex=el('section',{id:PREFIX+'codex','aria-labelledby':PREFIX+'codex-heading'});
    const books=el('ul',{id:PREFIX+'entries'});
    const emptyCodex=el('p',{},'Nenhuma entrada descoberta.');
    codex.append(el('h3',{id:PREFIX+'codex-heading'},'Codex'),emptyCodex,books);
    const dialogue=el('section',{id:PREFIX+'dialogue','aria-labelledby':PREFIX+'dialogue-heading',hidden:''});
    const speaker=el('p',{id:PREFIX+'speaker'});
    const body=el('p',{id:PREFIX+'dialogue-text'});
    const subtitle=el('p',{id:PREFIX+'subtitle',role:'status','aria-live':'polite','aria-atomic':'true'});
    const audioNote=el('p',{id:PREFIX+'voice-status'});
    const choices=el('div',{id:PREFIX+'choices','aria-label':'Escolhas de diálogo'});
    const close=button('close','Fechar diálogo');
    dialogue.append(el('h3',{id:PREFIX+'dialogue-heading'},'Diálogo'),
                    speaker,body,subtitle,choices,close,audioNote);
    if(media.element?.nodeType===1 && !media.element.contains(main)){
      dialogue.append(media.element);
    }
    const status=el('p',{id:PREFIX+'status',role:'status','aria-live':'polite','aria-atomic':'true'});
    element.append(journal,codex,dialogue,status);main.append(element);

    const questRows=new Map(), codexRows=new Map(), choiceRows=new Map();
    let previousProjection=null, previousAudio=null, previousFault=null, lastRevision=null, lastLocale=null;
    function prune(rows,used){
      for(const [key,node] of rows) if(!used.has(key)){
        node.element.remove();rows.delete(key);
      }
    }
    function invoke(fn,success){
      try{
        const result=fn();
        const snapshot=render();
        if(result===false || result?.ok===false || snapshot.fault) setText(status,'A ação narrativa não foi aceita.');
        else if(success) setText(status,success);
      }catch{
        setText(status,'A ação narrativa não foi aceita.');
      }
    }
    function updateJournal(view){
      const seen=new Set();
      for(const row of view){
        seen.add(row.id);
        let current=questRows.get(row.id);
        if(!current){
          const item=el('li',{'data-journal-quest':row.id});
          const title=el('strong',{tabindex:'-1'});
          const progress=el('span');
          const objectives=el('ul');
          const start=button(null,'Começar missão');
          start.dataset.quest=row.id;
          start.addEventListener('click',()=>invoke(()=>{
            const result=session.startQuest(row.id);
            if(result!==false && result?.ok!==false && doc.activeElement===start) title.focus();
            return result;
          },'Missão iniciada.'));
          item.append(title,doc.createTextNode(' · '),progress,objectives,start);
          quests.append(item);
          current={element:item,title,progress,objectives,start,targets:new Map()};
          questRows.set(row.id,current);
        }
        current.element.dataset.status=row.status;
        paint(current.title,row.title,'Missão');
        setText(current.progress, QUEST_STATUS[row.status]||'');
        current.start.hidden=row.status!=='available'||row.kind==='main';
        const targets=new Set();
        for(const objective of row.objectives||[]){
          targets.add(objective.id);
          let item=current.targets.get(objective.id);
          if(!item){
            const node=el('li',{'data-objective':objective.id});
            const label=el('span'), count=el('span');
            node.append(label,count);current.objectives.append(node);
            item={element:node,label,count};current.targets.set(objective.id,item);
          }
          paint(item.label,objective.text,'Objetivo',{count:objective.count,required:objective.required});
          setText(item.count,' · '+objective.count+'/'+objective.required);
        }
        prune(current.targets,targets);
        current.objectives.hidden=targets.size===0;
      }
      prune(questRows,seen);
    }
    function updateCodex(view){
      const seen=new Set();
      for(const key of view){
        if(seen.has(key)) continue;
        seen.add(key);
        let row=codexRows.get(key);
        if(!row){
          row={element:el('li',{'data-codex':key})};
          books.append(row.element);codexRows.set(key,row);
        }
        paint(row.element,key,'Entrada descoberta');
      }
      prune(codexRows,seen);emptyCodex.hidden=seen.size!==0;
    }
    function updateDialogue(node,state){
      const hadFocus=doc.activeElement;
      dialogue.hidden=!node;
      if(!node){
        if(previousAudio!==null) media.set('audio',null);
        previousAudio=null;
        prune(choiceRows,new Set());
        setText(subtitle,'');
        if(dialogue.contains(hadFocus)) heading.focus();
        return;
      }
      paint(speaker,node.speaker);speaker.hidden=!speaker.textContent;
      paint(body,node.text,'Texto indisponível.');
      paint(subtitle,node.subtitle,node.voice?'Legenda indisponível.':'',undefined,node.voice?node.text:null);
      subtitle.hidden=!subtitle.textContent;
      const seen=new Set();
      let position=0;
      for(const choice of node.choices||[]){
        seen.add(choice.id);
        let row=choiceRows.get(choice.id);
        if(!row){
          const action=button(null,'');
          action.dataset.choice=choice.id;
          action.addEventListener('click',()=>invoke(()=>session.choose(choice.id),'Escolha aplicada.'));
          choices.append(action);row={element:action};choiceRows.set(choice.id,row);
        }
        paint(row.element,choice.text,'Escolher');
        if(choices.children[position]!==row.element)
          choices.insertBefore(row.element,choices.children[position]||null);
        ++position;
      }
      prune(choiceRows,seen);
      choices.hidden=seen.size===0;
      if(hadFocus?.dataset.choice){
        const kept=choiceRows.get(hadFocus.dataset.choice);
        if(!kept) (choices.firstElementChild || close).focus();
        else if(doc.activeElement!==hadFocus) kept.element.focus();
      }
      const key=JSON.stringify([state?.id??null,state?.node??node.id,locale,node.voice??null]);
      if(previousAudio!==key){
        const path=node.voice?catalog.asset(locale,node.voice):null;
        const result=media.set('audio',typeof path==='string'?path:null);
        setText(audioNote,node.voice && (!path || result?.available===false) ?
          'Áudio indisponível para esta fala. O texto continua disponível.':'');
        audioNote.hidden=!audioNote.textContent;
        previousAudio=key;
      }
    }
    function render(){
      const snapshot=session.inspect();
      if(snapshot.revision!==lastRevision || locale!==lastLocale || snapshot.revision==null){
        lastRevision=snapshot.revision;lastLocale=locale;
        const view=snapshot.view||{};
        const projection=JSON.stringify([locale,view,snapshot.state?.dialogue??null]);
        if(projection!==previousProjection){
          previousProjection=projection;
          element.dataset.locale=locale;
          updateJournal(view.journal||[]);
          updateCodex(view.codex||[]);
          updateDialogue(view.dialogue||null,snapshot.state?.dialogue);
        }
      }
      if(snapshot.fault && !previousFault) setText(status,'O estado narrativo contém uma ação não aceita.');
      previousFault=snapshot.fault;
      return snapshot;
    }
    picker.addEventListener('change',()=>{
      if(tags.includes(picker.value)){locale=picker.value;render();}
    });
    close.addEventListener('click',()=>invoke(()=>session.closeDialogue(),'Diálogo fechado.'));
    element.addEventListener('keydown',event=>event.stopPropagation());
    element.addEventListener('keyup',event=>event.stopPropagation());
    render();
    const api=Object.freeze({render,element});
    MOUNTS.set(doc,api);
    return api;
  }
  scope.MossrailNarrativeView=Object.freeze({mount});
})(globalThis);
