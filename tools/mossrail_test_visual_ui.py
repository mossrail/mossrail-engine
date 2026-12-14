"""One offline Chromium scenario on an existing pinned Mossrail WASM build."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from mossrail_document import Fault, Workspace, decode

SCHEMA="mossrail.test-visual-ui/v1"
BASE=Path("build-arch75/ronda-neon")
CATALOG=Path("fixtures/localization-portable/catalog.json")

# Fixed QA program, never imports instructions or scripts from the data catalog.
# All HTML opened here is produced by the two installed Mossrail packagers.
_BROWSER=r"""
const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const [localized,accessible,executablePath]=process.argv.slice(1);
const result=(data)=>process.stdout.write(JSON.stringify(data)+'\n');
let playwright;
try { playwright=require('playwright'); }
catch { result({status:'blocked',reason:'playwright-unavailable'}); }
if (playwright) (async()=>{
  let browser;
  try {
    browser=await playwright.chromium.launch({
      executablePath:executablePath||undefined,headless:true,args:['--no-sandbox'],timeout:12000
    });
  } catch {
    result({status:'blocked',reason:'chromium-headless-unavailable'});return;
  }
  let stage='browser-context';
  try {
    const context=await browser.newContext({
      offline:true,isMobile:true,hasTouch:true,viewport:{width:390,height:760},
      reducedMotion:'reduce',acceptDownloads:false,serviceWorkers:'block'
    });
    let outbound=0,errors=0;
    await context.route(/^(?:https?|wss?):/i,route=>route.abort());
    context.on('request',request=>{if(/^(?:https?|wss?):/i.test(request.url()))outbound++;});
    const page=await context.newPage();
    page.on('pageerror',()=>{errors++;});
    page.setDefaultTimeout(7500);
    stage='localized-boot';
    await page.goto(pathToFileURL(localized).href,{timeout:12000});
    await page.waitForFunction(()=>globalThis.OficinaPortable&&globalThis.MossrailLocalizedRuntime);
    const picker=page.locator('#mossrail-localization-select');
    const plural=page.locator('#mossrail-localization-plural');
    assert.equal(await picker.inputValue(),'pt-BR');
    assert.equal(await plural.innerText(),'2 itens');
    const canvas=page.locator('canvas').first();
    assert.ok(await canvas.evaluate(e=>e.width>0&&e.height>0&&e.getBoundingClientRect().width>0));
    const x=()=>page.evaluate(()=>OficinaPortable.state().entities.find(e=>e.id==='player').pivot[0]);
    const before=await x();
    stage='keyboard-gameplay';
    await page.keyboard.down('ArrowRight');
    try {
      await page.waitForFunction(start=>OficinaPortable.state().entities.find(e=>e.id==='player').pivot[0]>start,before);
    } finally { await page.keyboard.up('ArrowRight'); }
    const after=await x();
    assert.ok(after>before);
    stage='locale-switches';
    await picker.selectOption('en');
    assert.equal(await plural.innerText(),'2 items');
    assert.equal(await page.getByRole('button',{name:'Restart',exact:true}).count(),1);
    assert.ok((await x())>=after);
    await picker.selectOption('ar');
    await page.waitForFunction(()=>document.documentElement.dir==='rtl'&&document.documentElement.lang==='ar');
    assert.match(await plural.innerText(),/عنصران/);
    const rtl=await page.evaluate(()=>({
      document:document.documentElement.dir,
      plural:getComputedStyle(document.querySelector('#mossrail-localization-plural')).direction,
      controls:getComputedStyle(document.querySelector('.cross')).direction,
      overflow:Math.max(0,document.documentElement.scrollWidth-innerWidth)
    }));
    assert.deepEqual(rtl,{document:'rtl',plural:'rtl',controls:'ltr',overflow:0});
    stage='accessible-boot';
    await page.goto(pathToFileURL(accessible).href,{timeout:12000});
    await page.waitForFunction(()=>globalThis.OficinaPortable&&globalThis.MossrailA11yAdapter);
    const panel=page.locator('#mossrail-a11y-settings');
    await panel.locator('summary').click();
    const scale=page.locator('#mossrail-a11y-text_pct');
    const contrast=page.locator('#mossrail-a11y-contrast');
    const captions=panel.getByRole('checkbox',{name:'Mostrar legendas'});
    stage='accessibility-semantics';
    for(const field of [scale,contrast,captions]){
      assert.ok(await field.evaluate(e=>Array.from(e.labels).some(x=>x.textContent.trim().length)));
    }
    await scale.focus();
    assert.ok(await scale.evaluate(e=>e===document.activeElement));
    const cdp=await context.newCDPSession(page);
    const {nodes}=await cdp.send('Accessibility.getFullAXTree');
    const named=nodes.filter(n=>!n.ignored&&n.name?.value);
    const namedCombobox=named.some(n=>n.role?.value==='combobox'&&/texto/i.test(n.name.value));
    const namedCaptions=named.some(n=>n.role?.value==='checkbox'&&/legenda/i.test(n.name.value));
    assert.ok(namedCombobox&&namedCaptions);
    const style=()=>scale.evaluate(e=>{
      const s=getComputedStyle(e);return {size:parseFloat(s.fontSize),ink:s.color,bg:s.backgroundColor};
    });
    const initial=await style();
    stage='accessible-preferences';
    await scale.selectOption('150');
    await contrast.selectOption('high');
    await captions.check();
    const changed=await style();
    assert.ok(changed.size>initial.size);
    assert.equal(changed.ink,'rgb(255, 255, 255)');
    assert.equal(changed.bg,'rgb(0, 0, 0)');
    const live=page.locator('#mossrail-a11y-captions[role="status"]');
    assert.equal(await live.count(),1);
    const ariaLive=await live.getAttribute('aria-live');
    assert.ok(['polite','assertive'].includes(ariaLive));
    assert.ok(await page.evaluate(()=>MossrailA11yAdapter.prefs.get().captions===true));
    stage='offline-witness';
    assert.equal(outbound,0);assert.equal(errors,0);
    result({status:'passed',chromium:browser.version(),scope:'headless-mobile-emulation',
      localization:{selected:['pt-BR','en','ar'],plural_forms:['2 itens','2 items','Arabic-dual'],...rtl},
      ui:{canvas_mounted:true,keyboard_moved_player_px:after-before,locale_switch_preserved_player:true},
      accessibility:{named_combobox:namedCombobox,named_captions:namedCaptions,focusable_preferences:true,
        text_scale_pct:150,font_px_before:initial.size,font_px_after:changed.size,
        contrast_fg:changed.ink,contrast_bg:changed.bg,caption_live_region:ariaLive},
      attempted_external_requests:outbound,page_errors:errors});
  } catch {
    result({status:'failed',reason:'ui-assertion-failed',stage});
  } finally { await browser.close(); }
})().catch(()=>{process.exitCode=2;});
"""


def _invoke(command,cwd,stage,timeout=20):
    try:
        p=subprocess.run(command,cwd=cwd,stdin=subprocess.DEVNULL,
                         capture_output=True,timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"status":"failed","stage":stage,"reason":"probe-timeout"}
    except OSError:
        return {"status":"blocked","stage":stage,"reason":"executable-unavailable"}
    if p.returncode!=0 or len(p.stdout)>64*1024 or not p.stdout:
        return {"status":"failed","stage":stage,"reason":"probe-command-failed"}
    try:
        data=json.loads(p.stdout)
    except (UnicodeError,ValueError,RecursionError):
        return {"status":"failed","stage":stage,"reason":"invalid-probe-report"}
    return data if type(data) is dict else {"status":"failed","stage":stage,"reason":"invalid-probe-report"}


def run(root:Path, engine:Path, temp:Path)->dict:
    """Retain no browser profile and do not invoke or claim parity with the native engine."""
    root,temp=Path(root).resolve(),Path(temp)
    node=shutil.which("node")
    if node is None:
        return {"schema":SCHEMA,"status":"blocked","reason":"node-unavailable"}
    configured=os.environ.get("MOSSRAIL_TEST_PORTABLE_BASE")
    base=Path(configured) if configured else root/BASE
    if not base.is_absolute():
        base=root/base
    if not all((base/f).is_file() for f in ("index.html","IDENTIDADE.json")):
        return {"schema":SCHEMA,"status":"blocked","reason":"pinned-portable-build-unavailable"}
    chromium=(os.environ.get("CHROMIUM") or shutil.which("chromium") or shutil.which("chromium-browser") or
              ("/tmp/mossrail-select-chromium" if Path("/tmp/mossrail-select-chromium").is_file() else ""))
    try:
        with Workspace(base,engine,read_only=True) as ws:
            identity=decode(ws.read("IDENTIDADE.json",16*1024)[0])
        with Workspace(root,engine,read_only=True) as ws:
            catalog=decode(ws.read(CATALOG.as_posix(),256*1024)[0])
        # This scenario exercises text directions and inflection; it makes no
        # media-decode claim and does not transcode or create any artwork.
        catalog={**catalog,"assets":{}}
        with TemporaryDirectory(prefix="mossrail-visual-ui-",dir=temp) as sandbox:
            stage=Path(sandbox)
            catalog_path=stage/"catalog.json"
            catalog_path.write_text(json.dumps(catalog,ensure_ascii=False),encoding="utf-8")
            localized,accessible=(stage/n for n in ("localized.html","accessible.html"))
            helpers=root/"tools/portable_runtime"
            loc=_invoke([sys.executable,str(helpers/"package_localization.py"),str(base),"--catalog",str(catalog_path),
                         "--media-root",str(stage),"--out",str(localized)],root,"package-localization")
            if loc.get("ok") is not True:
                return {"schema":SCHEMA,**loc}
            a11y=_invoke([sys.executable,str(helpers/"package_accessibility.py"),str(base),"--out",str(accessible)],
                         root,"package-accessibility")
            if a11y.get("ok") is not True:
                return {"schema":SCHEMA,**a11y}
            if loc.get("wasm_sha256")!=a11y.get("wasm_sha256") or loc.get("wasm_sha256")!=identity.get("wasm_sha256"):
                return {"schema":SCHEMA,"status":"failed","reason":"portable-wasm-pin-mismatch"}
            report=_invoke([node,"-e",_BROWSER,"--",str(localized),str(accessible),chromium],
                           root,"chromium",timeout=75)
            return {"schema":SCHEMA,**report,"base_index_sha256":identity["index_sha256"],
                    "wasm_sha256":identity["wasm_sha256"],"native_engine_invoked":False}
    except (Fault,OSError,ValueError,TypeError,KeyError,AttributeError):
        return {"schema":SCHEMA,"status":"failed","reason":"unsafe-or-unavailable-fixture"}
