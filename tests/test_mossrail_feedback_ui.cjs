'use strict';
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const crypto = require('node:crypto');
const root = path.resolve(__dirname, '..');
const cmd = path.join(root, 'tools/mossrail_feedback_ui.cjs');
const editor = path.join(root, 'tools/scene-editor.html');
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'mossrail-feedback-ui-'));
const repoFixture = fs.mkdtempSync(path.join(root, 'feedback-ui-fixture-'));
const sha = bytes => crypto.createHash('sha256').update(bytes).digest('hex');

function call(args, success=true) {
  const p = spawnSync(process.execPath, [cmd,...args], {cwd:root,encoding:'utf8',timeout:90000});
  assert.equal(p.status, success ? 0 : 1, p.stdout+p.stderr+String(p.error||''));
  return p;
}
function inspect(dir) {
  assert.deepEqual(fs.readdirSync(dir).sort(), ['desktop.png','portrait.png','ui.json']);
  const json = JSON.parse(fs.readFileSync(path.join(dir,'ui.json'),'utf8'));
  assert.equal(json.schema,'mossrail.feedback-ui/v1');
  assert.equal(json.offline,true);
  const dimensions = [['desktop',1280,850,false],['portrait',390,844,true]];
  assert.deepEqual(json.captures.map(x => [x.profile,x.viewport.width,x.viewport.height,x.viewport.touch]), dimensions);
  for (const capture of json.captures) {
    const {viewport} = capture;
    const png = fs.readFileSync(path.join(dir,capture.screenshot.path));
    assert.equal(png.subarray(0,8).toString('hex'),'89504e470d0a1a0a');
    assert.deepEqual([png.readUInt32BE(16),png.readUInt32BE(20)],[viewport.width,viewport.height]);
    assert.equal(sha(png),capture.screenshot.sha256);
    assert.equal(png.length,capture.screenshot.bytes);
    assert.ok(capture.nodes.length <= 512 && capture.visited <= 4096);
    for (const node of capture.nodes) {
      if (node.parent !== null) assert.ok(node.parent >= 0 && node.parent < node.id);
      assert.ok(node.name.length <= 160);
      for (const val of Object.values(node.rect)) assert.ok(Number.isFinite(val));
    }
  }
  return json;
}
try {
  const original = fs.readFileSync(editor);
  const output = path.join(tmp,'editor');
  call(['--out',output]);
  const r = inspect(output);
  assert.equal(r.source.path,'tools/scene-editor.html');
  assert.equal(r.source.sha256,sha(original));
  assert.equal(r.source.bytes,original.length);
  for (const c of r.captures) {
    assert.ok(c.nodes.length > 70);
    assert.ok(c.nodes.some(n => n.role==='heading' && /mossrail/i.test(n.name) && n.visible));
    assert.ok(c.nodes.some(n => n.role==='button' && /prévia/i.test(n.name) && n.visible));
    assert.ok(c.nodes.some(n => !n.visible));
  }
  call(['--out',output],false);
  inspect(output);
  assert.equal(sha(fs.readFileSync(editor)),sha(original));

  const fixture = path.join(repoFixture,'fixture.html');
  const distinctiveValue = 'private-fixture-value';
  const distinctiveScript = 'script-body-not-in-report';
  fs.writeFileSync(fixture,`<!doctype html><style>body{margin:0}section{width:230px;height:80px}button{width:90px;height:30px}
    @media(max-width:500px){section{width:180px}}</style><main aria-label="Fixture stage"><div>
    <section aria-label="Nested region"><button aria-label="Visible control"></button>
    <button hidden>Hidden control</button><label for="secret">Field</label>
    <input id="secret" type="password" value="${distinctiveValue}"></section></div></main>
    <p id="probe">Checking network</p><script>
    const internal = "${distinctiveScript}";
    fetch("https://mossrail-feedback-test.invalid/example").then(
      () => probe.textContent = "Unexpected network success", () => probe.textContent = "Offline confirmed");
    </script>`);
  const fixtureOut = path.join(tmp,'fixture');
  call(['--source',fixture,'--out',fixtureOut]);
  const f = inspect(fixtureOut);
  for (const c of f.captures) {
    const region = c.nodes.find(n => n.name==='Nested region');
    assert.ok(region && region.role==='region' && region.visible);
    assert.equal(c.nodes[region.parent].name,'Fixture stage');
    assert.equal(region.rect.width,c.profile === 'desktop' ? 230 : 180);
    const visible = c.nodes.find(n => n.name==='Visible control');
    assert.equal(visible.parent, region.id);
    assert.deepEqual(visible.rect,{x:0,y:0,width:90,height:30});
    const hidden = c.nodes.find(n => n.name==='Hidden control');
    assert.equal(hidden.parent,region.id);
    assert.equal(hidden.visible,false);
    assert.ok(c.nodes.some(n => n.name==='Offline confirmed'));
    assert.ok(c.nodes.some(n => n.role==='textbox' && n.name==='Field'));
  }
  assert.ok(!JSON.stringify(f).includes(distinctiveValue));
  assert.ok(!JSON.stringify(f).includes(distinctiveScript));

  const outside = path.join(tmp,'outside.html');
  fs.writeFileSync(outside,'<!doctype html><h1>Outside</h1>');
  const denied = path.join(tmp,'denied');
  call(['--source',outside,'--out',denied],false);
  assert.ok(!fs.existsSync(denied));
  const link = path.join(repoFixture,'linked.html');
  fs.symlinkSync(editor,link);
  call(['--source',link,'--out',denied],false);
  assert.ok(!fs.existsSync(denied));
  console.log(JSON.stringify({ok:true, source:r.source, viewports:r.captures.map(c=>({
    profile:c.profile, nodes:c.nodes.length, width:c.viewport.width, height:c.viewport.height}))}));
} finally {
  fs.rmSync(tmp,{recursive:true,force:true});
  fs.rmSync(repoFixture,{recursive:true,force:true});
}
