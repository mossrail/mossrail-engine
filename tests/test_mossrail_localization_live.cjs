'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const {chromium} = require('playwright');

const root=path.resolve(__dirname,'..');
const runtime=path.join(root,'tools/portable_runtime');
const PNG='iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';
const catalog={version:1,fallback:'pt-BR',locales:{
  'pt-BR':{'ui.language':'Idioma','ui.loading':'Preparando','ui.ready':'Pronto','ui.unavailable':'Indisponível',
    'ui.title':'Ronda Neon','ui.movement':'Movimento','ui.controls':'Comandos','ui.up':'Cima','ui.left':'Esquerda',
    'ui.down':'Baixo','ui.right':'Direita','ui.jump':'Pular','ui.use':'Usar','ui.sound':'Som','ui.sound_on':'Som ligado',
    'ui.no_audio':'Sem áudio','ui.reset':'Reiniciar','ui.help':'Controles locais.',
    'demo.plural':{one:'{count} luz',other:'{count} luzes'},'demo.number':'Número: {value}',
    'demo.date':'Data: {value}', 'demo.currency':'Preço: {value}'},
  ar:{'ui.language':'اللغة','ui.ready':'المحرك جاهز','ui.up':'أعلى','ui.sound_on':'الصوت يعمل',
    'demo.plural':{two:'{count} مصباحان',other:'{count} مصباح'},'demo.number':'العدد: {value}',
    'demo.date':'التاريخ: {value}', 'demo.currency':'القيمة: {value}'},
  ja:{'ui.language':'言語','ui.ready':'準備完了','ui.up':'上','ui.title':'<b>光</b>',
    'demo.plural':{other:'ライト {count}'},'demo.number':'数: {value}','demo.date':'日付: {value}',
    'demo.currency':'価格: {missing_label} {value}'}
},assets:{'pt-BR':{image:'media/pt.png'},ar:{image:'media/ar.png'},ja:{image:'media/ja.png'}}};
const media=Object.fromEntries(Object.values(catalog.assets).map(row=>[row.image,{
  mime:'image/png',data:PNG,sha256:crypto.createHash('sha256').update(Buffer.from(PNG,'base64')).digest('hex')}]));

(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM});
  try{
    const context=await browser.newContext({offline:true,viewport:{width:390,height:844},hasTouch:true,serviceWorkers:'block'});
    let requests=[];
    await context.route('**/*',route=>{requests.push(route.request().url());return route.abort();});
    const page=await context.newPage();
    const shell=fs.readFileSync(path.join(runtime,'player.html'),'utf8')
      .replace(/<script id="oficina-wasm"[^>]*>[^<]*<\/script>/,'').replace('<script>@OF_JS@</script>','')
      .replace('@OF_TITLE@','Ronda Neon');
    await page.setContent(shell);
    for(const file of [path.join(root,'tools/game-systems-web-runtime.js'),path.join(runtime,'localization-media.js'),
                       path.join(runtime,'localization-live.js')]){
      await page.addScriptTag({content:fs.readFileSync(file,'utf8')});
    }
    await page.evaluate(({catalog,media})=>{
      const adapter=MossrailLocalizedMedia.create(document,media);
      const resolved=OficinaGameSystems.importCatalog(JSON.stringify(catalog));
      globalThis.localization=MossrailLocalizedPlayer.mount(resolved,adapter);
      document.querySelector('#status').textContent='Motor pronto';
      document.querySelector('#sound').setAttribute('aria-pressed','true');
      document.querySelector('#sound').textContent='Som ligado';
    },{catalog,media});
    const selector=page.locator('#mossrail-localization-select');
    assert.equal(await selector.inputValue(),'pt-BR');
    assert.equal(await page.locator('#status').textContent(),'Pronto');

    await selector.selectOption('ar');
    const ar=await page.evaluate(()=>{
      const sample=localization.inspect();
      const elt=document.querySelector('#mossrail-localization-number');
      const format=new Intl.NumberFormat('ar').format(1234.56);
      const date=new Intl.DateTimeFormat('ar',{timeZone:'UTC',year:'numeric',month:'long',day:'numeric'})
        .format(Date.UTC(2026,11,13));
      const price=new Intl.NumberFormat('ar',{style:'currency',currency:'BRL'}).format(1234.56);
      return {sample,lang:document.documentElement.lang,dir:document.documentElement.dir,
        movement:getComputedStyle(document.querySelector('.cross')).direction,
        label:getComputedStyle(elt).direction,canvas:document.querySelector('#screen').width,format,date,price};
    });
    assert.deepEqual([ar.lang,ar.dir,ar.movement,ar.label,ar.canvas],['ar','rtl','ltr','rtl',320]);
    assert.equal(ar.sample.texts['ui.ready'],'المحرك جاهز');
    assert.equal(ar.sample.texts['ui.sound_on'],'الصوت يعمل');
    assert.match(ar.sample.texts['demo.plural'],/مصباحان/);
    assert.ok(ar.sample.texts['demo.number'].includes(ar.format));
    assert.ok(ar.sample.texts['demo.date'].includes(ar.date));
    assert.ok(ar.sample.texts['demo.currency'].includes(ar.price));
    assert.equal(ar.sample.media.find(x=>x.kind==='image').path,'media/ar.png');
    assert.equal(await page.getByRole('button',{name:'أعلى'}).textContent(),'↑');

    await selector.selectOption('ja');
    const ja=await page.evaluate(()=>{
      const node=document.querySelector('#mossrail-localization-currency');
      node.style.cssText='overflow:hidden;white-space:nowrap;width:12px';
      return {sample:localization.inspect(),title:document.querySelector('main header h1').textContent,
        titleChildren:document.querySelector('main header h1').childElementCount};
    });
    assert.equal(ja.sample.direction,'ltr');
    assert.equal(ja.title,'<b>光</b>');
    assert.equal(ja.titleChildren,0);
    assert.ok(ja.sample.clipping.some(x=>x.key==='demo.currency'&&x.clipped&&x.horizontal>0));
    assert.ok(ja.sample.missing.includes('ui.record_replay'));
    assert.deepEqual(ja.sample.missingArguments,[{key:'demo.currency',arguments:['missing_label']}]);
    assert.ok(ja.sample.fallbacks.some(x=>x.key==='ui.reset'&&x.locale==='pt-BR'));

    await selector.selectOption('en-XA');
    const pseudo=await page.evaluate(()=>localization.inspect());
    assert.equal(pseudo.locale,'en-XA');
    assert.match(pseudo.texts['demo.plural'],/^［2 .*］$/u);
    assert.deepEqual(requests,[]);
    console.log('Live localization: portable shell, real catalog/media, RTL text/LTR movement, fallback, pseudo, actual clipping, offline.');
  }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
