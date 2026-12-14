'use strict';
/* Trust comes from the installed packager; data remains local and bounded. */
(()=>{
  const prefs=globalThis.MossrailA11yPreferences.create(globalThis);
  globalThis.MossrailA11yPanel.mount(prefs);
  globalThis.MossrailA11yAdapter=Object.freeze({prefs});
  const existing=globalThis.MossrailPortableExtensions;
  globalThis.MossrailPortableExtensions=[
    ...(Array.isArray(existing)?existing:[]),
    {id:'accessibility-captions',connect:()=>globalThis.MossrailA11yCaptions.connect(
      prefs,globalThis.MossrailA11yTranscripts||{})}
  ];
})();
