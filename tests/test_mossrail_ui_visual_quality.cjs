'use strict';
const assert=require('node:assert/strict');
const {spawnSync}=require('node:child_process');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');

const root=path.resolve(__dirname,'..');
const cli=path.join(root,'tools/mossrail_ui_visual_quality.cjs');
const editor=process.argv[2]?path.resolve(process.argv[2]):path.join(root,'tools/scene-editor.html');
const receipt=spawnSync(process.execPath,[cli,'--editor',editor,'--self-test'],
    {encoding:'utf8',timeout:120000,cwd:root,maxBuffer:1024*1024});
assert.equal(receipt.status,0,receipt.stdout+receipt.stderr);
const r=JSON.parse(receipt.stdout);
assert.equal(r.ok,true);
assert.equal(r.source_unchanged,true);
assert.equal(r.schema,'mossrail.ui-visual-quality/v1');
assert.match(r.html_sha256,/^[a-f0-9]{64}$/);
assert.deepEqual(r.runs.map(x=>[x.profile,x.stage]),[
 ['desktop','cena'],['desktop','previa'],['telefone-retrato','cena'],['telefone-retrato','previa'],
 ['telefone-paisagem','cena'],['telefone-paisagem','previa'],
]);
const portrait=r.runs[2];
assert.equal(portrait.safe_area.insets.bottom,24);
assert.ok(['css-synthetic','cdp-environment'].includes(portrait.safe_area.mode));
assert.ok(r.runs.every(run=>run.fonts.length===3&&run.fonts.every(f=>f.used.some(x=>x.glyphCount>0))));
assert.ok(r.runs.every(run=>run.text.length>=6&&run.text.every(t=>t.rectangles>0)));
assert.ok(r.runs.every(run=>run.findings.length===0));
assert.deepEqual(r.injected.map(f=>[f.id,f.detected]),[
 ['clipping',true],['font',true],['overflow',true],['aspect',true],
 ['preview-size',true],['phone-target',true],['safe-area',true],
]);

// The ordinary gate, not only --self-test, must fail on a copy whose authored
// stylesheet has regressed. Original file is not changed.
const temp=fs.mkdtempSync(path.join(os.tmpdir(),'mossrail-ui-quality-'));
try{
 const broken=path.resolve(temp,'editor-regression.html');
 const original=fs.readFileSync(editor,'utf8'), marker='</head>';
 assert.equal(original.split(marker).length,2);
 fs.writeFileSync(broken,original.replace(marker,'<style>#stage-preview{width:30px;max-width:30px;overflow:hidden!important}</style>'+marker));
 const failed=spawnSync(process.execPath,[cli,'--editor',broken],
    {encoding:'utf8',timeout:120000,cwd:root,maxBuffer:1024*1024});
 assert.equal(failed.status,1,failed.stdout+failed.stderr);
 const result=JSON.parse(failed.stdout);
 assert.equal(result.ok,false);
 assert.ok(result.runs.some(x=>x.findings.some(f=>f.code==='UI_TEXT_CLIPPED'&&f.selector==='#stage-preview')));
 assert.equal(fs.readFileSync(editor,'utf8'),original);
} finally {fs.rmSync(temp,{recursive:true,force:true})}
console.log(JSON.stringify(r));
