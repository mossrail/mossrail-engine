'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {spawnSync} = require('node:child_process');
const {chromium} = require('playwright');
const dir = path.resolve(__dirname,'..');
const engine = path.resolve(process.argv[2] || path.join(dir,'build/engine'));
const demo = path.join(dir,'demos/portable/ronda-neon');
const modules = path.join(dir,'tools/portable_runtime');

(async () => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(),'mossrail-a11y-caption-'));
  let browser;
  try {
    const native = spawnSync(engine,['--project',path.join(demo,'project.json'),'--input',path.join(demo,'input.json'),
      '--frames','200','--headless','1','--out',temp],{encoding:'utf8',timeout:20000});
    assert.equal(native.status,0,native.stdout+native.stderr);
    const frames=JSON.parse(fs.readFileSync(path.join(temp,'telemetry.json'),'utf8')).frames;
    assert.equal(frames[19].dialogue.actor,'keeper');
    assert.equal(frames[178].goal,true);

    browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM});
    const context=await browser.newContext({offline:true,serviceWorkers:'block'});
    await context.route('**/*',r=>r.abort());
    const page=await context.newPage();
    await page.setContent('<!doctype html><main><footer>Controles</footer></main>');
    for (const name of ['accessibility-prefs.js','accessibility-captions.js']) {
      await page.addScriptTag({content:fs.readFileSync(path.join(modules,name),'utf8')});
    }
    const evidence=await page.evaluate(frames=>{
      const prefs=MossrailA11yPreferences.create(window);
      prefs.reset();
      const adapter=MossrailA11yCaptions.connect(prefs,{keeper:'Siga para a saída <leste>.'});
      const live=document.getElementById('mossrail-a11y-captions');
      const initial={hidden:live.hidden,text:live.textContent};
      prefs.set({captions:true});
      for (const frame of frames.slice(0,21)) adapter.observeFrame(frame);
      const dialogue={text:live.textContent,children:live.childElementCount, aria:live.getAttribute('aria-live'),
        atomic:live.getAttribute('aria-atomic'), role:live.getAttribute('role'),recent:adapter.inspect().recent};
      for (const frame of frames.slice(21)) adapter.observeFrame(frame);
      const reached={text:live.textContent,state:adapter.inspect()};
      prefs.set({captions:false});
      const disabled={hidden:live.hidden,text:live.textContent};
      prefs.set({captions:true});
      adapter.reset();
      for (let frame=0;frame<144;frame++) adapter.observeFrame({
        frame,events:[{type:'step'},{type:'unknown',actor:'<script>raw diagnostic</script>'}],goal:false,
      });
      const steps=adapter.inspect();
      adapter.reset();
      adapter.observeFrame({frame:0, events:[{type:'interact',actor:'<b>raw</b>'}],
        dialogue:{actor:'<b>raw</b>',visible_chars:0}});
      const fallback={text:live.textContent,recent:adapter.inspect().recent};
      return {initial,dialogue,reached,disabled,steps,fallback};
    },frames);
    assert.deepEqual(evidence.initial,{hidden:true,text:''});
    assert.equal(evidence.dialogue.text,'keeper: Siga para a saída <leste>.');
    assert.equal(evidence.dialogue.children,0);
    assert.equal(evidence.dialogue.aria,'polite');
    assert.equal(evidence.dialogue.atomic,'true');
    assert.equal(evidence.dialogue.role,'status');
    assert.deepEqual(evidence.dialogue.recent.filter(r=>r.kind==='dialogue'),[
      {frame:19,kind:'dialogue',speaker:'keeper',text:'keeper: Siga para a saída <leste>.'}]);
    assert.equal(evidence.reached.text,'Objetivo alcançado.');
    assert.equal(evidence.reached.state.goal,true);
    assert.deepEqual(evidence.reached.state.recent.filter(r=>r.kind==='goal'),[
      {frame:178,kind:'goal',text:'Objetivo alcançado.'}]);
    assert.deepEqual(evidence.disabled,{hidden:true,text:''});
    assert.deepEqual(evidence.steps.recent.map(r=>[r.frame,r.kind]),[[0,'step'],[72,'step']]);
    assert.equal(evidence.fallback.text,'Fala de personagem.');
    assert.ok(!JSON.stringify(evidence.fallback).includes('<b>'));
    console.log('Accessibility captions: native keeper/goal, ARIA text, toggles and step dedup in offline Chromium.');
  } finally {
    if (browser) await browser.close();
    fs.rmSync(temp,{recursive:true,force:true});
  }
})().catch(e=>{console.error(e);process.exitCode=1;});
