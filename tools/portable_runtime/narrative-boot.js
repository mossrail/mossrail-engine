'use strict';
/* Installed-script host connects authored JSON, the local quest reducer and
   explicit choices to the portable engine. Nothing authored becomes code. */
(()=>{
  const payload=globalThis.MossrailNarrativeData;
  const session=globalThis.MossrailNarrativeSession.create(payload.profile);
  const catalog=globalThis.OficinaGameSystems.importCatalog(JSON.stringify(payload.profile.catalog));
  const host=document.createElement('div');
  host.id='mossrail-narrative-media';
  const media=globalThis.MossrailLocalizedMedia.create(host,payload.media);
  const view=globalThis.MossrailNarrativeView.mount(session,catalog,media,payload.profile.initial_locale);
  if(!host.isConnected)view.element.append(host);
  const existing=globalThis.MossrailPortableExtensions;
  globalThis.MossrailPortableExtensions=Object.freeze([
    ...(Array.isArray(existing)?existing:[]),
    Object.freeze({id:'narrative',connect:()=>({
      observeFrame(frame){session.observeFrame(frame);view.render();},
      reset(){session.reset();view.render();},
      inspect(){return session.inspect();}
    })})
  ]);
})();
