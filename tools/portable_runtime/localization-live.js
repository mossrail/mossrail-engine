/* Local catalog projection for trusted portable player markup. */
(function(scope){
  'use strict';
  const ID='mossrail-localization';
  const KINDS=['image','audio','video'];
  const PSEUDO='en-XA';
  const FONT='"Noto Sans", "Noto Sans Arabic", "Noto Sans Hebrew", "Noto Sans CJK JP", system-ui, sans-serif';
  const NUM=Object.freeze({type:'number',value:1234.56});
  const DATE=Object.freeze({type:'date',value:Date.UTC(2026,11,13),options:{year:'numeric',month:'long',day:'numeric'}});
  const PRICE=Object.freeze({type:'currency',value:1234.56,currency:'BRL'});
  const EXAMPLES=[
    ['plural','demo.plural',{count:2}],
    ['number','demo.number',{value:NUM,number:NUM,amount:NUM}],
    ['date','demo.date',{value:DATE,date:DATE}],
    ['currency','demo.currency',{value:PRICE,currency:PRICE,price:PRICE,amount:PRICE}],
  ];
  const STATUS={'Carregando':'ui.loading','Motor pronto':'ui.ready','Motor indisponível':'ui.unavailable'};
  const AUDIO={'Som':'ui.sound','Som ligado':'ui.sound_on','Sem áudio':'ui.no_audio'};
  const FIXED=[
    ['main > header h1','ui.title'], ['.dock > div:nth-child(1) .plate','ui.movement'],
    ['.dock > div:nth-child(2) .plate','ui.controls'],
    ['.cross','ui.movement','aria-label'], ['.actions','ui.controls','aria-label'],
    ['.cross button[data-key="4"]','ui.up','aria-label'],
    ['.cross button[data-key="1"]','ui.left','aria-label'],
    ['.cross button[data-key="8"]','ui.down','aria-label'],
    ['.cross button[data-key="2"]','ui.right','aria-label'],
    ['.actions button[data-key="16"]','ui.jump'], ['.actions button[data-key="32"]','ui.use'],
    ['#reset','ui.reset'], ['#record-replay','ui.record_replay'], ['#download-replay','ui.download_replay'],
    ['#screen','ui.canvas','aria-label'],
  ];
  const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
  function mount(catalog,mediaAdapter){
    if(!catalog||!['select','resolve','asset','direction','exportJSON'].every(k=>typeof catalog[k]==='function')||
       !mediaAdapter||typeof mediaAdapter.set!=='function') throw new TypeError('Catálogo e mídia local verificada são obrigatórios.');
    const systems=scope.OficinaGameSystems;
    if(typeof systems?.textOverflow!=='function') throw new TypeError('Medição local de texto indisponível.');
    const doc=scope.document;
    if(!doc?.body||doc.getElementById(ID)) throw new Error('Interface de localização já montada ou indisponível.');
    const exported=catalog.exportJSON();
    if(typeof exported!=='string'||exported.length>1024*1024) throw new TypeError('Catálogo local excede seu limite.');
    const raw=JSON.parse(exported), tags=Object.keys(raw.locales).sort();
    if(!tags.length||tags.length>32||!tags.includes(raw.fallback)) throw new TypeError('Idiomas locais inválidos.');

    const main=doc.querySelector('main')||doc.body;
    const section=doc.createElement('section');
    section.id=ID;
    section.style.fontFamily=FONT;
    section.style.minWidth='0';
    const label=doc.createElement('label'), picker=doc.createElement('select');
    const labelText=doc.createElement('span');
    labelText.id=ID+'-label';
    picker.id=ID+'-select';
    label.htmlFor=picker.id;
    picker.lang='en';
    picker.style.maxWidth='100%';
    for(const tag of [...tags,PSEUDO]){
      const option=doc.createElement('option');
      option.value=tag;
      option.lang=tag;
      option.dir=catalog.direction(tag);
      try{
        option.textContent=tag===PSEUDO?'Pseudo · en-XA':new Intl.DisplayNames([tag],{type:'language'}).of(tag)+' · '+tag;
      }catch(_){option.textContent=tag;}
      picker.append(option);
    }
    label.append(labelText,picker);
    section.append(label);
    const examples=doc.createElement('div');
    examples.id=ID+'-examples';
    examples.setAttribute('aria-live','polite');
    examples.style.overflowWrap='anywhere';
    const demoTargets=[];
    for(const [tag,key,bindings] of EXAMPLES){
      const line=doc.createElement('p');
      line.id=ID+'-'+tag;
      examples.append(line);
      demoTargets.push({element:line,key,bindings,base:key,attribute:null});
    }
    section.append(examples);
    main.append(section);

    const fixed=[];
    function target(element,key,attribute=null,base=null){
      if(!element)return;
      fixed.push({element,key,attribute,base:base??(attribute?element.getAttribute(attribute):element.textContent.trim())??''});
    }
    target(labelText,'ui.language',null,'Idioma');
    target(section,'ui.language','aria-label','Idioma');
    for(const [selector,key,attr] of FIXED)target(doc.querySelector(selector),key,attr);
    const footer=doc.querySelector('main > footer');
    const footerText=footer&&Array.from(footer.childNodes).find(n=>n.nodeType===3&&n.textContent.trim());
    if(footerText){
      const help=doc.createElement('span');
      help.id=ID+'-help';
      help.textContent=footerText.textContent.trim();
      footerText.replaceWith(help);
      target(help,'ui.help');
    }

    const status=doc.querySelector('#status'), sound=doc.querySelector('#sound');
    let activeLocale=raw.fallback, direction='ltr';
    let existingStatus=status?.textContent.trim()||'Carregando', existingSound=sound?.textContent.trim()||'Som';
    let prevStatus=null,prevSound=null,prevPressed=null;
    let projected=new Map(), chosenMedia=[];
    function setText(node,text,attr){
      if(attr){if(node.getAttribute(attr)!==text)node.setAttribute(attr,text);}
      else if(node.textContent!==text)node.textContent=text;
    }
    function paint(row){
      const r=catalog.resolve(activeLocale,row.key,row.bindings||{});
      const node=row.element;
      const text=r.missing?row.base:r.text;
      // Keep layout and arrow controls LTR; only actual language-bearing
      // elements inherit the chosen direction.
      if(!row.attribute){
        node.dir=direction;
        node.lang=activeLocale;
        node.style.fontFamily=FONT;
      }
      setText(node,text,row.attribute);
      projected.set(row.key,{key:row.key,text,locale:r.locale,missing:r.missing,
                             missingArguments:[...r.missingArguments]});
      return text;
    }
    function dynamic(){
      const now=status?.textContent.trim();
      if(now!==undefined&&now!==prevStatus&&own(STATUS,now))existingStatus=now;
      const soundNow=sound?.textContent.trim(), pressed=sound?.getAttribute('aria-pressed');
      if(soundNow!==undefined&&soundNow!==prevSound&&own(AUDIO,soundNow))existingSound=soundNow;
      else if(pressed!==null&&pressed!==undefined&&pressed!==prevPressed)
        existingSound=pressed==='true'?'Som ligado':'Som';
      if(status) prevStatus=paint({element:status,key:STATUS[existingStatus]||'ui.loading',base:existingStatus});
      if(sound) prevSound=paint({element:sound,key:AUDIO[existingSound]||'ui.sound',base:existingSound});
      prevPressed=pressed;
    }
    const observe=new scope.MutationObserver(()=>{
      for(const key of [...Object.values(STATUS),...Object.values(AUDIO)])projected.delete(key);
      dynamic();
    });
    if(status)observe.observe(status,{childList:true,characterData:true,subtree:true});
    if(sound)observe.observe(sound,{childList:true,characterData:true,subtree:true,attributes:true,attributeFilter:['aria-pressed']});

    function setLocale(requested){
      activeLocale=catalog.select(requested);
      if(!tags.includes(activeLocale)&&activeLocale!==PSEUDO) throw Error('O idioma resolvido não pertence ao catálogo.');
      direction=catalog.direction(activeLocale)==='rtl'?'rtl':'ltr';
      doc.documentElement.lang=activeLocale;
      doc.documentElement.dir=direction;
      // Defend layout mirroring at the body boundary; only text nodes receive
      // RTL. The input mapping and actual canvas are untouched.
      doc.body.dir='ltr';
      for(const element of doc.querySelectorAll('.station,.cross,.dock')){
        element.dir='ltr';
      }
      section.dir=direction;
      section.lang=activeLocale;
      picker.value=activeLocale;
      projected=new Map();
      for(const row of [...fixed,...demoTargets])paint(row);
      dynamic();
      chosenMedia=KINDS.map(kind=>{
        const asset=catalog.asset(activeLocale,kind);
        const selected=mediaAdapter.set(kind,asset);
        return selected&&typeof selected==='object'?{...selected}:{kind,path:asset};
      });
      return inspect();
    }
    function inspect(){
      const lines=[...projected.values()];
      const clipping=[];
      for(const row of [...fixed,...demoTargets,...(status?[{element:status,key:STATUS[existingStatus]}]:[]),
                               ...(sound?[{element:sound,key:AUDIO[existingSound]}]:[])]){
        if(row.attribute)continue;
        const actual=systems.textOverflow(row.element);
        if(actual)clipping.push({key:row.key,...actual});
      }
      const media=typeof mediaAdapter.inspect==='function'?mediaAdapter.inspect():chosenMedia;
      return {locale:activeLocale,direction,locales:[...tags,PSEUDO],
        missing:lines.filter(row=>row.missing).map(row=>row.key).sort(),
        missingArguments:lines.filter(row=>row.missingArguments.length).map(row=>({key:row.key,arguments:[...row.missingArguments]})),
        fallbacks:lines.filter(row=>row.locale&&row.locale!==activeLocale).map(row=>({key:row.key,locale:row.locale})),
        texts:Object.fromEntries(lines.map(row=>[row.key,row.text])),clipping,
        media:media.map(row=>({...row}))};
    }
    picker.addEventListener('change',()=>setLocale(picker.value));
    setLocale(raw.fallback);
    return Object.freeze({setLocale,inspect});
  }
  scope.MossrailLocalizedPlayer=Object.freeze({mount});
})(globalThis);
