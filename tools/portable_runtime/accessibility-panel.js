/* Optional, local accessibility controls for the portable player. */
(function (scope) {
  'use strict';

  const DEFAULT_KEYS = Object.freeze({
    ArrowLeft:1,KeyA:1,ArrowRight:2,KeyD:2,ArrowUp:4,KeyW:4,
    ArrowDown:8,KeyS:8,Space:16,KeyE:32
  });
  const DEFAULTS = Object.freeze({
    text_pct:100, contrast:'default', color:'default', reduced_motion:false,
    limit_flashes:false, stable_view:false, captions:false, toggle_hold:false,
    speed_pct:100, remap:DEFAULT_KEYS
  });
  const PREFIX = 'mossrail-a11y-';
  const SVG = 'http://www.w3.org/2000/svg';
  const ACTIONS = [[1,'Esquerda'],[2,'Direita'],[4,'Cima'],[8,'Baixo'],[16,'Pular'],[32,'Usar']];
  const KEY_CODE = /^(?:Key[A-Z]|Digit[0-9]|Numpad[0-9]|Arrow(?:Left|Right|Up|Down)|Space|Enter)$/;
  const MOUNTS = new WeakMap();
  const CSS = `
:root[data-mossrail-a11y]{
  --mossrail-a11y-text-scale:1; --mossrail-a11y-panel:#192b2e;
  --mossrail-a11y-ink:#f2f4e6; --mossrail-a11y-focus:#ffe56b;
  --mossrail-a11y-field:#101b1d;
  font-size:calc(14px * var(--mossrail-a11y-text-scale));
}
:root[data-mossrail-a11y] :is(small,output,.plate){font-size:calc(10px * var(--mossrail-a11y-text-scale))}
:root[data-mossrail-a11y] h1{font-size:calc(clamp(19px,3vw,30px) * var(--mossrail-a11y-text-scale))}
:root[data-mossrail-a11y] footer{font-size:calc(12px * var(--mossrail-a11y-text-scale))}
#mossrail-a11y-settings{grid-column:1 / -1;border:1px solid currentColor;border-radius:4px;
  background:var(--mossrail-a11y-panel);color:var(--mossrail-a11y-ink);padding:.65rem;min-width:0}
#mossrail-a11y-settings summary{cursor:pointer;font-weight:700;padding:.25rem;min-height:44px;
  align-content:center;overflow-wrap:anywhere}
#mossrail-a11y-settings fieldset{border:1px solid currentColor;padding:.65rem;min-inline-size:0;margin:.5rem 0}
#mossrail-a11y-settings legend{font-weight:700;padding:0 .2rem}
#mossrail-a11y-settings .mossrail-a11y-fields{display:grid;gap:.55rem;
  grid-template-columns:repeat(auto-fit,minmax(min(100%,13rem),1fr))}
#mossrail-a11y-settings .mossrail-a11y-field-row{display:flex;justify-content:space-between;
  align-items:center;min-height:44px;gap:.5rem;flex-wrap:wrap;overflow-wrap:anywhere}
#mossrail-a11y-settings label{display:flex;align-items:center;min-height:44px;cursor:pointer}
#mossrail-a11y-settings input[type="checkbox"]{width:1.3rem;height:1.3rem;accent-color:#8ae9be}
#mossrail-a11y-settings :is(button,select){min-height:44px;font:inherit;white-space:normal;
  color:var(--mossrail-a11y-ink);background:var(--mossrail-a11y-field);border:1px solid currentColor;
  border-radius:3px;padding:.35rem;max-width:100%}
#mossrail-a11y-settings .mossrail-a11y-remap-buttons{display:flex;gap:.4rem;flex-wrap:wrap}
#mossrail-a11y-settings p,#mossrail-a11y-settings ul{margin:.45rem 0;overflow-wrap:anywhere}
#mossrail-a11y-settings [role="status"]{display:block;min-height:1.45em;margin:.4rem 0}
:root[data-mossrail-a11y] :is(summary,button,select,input,[tabindex]):focus-visible{
  outline:3px solid var(--mossrail-a11y-focus);outline-offset:2px}
#mossrail-a11y-captions{font-size:1rem;padding:.45em .65em;margin:.3em 0 0;
  background:#000;color:#fff;border:1px solid currentColor;overflow-wrap:anywhere}
#mossrail-a11y-captions:empty{display:none}
:root[data-mossrail-contrast="high"]{--ink:#fff;--blue:#fff;--lime:#fff;--clay:#fff;--line:#fff;
  --mossrail-a11y-panel:#000;--mossrail-a11y-ink:#fff;--mossrail-a11y-field:#000;
  background:#000;color:#fff}
:root[data-mossrail-contrast="high"] :is(body,.station,#message){
  background:#000;color:#fff;border-color:#fff}
:root[data-mossrail-contrast="high"] :is(button,select){
  background:#000;color:#fff;border:2px solid #fff}
:root[data-mossrail-contrast="high"] :is(button[data-held],button[aria-pressed="true"]){
  color:#000;background:#fff}
:root[data-mossrail-color="deuteranopia"] #screen{filter:url(#mossrail-a11y-color-deuteranopia)}
:root[data-mossrail-color="tritanopia"] #screen{filter:url(#mossrail-a11y-color-tritanopia)}
:root[data-mossrail-reduced-motion="true"] *, :root[data-mossrail-limit-flashes="true"] *{
  animation:none!important;transition:none!important;scroll-behavior:auto!important}
:root[data-mossrail-stable-view="true"] #screen{transition:none!important;animation:none!important}
@media (orientation:landscape) and (max-height:550px){
  :root[data-mossrail-text-enlarged="true"] main{grid-template-columns:minmax(0,1fr)}
  :root[data-mossrail-text-enlarged="true"] .dock{grid-area:auto;flex-direction:row;flex-wrap:wrap}
}
`;

  function dom(doc, tag, attrs={}, text) {
    const el=doc.createElement(tag);
    for(const [key,val] of Object.entries(attrs)) el.setAttribute(key, val);
    if(text!==undefined) el.textContent=text;
    return el;
  }

  function filters(doc) {
    const svg=doc.createElementNS(SVG,'svg');
    svg.setAttribute('width','0'); svg.setAttribute('height','0');
    svg.setAttribute('aria-hidden','true'); svg.setAttribute('focusable','false');
    svg.style.position='absolute'; svg.style.pointerEvents='none';
    const defs=doc.createElementNS(SVG,'defs'); svg.append(defs);
    for(const [name,values] of [
      ['deuteranopia','1 0 0 0 0  0.15 0.85 0 0 0  0.30 0.15 0.55 0 0'],
      ['tritanopia','0.90 0.10 0 0 0  0 1 0 0 0  0.15 0.35 0.50 0 0']
    ]){
      const filter=doc.createElementNS(SVG,'filter');
      filter.setAttribute('id',PREFIX+'color-'+name);
      filter.setAttribute('color-interpolation-filters','sRGB');
      const matrix=doc.createElementNS(SVG,'feColorMatrix');
      matrix.setAttribute('type','matrix');matrix.setAttribute('values',values+'  0 0 0 1 0');
      filter.append(matrix); defs.append(filter);
    }
    return svg;
  }

  function mount(prefs) {
    const doc=scope.document;
    if(!doc || !prefs || typeof prefs.get!=='function' || typeof prefs.set!=='function'){
      throw new TypeError('Preferências de acessibilidade indisponíveis.');
    }
    if(MOUNTS.has(doc)) return MOUNTS.get(doc);
    const main=doc.querySelector('main');
    if(!main) throw new Error('Interface portátil indisponível.');
    const root=doc.documentElement;
    const style=dom(doc,'style',{id:PREFIX+'styles'},CSS);
    doc.head.append(style);
    doc.body.append(filters(doc));
    const panel=dom(doc,'details',{id:PREFIX+'settings'});
    const summary=dom(doc,'summary',{id:PREFIX+'summary'},'Acessibilidade');
    panel.append(summary);
    const status=dom(doc,'p',{role:'status','aria-live':'polite',id:PREFIX+'status'});
    let caption=doc.getElementById(PREFIX+'captions');
    if(!caption) {
      caption=dom(doc,'p',{id:PREFIX+'captions',role:'status','aria-live':'polite',
                           'aria-atomic':'true','aria-label':'Legendas e estado da partida'});
      (doc.getElementById('screen')?.parentElement || main).append(caption);
    }
    const controls=new Map();

    function group(title) {
      const fs=dom(doc,'fieldset');
      const rows=dom(doc,'div',{class:'mossrail-a11y-fields'});
      fs.append(dom(doc,'legend',{},title),rows);
      panel.append(fs);
      return rows;
    }

    function setting(group,key,description,options) {
      const id=PREFIX+key+(key==='captions'?'-enabled':'');
      const label=dom(doc,'label',{for:id},description);
      const input=options ? dom(doc,'select',{id}) : dom(doc,'input',{type:'checkbox',id});
      if(options) for(const [value,caption] of options){
        input.append(dom(doc,'option',{value:String(value)},caption));
      }
      const row=dom(doc,'div',{class:'mossrail-a11y-field-row'});
      row.append(label,input); group.append(row);controls.set(key,input);
      input.addEventListener('change',()=>{
        const value=!options ? input.checked :
          typeof options[0][0]==='number' ? Number(input.value) : input.value;
        change({[key]:value},'Preferência atualizada.');
      });
    }

    const view=group('Tela e leitura');
    setting(view,'text_pct','Tamanho do texto',[[100,'100%'],[125,'125%'],[150,'150%']]);
    setting(view,'contrast','Contraste',[['default','Padrão'],['high','Alto contraste']]);
    setting(view,'color','Ajuste de cores',[['default','Padrão'],['deuteranopia','Deuteranopia'],['tritanopia','Tritanopia']]);
    setting(view,'reduced_motion','Reduzir movimento visual');
    setting(view,'limit_flashes','Limitar flashes');
    setting(view,'stable_view','Vista estável');
    setting(view,'captions','Mostrar legendas');

    const command=group('Comandos e ritmo');
    setting(command,'toggle_hold','Alternar em vez de segurar');
    setting(command,'speed_pct','Velocidade do jogo',[[100,'100%'],[75,'75%'],[50,'50%']]);
    const mapping=dom(doc,'fieldset');
    mapping.append(dom(doc,'legend',{},'Teclas personalizadas'));
    const action=dom(doc,'select',{id:PREFIX+'action'});
    for(const [value,caption] of ACTIONS) action.append(dom(doc,'option',{value},caption));
    const actionLabel=dom(doc,'label',{for:action.id},'Ação a configurar');
    const actionRow=dom(doc,'div',{class:'mossrail-a11y-field-row'});
    actionRow.append(actionLabel,action);mapping.append(actionRow);
    const buttons=dom(doc,'div',{class:'mossrail-a11y-remap-buttons'});
    const bind=dom(doc,'button',{type:'button',id:PREFIX+'bind','aria-describedby':status.id},'Definir tecla');
    const unbind=dom(doc,'button',{type:'button',id:PREFIX+'unbind'},'Restaurar teclas padrão desta ação');
    const bindings=dom(doc,'ul',{id:PREFIX+'bindings','aria-label':'Teclas em uso'});
    buttons.append(bind,unbind);mapping.append(buttons,bindings);panel.append(mapping);
    const reset=dom(doc,'button',{type:'button',id:PREFIX+'reset'},'Restaurar preferências de acessibilidade');
    panel.append(reset,status);
    main.append(panel);

    let capturing=false;
    const current=()=>({...DEFAULTS,...prefs.get()});
    function refresh(){
      const p=current(), d=root.dataset;
      d.mossrailA11y='enabled';
      d.mossrailTextEnlarged=String(p.text_pct>100);
      d.mossrailContrast=p.contrast; d.mossrailColor=p.color;
      d.mossrailReducedMotion=String(p.reduced_motion);
      d.mossrailLimitFlashes=String(p.limit_flashes);
      d.mossrailStableView=String(p.stable_view);
      d.mossrailCaptions=String(p.captions);
      root.style.setProperty('--mossrail-a11y-text-scale',String(p.text_pct/100));
      caption.hidden=!p.captions;
      for(const [key,input] of controls) {
        if(input.type==='checkbox') input.checked=p[key]===true;
        else input.value=String(p[key]);
      }
      const entries=Object.entries(p.remap || {}).filter(([code,mask])=>
        KEY_CODE.test(code) && ACTIONS.some(([n])=>mask===n)).sort(([a],[b])=>a<b?-1:a>b?1:0);
      bindings.replaceChildren(...entries.map(([code,mask])=>
        dom(doc,'li',{},ACTIONS.find(([n])=>n===mask)[1]+': '+code)));
      const mask=Number(action.value);
      const currentCodes=entries.filter(([,n])=>n===mask).map(([code])=>code).join('|');
      const defaults=Object.keys(DEFAULT_KEYS).filter(code=>DEFAULT_KEYS[code]===mask &&
        (!Object.hasOwn(p.remap || {},code) || p.remap[code]===mask)).sort().join('|');
      unbind.disabled=currentCodes===defaults;
    }
    function change(patch,message) {
      try { prefs.set(patch); status.textContent=message; }
      catch { status.textContent='Não foi possível alterar esta preferência.'; }
      refresh();
    }
    bind.addEventListener('click',()=>{
      bind.focus();
      capturing=true;
      status.textContent='Pressione a nova tecla. Esc cancela.';
    });
    bind.addEventListener('blur',()=>{
      if(capturing){capturing=false;status.textContent='Remapeamento cancelado.';}
    });
    action.addEventListener('change',refresh);
    unbind.addEventListener('click',()=>{
      const mask=Number(action.value);
      const remap=Object.fromEntries(Object.entries(current().remap || {}).filter(([,n])=>n!==mask));
      for(const [code,bit] of Object.entries(DEFAULT_KEYS)){
        if(bit===mask && !Object.hasOwn(remap,code)) remap[code]=bit;
      }
      change({remap},'Teclas padrão desta ação restauradas.');
      bind.focus();
    });
    reset.addEventListener('click',()=>{
      capturing=false;
      if(typeof prefs.reset==='function'){
        try {prefs.reset();status.textContent='Preferências restauradas. A partida não foi reiniciada.';}
        catch {status.textContent='Não foi possível restaurar as preferências.';}
        refresh();
      } else change({...DEFAULTS,remap:{...DEFAULT_KEYS}},'Preferências restauradas. A partida não foi reiniciada.');
    });
    panel.addEventListener('toggle',()=>{
      if(!panel.open) capturing=false;
    });
    panel.addEventListener('keydown',event=>{
      event.stopPropagation();
      if(event.key==='Escape'){
        event.preventDefault();
        if(capturing){capturing=false;status.textContent='Remapeamento cancelado.';}
        else if(panel.open){panel.open=false;summary.focus();}
        return;
      }
      if(!capturing || event.key==='Tab') return;
      event.preventDefault();
      if(event.repeat || event.ctrlKey || event.metaKey || event.altKey || !KEY_CODE.test(event.code)){
        status.textContent='Use uma letra, número, seta, espaço ou Enter. Esc cancela.';
        return;
      }
      capturing=false;
      const mask=Number(action.value);
      const remap=Object.fromEntries(Object.entries(current().remap || {}).filter(([,n])=>n!==mask));
      const shared=Object.hasOwn(remap,event.code);
      remap[event.code]=mask;
      change({remap},shared ? 'Tecla transferida para esta ação.' : 'Tecla personalizada registrada.');
    });
    panel.addEventListener('keyup',event=>event.stopPropagation());
    refresh();
    if(typeof prefs.subscribe==='function') prefs.subscribe(refresh);
    const handle=Object.freeze({element:panel, caption, refresh});
    MOUNTS.set(doc,handle);
    return handle;
  }

  scope.MossrailA11yPanel=Object.freeze({mount});
})(globalThis);
