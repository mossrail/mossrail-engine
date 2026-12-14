'use strict';
/* This script is supplied by the installed packager, not the catalog. */
(()=>{
  const data=globalThis.MossrailLocalizationData;
  const catalog=globalThis.OficinaGameSystems.importCatalog(JSON.stringify(data.catalog));
  const media=globalThis.MossrailLocalizedMedia.create(document,data.media);
  globalThis.MossrailLocalizedRuntime=globalThis.MossrailLocalizedPlayer.mount(catalog,media);
})();
