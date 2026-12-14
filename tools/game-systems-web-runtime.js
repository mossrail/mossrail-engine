/* Oficina Web: saves, input actions and text catalogs. No dependencies. */
(function (root) {
 'use strict';
 const own = (a, k) => Object.prototype.hasOwnProperty.call(a, k);
 const jsonCopy = value => JSON.parse(JSON.stringify(value));
 function saves({storage, key, version, initial, validate, migrations = {}, maxChars = 262144}) {
  if (!storage || typeof storage.getItem !== 'function' || typeof storage.setItem !== 'function' ||
      typeof key !== 'string' || !key || !Number.isSafeInteger(version) || version < 1 ||
      typeof validate !== 'function' || typeof initial !== 'function' ||
      !Number.isSafeInteger(maxChars) || maxChars < 1) throw new TypeError('Invalid save options');
  const keys = [key + ':a', key + ':b'];
  let known = null; // Compare complete slot bytes, not just a reused revision after recovery.
  function inspect() {
   const candidates = [];
   let future = false, damaged = false;
   for (const [slot, name] of keys.entries()) {
    const raw = storage.getItem(name);
    if (raw === null) continue;
    try {
     if (raw.length > maxChars) throw new Error('Oversized slot');
     const doc = JSON.parse(raw);
     if (!doc || !Number.isSafeInteger(doc.revision) || doc.revision < 1 ||
         !Number.isSafeInteger(doc.version) || doc.version < 1 || !own(doc, 'data')) throw new Error('Invalid envelope');
     if (doc.version > version) { future = true; continue; }
     let data = doc.data;
     let schema = doc.version;
     for (; schema < version; schema++) {
      if (!own(migrations, schema) || typeof migrations[schema] !== 'function') throw new Error('Missing migration');
      data = migrations[schema](data);
     }
     if (validate(data) !== true) throw new Error('Invalid payload');
     candidates.push({slot, revision: doc.revision, version: doc.version, data: jsonCopy(data), raw});
    } catch { damaged = true; }
   }
   candidates.sort((a,b) => b.revision - a.revision);
   return {best: candidates[0], future, damaged};
  }
  function load() {
   try {
    const {best, future, damaged} = inspect();
    if (future) return {status:'future', data:null};
    known = best?.raw ?? null;
    if (!best && damaged) return {status:'corrupt', data:null};
    const data = best?.data ?? jsonCopy(initial());
    if (validate(data) !== true) throw new Error('Invalid initial state');
    return {status: best ? (damaged ? 'recovered' : (best.version < version ? 'migrated' : 'ok')) : 'new', data};
   } catch { return {status:'unavailable', data:null}; }
  }
  function save(data) {
   let safe;
   try {
    if (validate(data) !== true) return {status:'invalid'};
    safe = jsonCopy(data);
    if (validate(safe) !== true) return {status:'invalid'};
   } catch { return {status:'invalid'}; }
   try {
    const {best, future, damaged} = inspect();
    if (future) return {status:'future'};
    if (damaged && !best) return {status:'corrupt'};
    if ((best?.raw ?? null) !== known) return {status:'conflict'};
    const revision = (best?.revision ?? 0) + 1;
    if (!Number.isSafeInteger(revision)) return {status:'overflow'};
    const raw = JSON.stringify({version, revision, data:safe});
    if (raw.length > maxChars) return {status:'oversized'};
    const slot = keys[best ? 1-best.slot : 0];
    storage.setItem(slot, raw);
    if (storage.getItem(slot) !== raw) return {status:'unavailable'};
    known = raw;
    return {status:'ok', revision};
   } catch { return {status:'unavailable'}; }
  }
  return Object.freeze({load, save});
 }

 function actions() {
  const sources = new Map(), counts = new Map(), pressed = new Set(), released = new Set();
  function set(source, names) {
   const next = new Set(names), old = sources.get(source) ?? new Set();
   for (const name of old) if (!next.has(name)) {
    const count = counts.get(name) - 1;
    if (count === 0) { counts.delete(name); released.add(name); }
    else counts.set(name, count);
   }
   for (const name of next) if (!old.has(name)) {
    const count = counts.get(name) ?? 0;
    if (count === 0) pressed.add(name);
    counts.set(name, count+1);
   }
   if (next.size) sources.set(source, next); else sources.delete(source);
  }
  function sample() {
   const frame = {down:new Set(counts.keys()), pressed:new Set(pressed), released:new Set(released)};
   pressed.clear(); released.clear();
   return frame;
  }
  function clear(prefix = '') {
   for (const source of sources.keys()) if (source.startsWith(prefix)) set(source, []);
  }
  return Object.freeze({set, sample, clear});
 }

 function connectInput({actions:state, win, surface, keys = {}, pads = {}, axis = {}, deadzone = 0.25}) {
  if (!(deadzone >= 0 && deadzone < 1)) throw new RangeError('Invalid gamepad deadzone');
  const handlers = [];
  function on(target,event,fn){target.addEventListener(event,fn);handlers.push(() => target.removeEventListener(event,fn));}
  const keyboardAllowed = e => !e.defaultPrevented && !(e.target?.closest?.('input,textarea,select,button,[contenteditable]'));
  on(win,'keydown',e => {
   if (!own(keys,e.code) || !keyboardAllowed(e) || e.ctrlKey || e.metaKey || e.altKey) return;
   e.preventDefault(); if (!e.repeat) state.set('key:'+e.code,[keys[e.code]]);
  });
  on(win,'keyup',e => { if (own(keys,e.code)) state.set('key:'+e.code,[]); });
  on(win,'blur',() => state.clear());
  on(surface,'pointerdown',e => {
   const button = e.target.closest?.('[data-action]');
   if (!button || !surface.contains(button) || e.button !== 0) return;
   if (typeof surface.setPointerCapture === 'function') {
    try { surface.setPointerCapture(e.pointerId); } catch { return; }
   }
   state.set('touch:'+e.pointerId,[button.dataset.action]);
  });
  for (const event of ['pointerup','pointercancel','lostpointercapture'])
   on(surface,event,e => state.set('touch:'+e.pointerId,[]));
  const previous = new Set();
  function pollGamepads() {
   const present = new Set();
   let connected = [];
   try {
    if (!win.document || (!win.document.hidden && win.document.hasFocus())) connected = win.navigator?.getGamepads?.() ?? [];
   } catch {} // Permissions Policy can disable access in embedded workflows.
   for (const pad of connected) {
    if (!pad?.connected || pad.mapping !== 'standard') continue;
    const source = 'pad:'+pad.index;
    const names = [];
    for (const [i,name] of Object.entries(pads)) if(pad.buttons[i]?.pressed) names.push(name);
    for (const [i,[negative,positive]] of Object.entries(axis)) {
     const value = pad.axes[i];
     if (value < -deadzone && negative) names.push(negative);
     if (value > deadzone && positive) names.push(positive);
    }
    present.add(source); state.set(source,names);
   }
   for (const source of previous) if (!present.has(source)) state.set(source,[]);
   previous.clear(); for (const source of present) previous.add(source);
  }
  function dispose() { handlers.splice(0).forEach(fn => fn()); previous.clear(); state.clear(); }
  return Object.freeze({pollGamepads,dispose});
 }

 const pseudoLocale = 'en-XA';
 const markers = /\{([A-Za-z0-9_]+)\}/g;
 const categories = ['zero','one','two','few','many','other'];
 const record = value => value !== null && typeof value === 'object' &&
  (Object.getPrototypeOf(value) === Object.prototype || Object.getPrototypeOf(value) === null);
 const canonical = value => {
  try { return typeof value === 'string' ? Intl.getCanonicalLocales(value)[0] : undefined; }
  catch { return undefined; }
 };
 function dictionaries(value, convert) {
  if (!record(value)) throw new TypeError('Expected locale dictionaries');
  const result = Object.create(null);
  for (const [tag, dictionary] of Object.entries(value)) {
   const locale = canonical(tag);
   if (!locale || locale === pseudoLocale || own(result,locale) || !record(dictionary))
    throw new TypeError('Invalid, reserved or duplicated locale: '+tag);
   result[locale] = Object.fromEntries(Object.entries(dictionary).map(([key,entry])=>{
    if (!key) throw new TypeError('Empty localization key');
    return [key,convert(entry)];
   }));
  }
  return result;
 }
 function pluralEntry(entry) {
  if (typeof entry === 'string') return entry;
  if (!record(entry) || !own(entry,'other') ||
      Object.entries(entry).some(([k,v])=>!categories.includes(k)||typeof v!=='string'))
   throw new TypeError('Invalid plural message');
  return {...entry};
 }
 function relAsset(path) {
  if (typeof path !== 'string' || /[\\:%?#\x00-\x1f\x7f]/.test(path) ||
      path.split('/').some(segment=>!segment || segment==='.' || segment==='..' || segment!==segment.trim()))
   throw new TypeError('Expected a project-relative localized asset path');
  return path;
 }
 function pseudotext(text) {
  const accents = {a:'á',e:'ë',i:'ï',o:'ô',u:'ü',A:'Á',E:'Ë',I:'Ï',O:'Ô',U:'Ü'};
  return text.normalize('NFC').replace(/[aeiouà-åè-ïò-öù-üAEIOUÀ-ÅÈ-ÏÒ-ÖÙ-Ü]/g, ch=>(accents[ch]??ch).repeat(2));
 }
 function catalog({version=1,locales,fallback,assets={}}) {
  if (version!==1) throw new TypeError('Unsupported localization version');
  const messages = dictionaries(locales,pluralEntry);
  const media = dictionaries(assets,relAsset);
  fallback = canonical(fallback);
  if (!own(messages,fallback)) throw new TypeError('Unknown fallback locale');
  if (Object.keys(media).some(tag=>!own(messages,tag))) throw new TypeError('Unknown localized asset language');
  const tags = Object.keys(messages).sort();
  function chain(requested) {
   const tag = canonical(requested);
   if (!tag || tag===pseudoLocale) return [fallback];
   const loc = new Intl.Locale(tag);
   const script = loc.maximize().script;
   const scriptParent = script ? loc.language+'-'+script : loc.language;
   const baseLanguageMatches = new Intl.Locale(loc.language).maximize().script===script;
   const regional = tags.filter(k=>{
    const candidate = new Intl.Locale(k);
    return candidate.language===loc.language && candidate.maximize().script===script;
   });
   return [...new Set([tag,loc.baseName,scriptParent,...(baseLanguageMatches?[loc.language]:[]),
      ...(regional.includes(fallback)?[fallback]:[]),...regional,fallback])]
    .filter(x=>own(messages,x));
  }
  function select(requested) {
   return canonical(requested)===pseudoLocale ? pseudoLocale : chain(requested)[0];
  }
  function lookup(dict,requested,id) {
   for (const locale of chain(requested)) if (own(dict,locale)&&own(dict[locale],id))
    return {locale,value:dict[locale][id]};
   return null;
  }
  function formatLocale(requested) {
   const tag=canonical(requested);
   return !tag || tag===pseudoLocale ? fallback : tag;
  }
  const number = (requested,value,options) => new Intl.NumberFormat(formatLocale(requested),options).format(value);
  const date = (requested,value,options) => new Intl.DateTimeFormat(formatLocale(requested),{timeZone:'UTC',...options}).format(value);
  const currency = (requested,value,code) => number(requested,value,{style:'currency',currency:code});
  const direction = requested => {
   const loc=new Intl.Locale(formatLocale(requested));
   const info=loc.getTextInfo?.() ?? loc.textInfo;
   if (info) return info.direction;
   return /^(Arab|Hebr|Thaa|Nkoo|Adlm|Rohg|Syrc|Samr|Mand|Mend)$/.test(loc.maximize().script) ? 'rtl' : 'ltr';
  };
  function valueText(requested,value) {
   if (!record(value)||!own(value,'type')) return String(value);
   if (value.type==='number') return number(requested,value.value,value.options);
   if (value.type==='date') return date(requested,value.value,value.options);
   if (value.type==='currency') return currency(requested,value.value,value.currency);
   throw new TypeError('Unknown localization argument type');
  }
  function resolve(requested,id,vars={}) {
   const found = lookup(messages,requested,id);
   if (!found) return {text:String(id),locale:null,missing:true,missingArguments:[]};
   const pseudo=canonical(requested)===pseudoLocale, missingArguments=new Set();
   let format=found.value;
   if (typeof format!=='string') {
    const count=own(vars,'count')?vars.count:undefined;
    const valid=typeof count==='number'&&Number.isFinite(count);
    if (!valid) missingArguments.add('count');
    const category=valid?new Intl.PluralRules(found.locale).select(count):'other';
    format=own(format,category)?format[category]:format.other;
   }
   let offset=0, rendered='';
   for (const match of format.matchAll(markers)) {
    const literal=format.slice(offset,match.index), key=match[1];
    rendered+=pseudo?pseudotext(literal):literal;
    if (!own(vars,key)) {missingArguments.add(key);rendered+=match[0];}
    else if (key==='count'&&typeof found.value!=='string'&&typeof vars.count==='number'&&Number.isFinite(vars.count))
     rendered+=number(requested,vars.count);
    else rendered+=valueText(requested,vars[key]);
    offset=match.index+match[0].length;
   }
   const tail=format.slice(offset);
   rendered+=pseudo?pseudotext(tail):tail;
   return {text:pseudo?'［'+rendered+'］':rendered,locale:found.locale,missing:false,missingArguments:[...missingArguments]};
  }
  function audit(requested) {
   const locale=select(requested);
   const dict=messages[locale===pseudoLocale?fallback:locale];
   const base=messages[fallback];
   const placeholderSet = value=>[...new Set(
    (typeof value==='string'?[value]:Object.values(value)).flatMap(
     form=>Array.from(form.matchAll(markers), match=>match[1])))].sort();
   return {
    locale,missing:Object.keys(base).filter(id=>!own(dict,id)).sort(),
    extra:Object.keys(dict).filter(id=>!own(base,id)).sort(),
    placeholderMismatch:Object.keys(base).filter(id=>own(dict,id)&&
      JSON.stringify(placeholderSet(base[id]))!==JSON.stringify(placeholderSet(dict[id]))).sort()
   };
  }
  function exportJSON() {
   const sortKeys = dict=>Object.fromEntries(Object.keys(dict).sort().map(k=>[k,dict[k]]));
   const sorted = (dict,plural)=>Object.fromEntries(Object.keys(dict).sort().map(tag=>[
    tag, Object.fromEntries(Object.keys(dict[tag]).sort().map(k=>[
     k, plural&&typeof dict[tag][k]!=='string'?sortKeys(dict[tag][k]):dict[tag][k]
    ]))
   ]));
   return JSON.stringify({version,fallback,locales:sorted(messages,true),assets:sorted(media,false)},null,2)+'\n';
  }
  return Object.freeze({select,resolve,text:(locale,id,vars)=>resolve(locale,id,vars).text,
   asset:(locale,id)=>lookup(media,locale,id)?.value ?? null,direction,number,date,currency,audit,exportJSON});
 }
 function importCatalog(json) {
  if (typeof json!=='string') throw new TypeError('Expected a localization JSON string');
  const doc=JSON.parse(json);
  if (!record(doc) || doc.version!==1) throw new TypeError('Unsupported localization version');
  return catalog(doc);
 }
 function textOverflow(element) {
  if (!element?.getClientRects || !element.isConnected || !element.getClientRects().length) return null;
  const horizontal = Math.max(0,element.scrollWidth-element.clientWidth);
  const vertical = Math.max(0,element.scrollHeight-element.clientHeight);
  const style=element.ownerDocument.defaultView.getComputedStyle(element);
  return {clipped:(horizontal>0&&/^(hidden|clip)$/.test(style.overflowX))||
   (vertical>0&&/^(hidden|clip)$/.test(style.overflowY)),horizontal,vertical};
 }
 const api = Object.freeze({saves,actions,connectInput,catalog,importCatalog,textOverflow});
 if (typeof module === 'object' && module.exports) module.exports = api;
 else root.OficinaGameSystems = api;
})(globalThis);
