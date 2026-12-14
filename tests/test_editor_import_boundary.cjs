'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright');

async function main() {
  const fixtureArg = process.argv[2];
  assert(fixtureArg, 'Pass the path to a trusted portable Mossrail index.html (or its directory).');
  const fixturePath = path.resolve(fixtureArg);
  const fixture = fs.readFileSync(fs.statSync(fixturePath).isDirectory() ?
    path.join(fixturePath, 'index.html') : fixturePath, 'utf8');
  assert.match(fixture, /<\/body>/i);
  const sentinel = 'foreign-markup-do-not-render';
  const html = Buffer.from(fixture.replace(/<\/body>/i,
    `<span id="${sentinel}">inert import fixture</span><script type="text/plain">${sentinel}</script></body>`));
  const digest = createHash('sha256').update(html).digest('hex');
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM, timeout: 20000,
    args: ['--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage',
      '--disable-background-timer-throttling', '--disable-renderer-backgrounding']});
  try {
    const page = await browser.newPage({viewport: {width: 1100, height: 760}, offline: true});
    page.setDefaultTimeout(15000);
    const network = [];
    page.on('request', request => { if (/^https?:/.test(request.url())) network.push(request.url()); });
    await page.goto(pathToFileURL(path.join(__dirname, '../tools/scene-editor.html')).href);

    await page.locator('#file').setInputFiles({name: 'boundary.json', mimeType: 'application/json',
      buffer: Buffer.from(JSON.stringify({version: 1, nodes: [{id: 'ProvaLocal', local: {position: [4, 5]}}]}))});
    await page.getByText('Importei 1 nós de boundary.json.', {exact: true}).waitFor();
    assert.equal(await page.locator('#id').inputValue(), 'ProvaLocal');

    await page.locator('#stage-game').click();
    const input = page.locator('#game-build-input');
    const status = page.locator('#game-message');
    const player = page.locator('#mossrail-game-frame');
    const trusted = page.frameLocator('#mossrail-game-frame');
    const statusData = () => status.evaluate(el => ({...el.dataset}));
    const setHtml = (name, buffer) => input.setInputFiles({name, mimeType: 'text/html', buffer});
    await setHtml('portable.html', html);
    await page.locator('#game-message[data-import-state="validated"]').waitFor();
    await trusted.getByText('Motor pronto', {exact: true}).waitFor();
    assert.deepEqual(await statusData(), {sourceType: 'portable-wasm-html', sourceSha256: digest,
      authenticated: 'false', htmlExecuted: 'false', importState: 'validated'});
    assert.equal(await player.getAttribute('sandbox'), 'allow-scripts');
    assert.equal(await player.getAttribute('referrerpolicy'), 'no-referrer');
    const csp = await trusted.locator('meta[http-equiv="Content-Security-Policy"]').getAttribute('content');
    assert.match(csp, /(?:^|;)\s*default-src 'none'(?:;|$)/);
    assert(!csp.includes('connect-src'), 'Trusted player must not override default-deny for requests.');
    assert.equal(await page.locator('#' + sentinel).count(), 0);
    assert.equal(await trusted.locator('#' + sentinel).count(), 0);
    assert(!(await player.getAttribute('srcdoc')).includes(sentinel));
    assert.equal(await trusted.locator('canvas').count(), 1);

    // An empty, valid WASM module has no Mossrail ABI. This is an inert
    // replacement, not a program attempting to escape or contact anything.
    const wrongAbi = Buffer.from('<!doctype html><title>Inert fixture</title>' +
      '<script id="oficina-wasm" type="application/octet-stream">AGFzbQEAAAA=</script>');
    await setHtml('wrong-abi.html', wrongAbi);
    await page.locator('#game-message[data-import-state="rejected"]').waitFor();
    assert.match(await status.textContent(), /API.*não é compatível/);
    assert.equal(await player.count(), 0);
    assert.deepEqual(await statusData(), {importState: 'rejected'});
    assert.equal(await page.locator('#game-reset').isDisabled(), true);
    await page.locator('#stage-preview').click();
    await page.locator('#stage-game').click();
    assert.equal(await player.count(), 0);
    assert.deepEqual(network, []);
    assert.equal(await page.locator('#id').inputValue(), 'ProvaLocal');
    console.log(JSON.stringify({editor_import_boundary: true, actual_wasm: true, raw_sha256: true,
      source_html_inserted: false, trusted_sandbox: true, csp_default_deny: true,
      offline_network_requests: 0, rejected_replacement_clears_frame: true, scene_json_preserved: true}));
  } finally {
    await browser.close();
  }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
