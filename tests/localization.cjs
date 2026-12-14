const assert=require('node:assert/strict');
const {catalog,importCatalog}=require('../tools/game-systems-web-runtime');
const source={fallback:'PT-br',locales:{
 'PT-br':{welcome:'Olá {name}',result:'Em {when}: {total} ({n} itens)',fallback:'Idioma-base',
  plural:{one:'{count} semente',other:'{count} sementes'}},
 'ar':{plural:{zero:'صفر',one:'واحد',two:'اثنان',few:'{count} قليل',many:'{count} كثير',other:'{count} آخر'}},
 zh:{welcome:'普通 {name}'},'zh-Hans':{welcome:'简体 {name}'},'zh-Hant':{welcome:'繁體 {name}'},
 ja:{welcome:'こんにちは {name}'},en:{welcome:'Hello {other}',extra:'Extra'}
},assets:{'PT-br':{intro:'audio/pt/intro.ogg',cover:'art/pt/capa.png',video:'cinema/pt/intro.webm'},ja:{cover:'art/ja/カバー.png'}}};
const c=catalog(source);
assert.equal(c.select('zh-TW'),'zh-Hant');
assert.equal(c.select('zh'),'zh');
assert.equal(c.select('zh-SG'),'zh-Hans');
assert.equal(c.select('zh-Hant-HK-u-nu-hanidec'),'zh-Hant');
assert.equal(c.select('en-gb'),'en');
assert.equal(c.select('pt-PT'),'pt-BR');
assert.equal(c.select('invalid_!'),'pt-BR');
assert.equal(c.direction('ar'),'rtl');
assert.equal(c.direction('ja'),'ltr');
assert.equal(c.text('ja','welcome',{name:'空🗺️'}),'こんにちは 空🗺️');
assert.equal(c.text('en','fallback'),'Idioma-base');
assert.equal(c.resolve('en','fallback').locale,'pt-BR');
assert.deepEqual(c.resolve('ja','missing'),{text:'missing',locale:null,missing:true,missingArguments:[]});
assert.deepEqual(c.resolve('ja','welcome').missingArguments,['name']);
assert.deepEqual(c.resolve('ar','plural',{count:Symbol()}).missingArguments,['count']);
assert.deepEqual([0,1,2,3,11,100].map(count=>c.text('ar-EG-u-nu-arab','plural',{count})),
 ['صفر','واحد','اثنان','٣ قليل','١١ كثير','١٠٠ آخر']);
assert.equal(c.text('ja','plural',{count:1}),'1 semente'); // select plural with the translation's locale.
const formatted=c.text('pt-BR','result',{when:{type:'date',value:Date.UTC(2026,11,12)},total:{type:'currency',value:2.5,currency:'BRL'},n:{type:'number',value:1000}});
assert.match(formatted,/12\/12\/2026.*R\$\s2,50.*1\.000/);
assert.equal(c.date('en-GB',new Date('2026-12-12T00:00:00Z')),'12/12/2026');
assert.equal(c.number('ar-EG',5),'٥');
assert.equal(c.asset('ja-JP','cover'),'art/ja/カバー.png');
assert.equal(c.asset('ar','intro'),'audio/pt/intro.ogg');
assert.equal(c.asset('ar','video'),'cinema/pt/intro.webm');
assert.equal(c.asset('pt','unknown'),null);
assert.equal(c.text('en-XA','welcome',{name:'Edu {keep}'}),'［ÔÔláá Edu {keep}］');
assert.equal(c.text('en-XA','welcome'),'［ÔÔláá {name}］');
assert.deepEqual(c.audit('en'),{locale:'en',missing:['fallback','plural','result'],extra:['extra'],placeholderMismatch:['welcome']});
assert.equal(importCatalog(c.exportJSON()).exportJSON(),c.exportJSON());
source.locales['PT-br'].welcome='mutated';
assert.equal(c.text('pt-BR','welcome',{name:'X'}),'Olá X');
for(const cover of ['/public.png','//domain/img','../a','a/../b','a/%2e%2e/b','https://host','a\\b','a?b','a#b','a/ b','a\u0000b']) {
 assert.throws(()=>catalog({fallback:'en',locales:{en:{}},assets:{en:{cover}}}),/relative/);
}
assert.throws(()=>catalog({fallback:'en',locales:{en:{},EN:{}}}),/duplicated/);
assert.throws(()=>catalog({fallback:'en-XA',locales:{'en-XA':{}}}),/reserved/);
assert.throws(()=>catalog({fallback:'en',locales:{en:{bad:{one:'Oops'}}}}),/plural/);
assert.throws(()=>importCatalog('{"version":2}'),/version/);
const odd=importCatalog('{"version":1,"fallback":"en","locales":{"en":{"__proto__":"kept","constructor":"also kept"}}}');
assert.equal(odd.text('en','__proto__'),'kept');
assert.equal(importCatalog(odd.exportJSON()).text('en','constructor'),'also kept');
console.log('OK localization: script and message fallback, Arabic plural, Unicode, formatters, pseudo, assets, JSON/coverage');
