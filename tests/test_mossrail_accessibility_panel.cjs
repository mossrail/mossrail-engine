'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const os=require('node:os');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const runtime=path.resolve(__dirname,'../tools/portable_runtime');

async function main(){
  const dir=await fs.mkdtemp(path.join(os.tmpdir(),'mossrail-a11y-panel-'));
  let browser;
  try{
    const sources=await Promise.all(['player.html','accessibility-prefs.js','accessibility-panel.js',
                                     'accessibility-captions.js','accessibility-boot.js']
      .map(name=>fs.readFile(path.join(runtime,name),'utf8')));
    // Use the real player markup and installed scripts, omitting the WASM
    // bootstrap so this test isolates focus, preferences and CSS behavior.
    const [html,...modules]=sources;
    const standalone=html.replace(/@OF_TITLE@/g,'Teste de acessibilidade').replace('@OF_SEED@','1')
      .replace('@OF_WASM@','').replace('@OF_JS@',()=>modules.join('\n'));
    const file=path.join(dir,'player.html');
    await fs.writeFile(file,standalone);
    browser=await chromium.launch({
      executablePath:process.env.CHROMIUM||'/tmp/mossrail-select-chromium',
      headless:true,args:['--no-sandbox']
    });
    const context=await browser.newContext({viewport:{width:340,height:720},offline:true,
                                            hasTouch:true,isMobile:true,deviceScaleFactor:1});
    const page=await context.newPage(), network=[], errors=[];
    page.setDefaultTimeout(7000);
    page.on('request',request=>{if(/^https?:/.test(request.url())) network.push(request.url());});
    page.on('pageerror',error=>errors.push(String(error)));
    const local=pathToFileURL(file).href;
    await page.goto(local);
    const panel=page.locator('#mossrail-a11y-settings');
    const summary=panel.locator('summary');
    const read=()=>page.evaluate(()=>globalThis.MossrailA11yAdapter.prefs.get());
    assert.equal(await summary.innerText(),'Acessibilidade');
    assert.equal(await panel.evaluate(node=>node.open),false);
    await summary.focus();
    await page.keyboard.press('Enter');
    assert.equal(await panel.evaluate(node=>node.open),true);
    await page.keyboard.press('Tab');
    assert.equal(await page.evaluate(()=>document.activeElement.id),'mossrail-a11y-text_pct');
    assert.equal(await page.evaluate(()=>getComputedStyle(document.activeElement).outlineStyle),'solid');

    const actualReset=page.locator('#reset');
    const oldFont=await actualReset.evaluate(node=>parseFloat(getComputedStyle(node).fontSize));
    await page.getByLabel('Tamanho do texto').selectOption('150');
    const newFont=await actualReset.evaluate(node=>parseFloat(getComputedStyle(node).fontSize));
    assert.equal(newFont/oldFont,1.5);
    await page.getByLabel('Contraste',{exact:true}).selectOption('high');
    assert.deepEqual(await actualReset.evaluate(node=>{
      const css=getComputedStyle(node);return [css.color,css.backgroundColor];
    }),['rgb(255, 255, 255)','rgb(0, 0, 0)']);
    await page.getByLabel('Ajuste de cores').selectOption('tritanopia');
    assert.match(await page.locator('#screen').evaluate(node=>getComputedStyle(node).filter),/tritanopia/);

    await page.getByLabel('Reduzir movimento visual').check();
    await page.getByLabel('Limitar flashes').check();
    await page.getByLabel('Vista estável').check();
    await page.getByLabel('Mostrar legendas').check();
    await page.getByLabel('Alternar em vez de segurar').check();
    await page.getByLabel('Velocidade do jogo').selectOption('75');
    const prefs=await read();
    assert.deepEqual([prefs.reduced_motion,prefs.limit_flashes,prefs.stable_view,prefs.captions,
                      prefs.toggle_hold,prefs.speed_pct],[true,true,true,true,true,75]);
    assert.equal(await page.locator('#mossrail-a11y-captions').count(),1);
    assert.equal(await page.locator('#mossrail-a11y-captions').evaluate(node=>node.hidden),false);
    assert.equal(await panel.evaluate(node=>node.scrollWidth <= node.clientWidth+1),true);

    await page.evaluate(()=>{
      globalThis.gameKeys=0;
      window.addEventListener('keydown',()=>{++globalThis.gameKeys;});
    });
    await page.getByLabel('Ação a configurar').selectOption('16');
    const bind=page.getByRole('button',{name:'Definir tecla',exact:true});
    await bind.click();
    await page.keyboard.press('KeyQ');
    assert.equal((await read()).remap.KeyQ,16);
    assert.equal((await read()).remap.Space,undefined);
    assert.equal(await page.evaluate(()=>globalThis.gameKeys),0);
    assert.match(await panel.getByRole('list',{name:'Teclas em uso'}).innerText(),/Pular: KeyQ/);
    await bind.click();
    await page.keyboard.press('Escape');
    assert.equal(await panel.evaluate(node=>node.open),true);
    await page.keyboard.press('Escape');
    assert.equal(await panel.evaluate(node=>node.open),false);
    assert.equal(await page.evaluate(()=>document.activeElement.id),'mossrail-a11y-summary');
    await page.reload();
    assert.equal((await read()).text_pct,150);
    assert.equal((await read()).remap.KeyQ,16);
    await summary.click();
    await page.evaluate(()=>{
      globalThis.gameResetClicks=0;
      document.getElementById('reset').addEventListener('click',()=>{++globalThis.gameResetClicks;});
    });
    await page.getByRole('button',{name:'Restaurar preferências de acessibilidade'}).click();
    const reset=await read();
    assert.equal(reset.text_pct,100);
    assert.equal(reset.remap.Space,16);
    assert.equal(reset.remap.KeyQ,undefined);
    assert.equal(await page.evaluate(()=>globalThis.gameResetClicks),0);
    assert.deepEqual(network,[]);
    assert.deepEqual(errors,[]);
    console.log('Accessibility panel: offline Chromium, touch viewport and keyboard focus, text/contrast/color, captions, remap, persistence and settings-only reset.');
  } finally {
    if(browser) await browser.close();
    await fs.rm(dir,{recursive:true,force:true});
  }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
