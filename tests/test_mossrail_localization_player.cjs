'use strict';
const assert=require('node:assert/strict');
const cp=require('node:child_process');
const fs=require('node:fs');
const path=require('node:path');
const os=require('node:os');
const crypto=require('node:crypto');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');

const root=path.resolve(__dirname,'..');
const base=path.resolve(process.argv[2]||path.join(root,'../runtime06-web'));
const catalog=path.join(root,'fixtures/localization-portable/catalog.json');
const art=path.join(root,'docs/evidence/scene-visual-clareira.png');
const audio=path.join(root,'fixtures/workshop/bank-loop.wav');
const temp=fs.mkdtempSync(path.join(os.tmpdir(),'mossrail-localization-browser-'));
const sha=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const sources=[catalog,art,audio,path.join(base,'index.html'),path.join(base,'IDENTIDADE.json')];

function run(exe,args){
  const proc=cp.spawnSync(exe,args,{cwd:root,encoding:'utf8',timeout:30000});
  assert.equal(proc.status,0,proc.stdout+proc.stderr+String(proc.error||''));
  return proc.stdout;
}

(async()=>{
 const pins=sources.map(sha);
 fs.copyFileSync(art,path.join(temp,'clareira.png'));
 fs.copyFileSync(art,path.join(temp,'clareira-ja.png'));
 fs.copyFileSync(audio,path.join(temp,'bank-loop.wav'));
 // Encode a technical decode sample from existing art; no generated artwork.
 run('ffmpeg',['-hide_banner','-loglevel','error','-loop','1','-framerate','4','-i',art,
                '-c:v','libvpx','-pix_fmt','yuv420p','-threads','1','-t','1',
                '-an',path.join(temp,'clareira.webm')]);
 const file=path.join(temp,'ronda.html');
 const packageResult=JSON.parse(run('python3',['tools/portable_runtime/package_localization.py',base,
   '--catalog',catalog,'--media-root',temp,'--out',file]));
 assert.equal(packageResult.media_count,4);
 assert.equal(packageResult.index_sha256,sha(file));
 assert.equal(packageResult.catalog_sha256,sha(catalog));
 assert.equal(packageResult.wasm_sha256,JSON.parse(fs.readFileSync(path.join(base,'IDENTIDADE.json'))).wasm_sha256);
 assert.equal(packageResult.media['clareira.png'],sha(art));
 assert.equal(packageResult.media['bank-loop.wav'],sha(audio));
 assert.equal(packageResult.media['clareira.webm'],sha(path.join(temp,'clareira.webm')));

 const browser=await chromium.launch({executablePath:process.env.CHROMIUM||'/tmp/mossrail-select-chromium',
                                      args:['--no-sandbox'],timeout:25000});
 try{
  const page=await browser.newPage({offline:true,isMobile:true,hasTouch:true,viewport:{width:390,height:760}});
  page.setDefaultTimeout(12000);
  const requests=[], errors=[];
  page.on('request',r=>{if(/^https?:/i.test(r.url()))requests.push(r.url());});
  page.on('pageerror',e=>errors.push(String(e)));
  await page.goto(pathToFileURL(file).href,{timeout:25000});
  await page.waitForFunction(()=>globalThis.OficinaPortable&&globalThis.MossrailLocalizedRuntime);
  const picker=page.locator('#mossrail-localization-select');
  assert.deepEqual(await picker.locator('option').evaluateAll(os=>os.map(o=>o.value).sort()),
                   ['ar','en','en-XA','ja','pt-BR']);
  assert.equal(await picker.inputValue(),'pt-BR');
  const demo=key=>page.locator('#mossrail-localization-'+key);
  assert.equal(await demo('plural').innerText(),'2 itens');
  assert.equal(await demo('number').innerText(),'Número: 1.234,56');
  const media=page.locator('#mossrail-localized-media');
  await page.waitForFunction(()=>{
    const host=document.querySelector('#mossrail-localized-media');
    return host.querySelector('img')?.naturalWidth>0&&host.querySelector('audio')?.readyState>=1&&
           host.querySelector('video')?.readyState>=1;
  });
  await media.locator('audio,video').evaluateAll(els=>els.forEach(el=>{el.preload='auto';el.load();}));
  await page.waitForFunction(()=>Array.from(document.querySelectorAll('#mossrail-localized-media audio,#mossrail-localized-media video'))
    .every(el=>el.readyState>=2));
  assert.deepEqual(await media.evaluate(el=>Array.from(el.querySelectorAll('img,audio,video')).map(n=>[
    n.tagName,n.src.split(';base64,')[0],n.tagName==='IMG'?[n.naturalWidth,n.naturalHeight]:
     [n.duration,n.autoplay,n.paused,n.currentTime,n.controls,...(n.tagName==='VIDEO'?[n.videoWidth,n.videoHeight]:[])]
  ])),[['IMG','data:image/png',[480,270]],['AUDIO','data:audio/wav',[1,false,true,0,true]],
       ['VIDEO','data:video/webm',[1,false,true,0,true,480,270]]]);
  assert.equal(await page.evaluate(()=>MossrailLocalizedRuntime.inspect().media.every(m=>m.status==='ready')),true);

  await page.keyboard.down('ArrowRight');
  await page.waitForFunction(()=>OficinaPortable.state().entities.find(e=>e.id==='player').pivot[0]>86);
  await page.keyboard.up('ArrowRight');
  const before=await page.evaluate(()=>[OficinaPortable.frame(),OficinaPortable.state().entities[0].pivot[0]]);
  await picker.selectOption('en');
  const after=await page.evaluate(()=>[OficinaPortable.frame(),OficinaPortable.state().entities[0].pivot[0]]);
  assert.ok(after[0]>=before[0]&&after[1]>=before[1]&&after[1]>86);
  assert.equal(await page.getByRole('button',{name:'Restart',exact:true}).count(),1);
  assert.equal(await page.locator('#status').textContent(),'Engine ready');
  assert.equal(await demo('plural').innerText(),'2 items');
  const en=await page.evaluate(()=>MossrailLocalizedRuntime.inspect());
  assert.ok(en.fallbacks.some(row=>row.key==='ui.help'&&row.locale==='pt-BR'));
  assert.equal(en.media.find(row=>row.kind==='video').path,'clareira.webm');
  assert.ok((await demo('date').innerText()).includes('December'));
  assert.match(await demo('currency').innerText(),/1,234\.56/);

  const cdp=await page.context().newCDPSession(page);
  await cdp.send('DOM.enable');
  await cdp.send('CSS.enable');
  const {root:doc}=await cdp.send('DOM.getDocument');
  const {nodeId}=await cdp.send('DOM.querySelector',{nodeId:doc.nodeId,selector:'#mossrail-localization-plural'});
  const platformFonts=async expected=>{
   await page.evaluate(()=>document.fonts.ready.then(()=>true));
   const {fonts}=await cdp.send('CSS.getPlatformFontsForNode',{nodeId});
   assert.ok(fonts.some(f=>f.glyphCount>0&&!f.isCustomFont&&expected.test(f.familyName)), JSON.stringify(fonts));
   return fonts.filter(f=>f.glyphCount>0).map(f=>[f.familyName,f.glyphCount]);
  };
  await picker.selectOption('ar');
  assert.deepEqual(await page.evaluate(()=>[
    document.documentElement.lang,document.documentElement.dir,
    getComputedStyle(document.querySelector('#mossrail-localization-plural')).direction,
    getComputedStyle(document.querySelector('.cross')).direction,
    document.documentElement.scrollWidth===innerWidth
  ]),['ar','rtl','rtl','ltr',true]);
  assert.match(await demo('plural').innerText(),/عنصران/);
  const arFonts=await platformFonts(/Arabic/i);
  assert.equal(await page.getByRole('button',{name:'يمين',exact:true}).count(),1);

  await picker.selectOption('ja');
  assert.equal(await page.locator('html').getAttribute('lang'),'ja');
  assert.match(await demo('plural').innerText(),/2 個/);
  const jaFonts=await platformFonts(/CJK|Gothic|Meiryo|Hiragino/i);
  await page.waitForFunction(()=>MossrailLocalizedRuntime.inspect().media
   .some(m=>m.kind==='image'&&m.path==='clareira-ja.png'&&m.status==='ready'));
  assert.ok((await demo('date').innerText()).includes('12月'));
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth===innerWidth));

  await picker.selectOption('en-XA');
  assert.equal(await page.locator('html').getAttribute('lang'),'en-XA');
  assert.match(await demo('number').innerText(),/^［.+1\.234,56.*］$/);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth===innerWidth));
  assert.equal(await page.evaluate(()=>MossrailLocalizedRuntime.inspect().clipping.some(c=>c.clipped)),false);
  const clipping=await demo('plural').evaluate(node=>{
   Object.assign(node.style,{width:'9px',whiteSpace:'nowrap',overflow:'hidden',display:'block'});
   return MossrailLocalizedRuntime.inspect().clipping;
  });
  assert.ok(clipping.some(row=>row.key==='demo.plural'&&row.clipped&&row.horizontal>0));
  assert.deepEqual(errors,[]);
  assert.deepEqual(requests,[]);
  assert.deepEqual(sources.map(sha),pins);
  const receipt=process.env.MOSSRAIL_LOCALIZATION_PACK_REPORT;
  if(receipt) fs.writeFileSync(receipt,JSON.stringify(packageResult,null,2)+'\n',{flag:'wx',mode:0o600});
  console.log(JSON.stringify({arFonts,jaFonts}));
  console.log('OK offline Chromium: five locale modes, native game continuity, Arabic RTL/LTR controls, Intl plural/value/date/currency, fallback/pseudo/clipping, decoded PNG/PCM/WebM without autoplay, no source writes or network.');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>fs.rmSync(temp,{recursive:true,force:true}));
