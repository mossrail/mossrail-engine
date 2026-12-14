'use strict';
/* The only binding is the local player extension API. No runtime writes data
   except the explicit offline download offered by the panel. */
(()=>{
  const session=globalThis.MossrailPlaytestSession.create();
  let previousTime=0;
  const panelSession=Object.freeze({...session,start(arm){
    previousTime=0;
    return session.start(arm);
  }});
  const ui=globalThis.MossrailPlaytestPanel.mount(panelSession,()=>{
    const sample=globalThis.crypto.getRandomValues(new Uint8Array(1))[0];
    return sample<128?'A':'B';
  });
  const previous=globalThis.MossrailPortableExtensions;
  globalThis.MossrailPortableExtensions=Object.freeze([
    ...(Array.isArray(previous)?previous:[]),Object.freeze({
      id:'playtest',connect:()=>({
        observeFrame(frame){
          const before=session.inspect().state;
          if(before!=='active')return;
          session.observeFrame(frame);
          if(session.inspect().state!==before)ui.render();
        },
        reset(){session.reset();ui.render();},
        inspect(){return session.inspect();}
      })
    })
  ]);
  function cadence(now){
    if(document.hidden||session.inspect().state!=='active'){previousTime=0;}
    else {
      if(previousTime)session.performance(now-previousTime);
      previousTime=now;
    }
    requestAnimationFrame(cadence);
  }
  requestAnimationFrame(cadence);
  // Count categories only. Error strings, URLs and stacks never reach the session.
  addEventListener('error',()=>session.fault());
  addEventListener('unhandledrejection',()=>session.fault());
})();
