'use strict';
const assert=require('node:assert/strict');
const cp=require('node:child_process');
const crypto=require('node:crypto');
const fs=require('node:fs/promises');
const os=require('node:os');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const ROOT=path.resolve(__dirname,'..');
const RUNTIME=path.join(ROOT,'tools','portable_runtime');
const ENGINE=process.env.MOSSRAIL_ENGINE||path.join(ROOT,'build/engine');

async function main(){
  const tmp=await fs.mkdtemp(path.join(os.tmpdir(),'mossrail-narrative-view-'));
  let browser;
  try{
    const demo=path.join(ROOT,'demos/portable/ronda-neon');
    const native=path.join(tmp,'capture');
    cp.execFileSync(ENGINE,['--project',demo,'--input',path.join(demo,'input.json'),
      '--frames','200','--out',native,'--headless','1'],{timeout:20000,stdio:'pipe'});
    const frames=JSON.parse(await fs.readFile(path.join(native,'telemetry.json'),'utf8')).frames;
    assert.ok(frames[19].events.some(e=>e.type==='interact'&&e.actor==='keeper'));
    const profile=JSON.parse(await fs.readFile(path.join(ROOT,'fixtures/narrative-portable/ronda.json'),'utf8'));
    profile.catalog.locales.en['dialogue.brief']+=' <b>Texto literal</b>';
    const assets={};
    if(process.env.MOSSRAIL_NARRATIVE_VOICE){
      const waveform=await fs.readFile(process.env.MOSSRAIL_NARRATIVE_VOICE);
      assets['keeper-voice.wav']={mime:'audio/wav',data:waveform.toString('base64'),
        sha256:crypto.createHash('sha256').update(waveform).digest('hex')};
    }
    const template=await fs.readFile(path.join(RUNTIME,'player.html'),'utf8');
    const modules=await Promise.all([
      path.join(ROOT,'tools/quest-web-runtime.js'),path.join(ROOT,'tools/game-systems-web-runtime.js'),
      ...['narrative-session.js','localization-media.js','narrative-view.js'].map(name=>path.join(RUNTIME,name))
    ].map(file=>fs.readFile(file,'utf8')));
    const boot=`
const profile=${JSON.stringify(profile)};
globalThis.session=MossrailNarrativeSession.create(profile);
const catalog=OficinaGameSystems.importCatalog(JSON.stringify(profile.catalog));
const host=document.createElement('div');host.id='mossrail-narrative-media';
const adapter=MossrailLocalizedMedia.create(host,${JSON.stringify(assets)});
globalThis.mediaCalls=[];
globalThis.ui=MossrailNarrativeView.mount(session,catalog,{...adapter,set(kind,value){
 mediaCalls.push([kind,value]);return adapter.set(kind,value);
}},profile.initial_locale);
globalThis.frames=${JSON.stringify(frames)};
globalThis.playTo=target=>{
 while(session.inspect().frame<target){
   if(!session.observeFrame(frames[session.inspect().frame+1])) throw Error('Native telemetry rejected');
   ui.render();
 }
};
`;
    const stage=path.join(tmp,'player.html');
    await fs.writeFile(stage,template.replace(/@OF_TITLE@/g,'Narrativa local').replace('@OF_WASM@','')
      .replace('@OF_JS@',()=>[...modules,boot].join('\n')).replace('@OF_SEED@','1'));
    browser=await chromium.launch({executablePath:process.env.CHROMIUM||'/tmp/mossrail-select-chromium',
      headless:true,args:['--no-sandbox']});
    const context=await browser.newContext({offline:true,isMobile:true,hasTouch:true,
      deviceScaleFactor:1,viewport:{width:390,height:780}});
    const page=await context.newPage(), network=[], errors=[];
    page.setDefaultTimeout(8000);
    page.on('request',r=>{if(/^https?:/.test(r.url()))network.push(r.url());});
    page.on('pageerror',e=>errors.push(String(e)));
    await page.goto(pathToFileURL(stage).href);
    const by=id=>page.locator('#mossrail-narrative-'+id);
    const start=name=>page.locator('[data-quest="'+name+'"]');
    assert.match(await by('journal').innerText(),/Ronda do Portão/);
    assert.equal(await by('dialogue').isHidden(),true);
    assert.equal(await start('patrol').isHidden(),true);
    await page.evaluate(()=>playTo(19));
    assert.equal(await by('dialogue').isHidden(),false);
    assert.match(await by('subtitle').innerText(),/Siga as luzes/);
    assert.equal(await page.locator('#mossrail-narrative-media audio').count(),0);
    await page.getByLabel('Idioma da narrativa').selectOption('en');
    assert.match(await by('journal').innerText(),/Gate Patrol/);
    assert.match(await by('dialogue-text').innerText(),/<b>Texto literal<\/b>/);
    assert.equal(await by('dialogue-text').locator('b').count(),0);
    const voice=page.locator('#mossrail-narrative-media audio');
    if(assets['keeper-voice.wav']){
      assert.equal(await voice.count(),1);
      await page.waitForFunction(()=>document.querySelector('#mossrail-narrative-media audio').readyState>=1);
      assert.deepEqual(await voice.evaluate(n=>[n.controls,n.autoplay,n.paused]),[true,false,true]);
    } else assert.equal(await voice.count(),0);
    const follow=page.locator('[data-choice="follow-lights"]');
    await follow.focus();
    const count=await page.evaluate(()=>mediaCalls.length);
    await page.evaluate(()=>playTo(21));
    assert.equal(await page.evaluate(()=>mediaCalls.length),count);
    assert.equal(await follow.evaluate(n=>n===document.activeElement),true);
    await page.keyboard.press('Enter');
    assert.deepEqual(await page.evaluate(()=>[session.inspect().state.variables.follow,
      session.inspect().state.variables.trust]),[true,2]);
    assert.equal(await by('close').evaluate(n=>n===document.activeElement),true);
    assert.equal(await voice.count(),0);
    await start('watch').click();
    assert.equal(await page.locator('[data-journal-quest="watch"]').getAttribute('data-status'),'active');
    await by('close').click();
    assert.equal(await by('dialogue').isHidden(),true);
    await page.evaluate(()=>playTo(199));
    assert.equal(await page.locator('[data-journal-quest="patrol"]').getAttribute('data-status'),'complete');
    assert.ok((await by('codex').locator('[data-codex="codex.exit"]').innerText()).length>0);
    await start('archive').click();
    assert.equal(await page.locator('[data-journal-quest="archive"]').getAttribute('data-status'),'complete');
    assert.ok((await by('codex').locator('[data-codex="codex.archive"]').innerText()).length>0);
    assert.deepEqual(network,[]);assert.deepEqual(errors,[]);
    console.log('Narrative view: actual native replay in offline Chromium; stable focus and local audio, selectable language, literal text, branching, optional journal and codex.');
  }finally{
    if(browser)await browser.close();
    await fs.rm(tmp,{recursive:true,force:true});
  }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
