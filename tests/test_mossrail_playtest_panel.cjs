'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const os=require('node:os');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const ROOT=path.resolve(__dirname,'../tools/portable_runtime');

async function main(){
  const folder=await fs.mkdtemp(path.join(os.tmpdir(),'mossrail-playtest-panel-'));
  let browser;
  try{
    const sources=await Promise.all(['player.html','playtest-session.js','playtest-panel.js']
      .map(name=>fs.readFile(path.join(ROOT,name),'utf8')));
    const [template,collector,panel]=sources;
    const boot=`
globalThis.session=MossrailPlaytestSession.create();globalThis.reportRequests=0;globalThis.armCalls=0;
globalThis.ui=MossrailPlaytestPanel.mount({...session,report(){++globalThis.reportRequests;return session.report();}},
  ()=>['A','B','A'][globalThis.armCalls++]);
`;
    const file=path.join(folder,'local.html');
    await fs.writeFile(file,template.replace(/@OF_TITLE@/g,'Teste local').replace('@OF_WASM@','')
      .replace('@OF_JS@',()=>[collector,panel,boot].join('\n')).replace('@OF_SEED@','1'));
    browser=await chromium.launch({
      executablePath:process.env.CHROMIUM||'/tmp/mossrail-select-chromium', headless:true,args:['--no-sandbox']
    });
    const context=await browser.newContext({offline:true,acceptDownloads:true,viewport:{width:390,height:740},
                                            isMobile:true,hasTouch:true,deviceScaleFactor:1});
    const page=await context.newPage(),network=[],errors=[];
    page.setDefaultTimeout(8000);
    page.on('request',r=>{if(/^https?:/.test(r.url())) network.push(r.url());});
    page.on('pageerror',e=>errors.push(String(e)));
    await page.goto(pathToFileURL(file).href);
    const button=id=>page.locator('#mossrail-playtest-'+id);
    const region=page.getByRole('region',{name:'Playtest opcional'});
    const observe=(frame,goal=false)=>page.evaluate(({frame,goal})=>{
      const result=session.observeFrame({frame,goal,entities:[{id:'player',pivot:[64+64*frame,88]}],
        events:[{type:goal?'goal':'step',private:'not-exportable'}]});
      ui.render();
      return result;
    },{frame,goal});
    assert.match(await region.innerText(),/Nada é coletado antes de você começar/);
    assert.equal(await button('download').isDisabled(),true);
    assert.equal(await button('withdraw').isDisabled(),true);
    assert.equal(await observe(0),false);
    assert.deepEqual(await page.evaluate(()=>[armCalls,reportRequests]),[0,0]);
    assert.equal(await region.locator('textarea,input').count(),0);

    await button('start').focus();
    await page.keyboard.press('Enter');
    assert.equal(await page.evaluate(()=>document.activeElement.id),'mossrail-playtest-stop');
    assert.match(await button('hint').innerText(),/Orientação A/);
    await observe(1);
    await button('stop').click();
    assert.match(await button('status').innerText(),/encerrado manualmente/);
    assert.equal(await page.evaluate(()=>session.inspect().outcome),'stopped');
    assert.equal(await page.evaluate(()=>reportRequests),0);
    assert.equal(await button('feedback').isDisabled(),true);
    await page.getByLabel('Avaliação opcional (1 a 5)').selectOption('4');
    await button('feedback').click();
    const [download]=await Promise.all([page.waitForEvent('download'),button('download').click()]);
    assert.equal(download.suggestedFilename(),'mossrail-playtest.json');
    const body=await fs.readFile(await download.path(),'utf8');
    const report=JSON.parse(body);
    assert.deepEqual([report.arm,report.outcome,report.ticks,report.feedback],['A','stopped',1,4]);
    assert.equal(report.schema,'mossrail.playtest-session/v1');
    assert.equal(report.events.step,1);
    assert.ok(!body.includes('not-exportable'));
    assert.equal(await page.evaluate(()=>reportRequests),1);
    await button('withdraw').click();
    assert.equal(await button('download').isDisabled(),true);
    assert.equal(await button('hint').isHidden(),true);
    assert.deepEqual(await page.evaluate(()=>session.inspect()),{
      state:'idle',arm:null,outcome:null,ticks:0,feedback:null
    });

    await button('start').click();
    assert.match(await button('hint').innerText(),/Orientação B.*setas/);
    await observe(0);
    await button('abandon').click();
    assert.match(await button('status').innerText(),/Abandono registrado/);
    assert.equal(await page.evaluate(()=>session.inspect().outcome),'abandoned');
    await button('withdraw').click();
    await button('start').click();
    await observe(0,true);
    assert.match(await button('status').innerText(),/concluído pelo objetivo/);
    assert.equal(await button('download').isEnabled(),true);
    assert.equal(await page.evaluate(()=>localStorage.length),0);
    assert.deepEqual(network,[]);
    assert.deepEqual(errors,[]);
    console.log('Playtest panel: offline touch-width Chromium, explicit consent, both hints, keyboard focus, stop/abandon/goal, numeric feedback, actual Blob download and withdrawal.');
  }finally{
    if(browser) await browser.close();
    await fs.rm(folder,{recursive:true,force:true});
  }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
