/* Opt-in, in-memory playtest UI. Only an explicit click creates a local file. */
(function (scope) {
  'use strict';
  const PREFIX='mossrail-playtest-';
  const MOUNTS=new WeakMap();
  const CSS=`
#mossrail-playtest-panel{grid-column:1 / -1;min-width:0;padding:.7rem;border:1px solid var(--line,currentColor)}
#mossrail-playtest-panel h2{font-size:1rem;margin:0 0 .4rem}
#mossrail-playtest-panel p{margin:.35rem 0;overflow-wrap:anywhere}
#mossrail-playtest-panel .mossrail-playtest-actions{display:flex;gap:.4rem;flex-wrap:wrap;align-items:center}
#mossrail-playtest-panel :is(button,select){font:inherit;max-width:100%;min-height:44px}
#mossrail-playtest-panel select{color:inherit;background:#152226;border:1px solid currentColor;border-radius:3px;padding:.35em}
#mossrail-playtest-panel :is(button,select):focus-visible{outline:3px solid var(--lime,#ffe56b);outline-offset:2px}
#mossrail-playtest-panel button:disabled{opacity:.65;cursor:not-allowed}
#mossrail-playtest-panel [role="status"]{min-height:1.25em}
`;
  const MESSAGE=Object.freeze({
    idle:'Nenhum teste está em gravação.',
    active:'Teste em andamento.',
    completed:'Teste concluído pelo objetivo do jogo.',
    stopped:'Teste encerrado manualmente.',
    abandoned:'Abandono registrado no teste.',
  });
  const HINT=Object.freeze({
    A:'Orientação A: use os controles do jogo.',
    B:'Orientação B: use as setas do teclado ou as setas na tela para orientar o personagem.',
  });

  function mount(session,assignArm){
    const doc=scope.document;
    if(!doc || typeof assignArm!=='function' || !session ||
       !['start','finish','feedback','withdraw','inspect','report'].every(k=>typeof session[k]==='function'))
      throw new TypeError('Interface de playtest não configurada.');
    if(MOUNTS.has(doc)) return MOUNTS.get(doc);
    const main=doc.querySelector('main')||doc.body;
    if(!main) throw new Error('Interface de playtest indisponível.');
    const el=(tag,attrs={},content)=>{
      const item=doc.createElement(tag);
      for(const [key,value] of Object.entries(attrs)) item.setAttribute(key,value);
      if(content!==undefined) item.textContent=content;
      return item;
    };
    doc.head.append(el('style',{id:PREFIX+'css'},CSS));
    const element=el('section',{id:PREFIX+'panel','aria-labelledby':PREFIX+'heading'});
    element.append(
      el('h2',{id:PREFIX+'heading'},'Playtest opcional'),
      el('p',{id:PREFIX+'privacy'},
        'Nada é coletado antes de você começar. O teste registra passos da partida, trechos aproximados do percurso, '+
        'eventos do jogo, ritmo local, erros contados e a avaliação que você escolher. Não pede nome nem comentário. '+
        'Os dados ficam na memória desta aba: nada é enviado ou salvo automaticamente.'),
      el('p',{id:PREFIX+'control-note'},
        'A ou B muda só a orientação exibida. Encerrar ou declarar abandono termina o teste, não a partida. '+
        'Apagar elimina a memória do teste, mas não uma cópia que você já baixou.')
    );
    const actions=el('div',{class:PREFIX+'actions'});
    const button=(key,label,attributes={})=>el('button',{id:PREFIX+key,type:'button',...attributes},label);
    const start=button('start','Começar teste',{'aria-describedby':PREFIX+'privacy '+PREFIX+'control-note'});
    const stop=button('stop','Encerrar teste',{'aria-describedby':PREFIX+'hint'});
    const abandon=button('abandon','Abandonar partida',{'aria-describedby':PREFIX+'control-note'});
    const download=button('download','Baixar relatório JSON');
    const withdraw=button('withdraw','Apagar dados do teste',{'aria-describedby':PREFIX+'control-note'});
    const rating=el('select',{id:PREFIX+'rating'});
    rating.append(el('option',{value:''},'Sem avaliação'));
    for(let n=1;n<=5;++n) rating.append(el('option',{value:String(n)},String(n)));
    const feedback=button('feedback','Registrar avaliação');
    actions.append(start,stop,abandon,el('label',{for:rating.id},'Avaliação opcional (1 a 5)'),rating,
                   feedback,download,withdraw);
    const hint=el('p',{id:PREFIX+'hint'});
    const status=el('p',{id:PREFIX+'status',role:'status','aria-live':'polite','aria-atomic':'true'});
    element.append(actions,hint,status);
    main.append(element);

    let mode=null;
    const urls=new Set();
    function revoke(url){
      if(urls.delete(url)) scope.URL.revokeObjectURL(url);
    }
    function refreshFeedback(snapshot){
      feedback.disabled=snapshot.state!=='finished' || !/^[1-5]$/.test(rating.value);
    }
    function render(){
      const snapshot=session.inspect();
      const state=snapshot.state, previous=mode;
      if(state===previous) return snapshot;
      mode=state;
      element.dataset.state=state;
      const hadFocus=doc.activeElement;
      const idle=state==='idle', active=state==='active', finished=state==='finished';
      start.disabled=!idle;
      stop.disabled=!active;abandon.disabled=!active;
      rating.disabled=!finished;download.disabled=!finished;withdraw.disabled=idle;
      if(state!==previous) rating.value=finished && snapshot.feedback!=null?String(snapshot.feedback):'';
      refreshFeedback(snapshot);
      const guidance=idle?'':HINT[snapshot.arm]||'';
      if(hint.textContent!==guidance) hint.textContent=guidance;
      hint.hidden=!guidance;
      if(state!==previous){
        status.textContent=finished?(MESSAGE[snapshot.outcome]||'Teste finalizado.'):(MESSAGE[state]||'');
        if(hadFocus?.disabled && element.contains(hadFocus)){
          if(active) stop.focus();
          else if(finished) download.focus();
          else if(idle) start.focus();
        }
      }
      return snapshot;
    }
    function run(operation,success){
      try{
        if(operation()===false) throw new Error('Ação rejeitada pelo coletor.');
        render();
        if(success) status.textContent=success;
      }catch{
        status.textContent='Não foi possível aplicar esta ação do teste.';
      }
    }
    start.addEventListener('click',()=>run(()=>{
      if(session.inspect().state!=='idle') return;
      const arm=assignArm();
      if(arm!=='A'&&arm!=='B') throw new TypeError('Orientação inválida.');
      return session.start(arm);
    }));
    stop.addEventListener('click',()=>run(()=>session.finish('stopped')));
    abandon.addEventListener('click',()=>run(()=>session.finish('abandoned')));
    rating.addEventListener('change',()=>refreshFeedback(session.inspect()));
    feedback.addEventListener('click',()=>run(()=>{
      if(session.inspect().state!=='finished' || !/^[1-5]$/.test(rating.value)) return;
      return session.feedback(Number(rating.value));
    },'Avaliação registrada neste teste.'));
    withdraw.addEventListener('click',()=>run(()=>{
      session.withdraw();
      for(const url of urls) revoke(url);
    },'Dados do teste apagados desta aba.'));
    download.addEventListener('click',()=>run(()=>{
      if(session.inspect().state!=='finished') return;
      const report=session.report();
      if(!report || report.schema!=='mossrail.playtest-session/v1') throw new Error('Relatório indisponível.');
      const data=new scope.Blob([JSON.stringify(report,null,2)+'\n'],{type:'application/json'});
      const url=scope.URL.createObjectURL(data);
      urls.add(url);
      const link=el('a',{href:url,download:'mossrail-playtest.json',hidden:''});
      element.append(link);
      try{link.click();}
      finally{link.remove();scope.setTimeout(()=>revoke(url),1500);}
      status.textContent='Download local iniciado.';
    }));
    // Panel keyboard operations must not become player inputs.
    element.addEventListener('keydown',event=>event.stopPropagation());
    element.addEventListener('keyup',event=>event.stopPropagation());
    render();
    const api=Object.freeze({render,element});
    MOUNTS.set(doc,api);
    return api;
  }

  scope.MossrailPlaytestPanel=Object.freeze({mount});
})(globalThis);
