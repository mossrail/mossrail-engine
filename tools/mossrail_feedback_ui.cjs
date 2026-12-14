'use strict';
/* Capture trusted standalone local HTML as viewport evidence, entirely offline. */
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { TextDecoder } = require('node:util');
const { chromium } = require('playwright');

const ROOT = path.resolve(__dirname, '..');
const MAX_SOURCE = 8 * 1024 * 1024;
const LIMITS = Object.freeze({ nodes: 512, visited: 4096, name: 160 });
const PROFILES = Object.freeze([
  { profile: 'desktop', width: 1280, height: 850, touch: false },
  { profile: 'portrait', width: 390, height: 844, touch: true },
]);
const sha = raw => crypto.createHash('sha256').update(raw).digest('hex');

function readSource(source) {
  const ref = path.resolve(ROOT, source);
  const rel = path.relative(ROOT, ref);
  if (!rel || rel.startsWith('..' + path.sep) || path.isAbsolute(rel) ||
      !/\.html?$/i.test(ref) || fs.realpathSync(ref) !== ref) throw new Error('Use one trusted standalone HTML file below the repository.');
  const fd = fs.openSync(ref, fs.constants.O_RDONLY | fs.constants.O_NOFOLLOW | fs.constants.O_NONBLOCK);
  try {
    const info = fs.fstatSync(fd, { bigint: true });
    if (!info.isFile() || info.nlink !== 1n || info.size < 1n || info.size > BigInt(MAX_SOURCE)) {
      throw new Error('Standalone HTML must be a regular bounded file.');
    }
    const raw = Buffer.alloc(Number(info.size));
    let pos = 0;
    while (pos < raw.length) {
      const n = fs.readSync(fd, raw, pos, raw.length - pos, pos);
      if (!n) throw new Error('Source changed while reading.');
      pos += n;
    }
    for (const current of [fs.fstatSync(fd, { bigint: true }), fs.lstatSync(ref, { bigint: true })]) {
      if (['dev', 'ino', 'size', 'mtimeNs', 'ctimeNs'].some(key => info[key] !== current[key])) {
        throw new Error('Source changed while reading.');
      }
    }
    return { text: new TextDecoder('utf-8', { fatal: true }).decode(raw),
             metadata: { path: rel.split(path.sep).join('/'), sha256: sha(raw), bytes: raw.length } };
  } finally { fs.closeSync(fd); }
}

function semanticDOM(limits) {
  const nodes = [];
  const ignored = new Set(['SCRIPT', 'STYLE', 'TEMPLATE', 'NOSCRIPT', 'META', 'LINK', 'HEAD']);
  const semantic = {
    A:'link', AREA:'link', ARTICLE:'article', ASIDE:'complementary', BUTTON:'button',
    DGROUP:'group', DETAILS:'group', DIALOG:'dialog', FIELDSET:'group', FIGURE:'figure',
    FOOTER:'contentinfo', FORM:'form', H1:'heading', H2:'heading', H3:'heading',
    H4:'heading', H5:'heading', H6:'heading', HEADER:'banner', IMG:'img',
    LI:'listitem', MAIN:'main', MENU:'list', NAV:'navigation', OL:'list',
    UL:'list', OPTION:'option', OUTPUT:'status', P:'paragraph', PROGRESS:'progressbar',
    SECTION:'region', SUMMARY:'button', TABLE:'table', TBODY:'rowgroup', THEAD:'rowgroup',
    TFOOT:'rowgroup', TD:'cell', TH:'columnheader', TR:'row', TEXTAREA:'textbox',
    CANVAS:'img', LABEL:'label', SVG:'img', HR:'separator'
  };
  function role(element) {
    const explicit = (element.getAttribute('role') || '').trim().split(/\s+/, 1)[0];
    if (/^[a-z][a-z-]{0,47}$/.test(explicit)) return explicit;
    const tag = element.tagName.toUpperCase();
    if ((tag === 'A' || tag === 'AREA') && !element.hasAttribute('href')) return null;
    if (tag === 'INPUT') {
      return ({checkbox:'checkbox', radio:'radio', button:'button', submit:'button',
         reset:'button', range:'slider', number:'spinbutton', search:'searchbox',
         image:'button', hidden:'none'})[element.type] || 'textbox';
    }
    if (tag === 'SELECT') return element.multiple || element.size > 1 ? 'listbox' : 'combobox';
    return semantic[tag] || null;
  }
  const trim = value => String(value || '').slice(0, limits.name * 2).replace(/\s+/g,' ').trim().slice(0, limits.name);
  function textContent(element) {
    const walker = document.createTreeWalker(element, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        if (node.nodeType === Node.ELEMENT_NODE && (ignored.has(node.tagName.toUpperCase()) ||
            node.getAttribute('aria-hidden') === 'true' || node.hidden)) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      }
    });
    let out = '', child;
    for (let i = 0; i < 64 && out.length < limits.name * 2 && (child = walker.nextNode()); i++) {
      if (child.nodeType === Node.TEXT_NODE) out += child.data.slice(0, limits.name) + ' ';
    }
    return trim(out);
  }
  function accessibleLikeName(element, value) {
    const referenced = (element.getAttribute('aria-labelledby') || '').slice(0, 512).trim();
    if (referenced) {
      const labels = referenced.split(/\s+/, 8).map(id => document.getElementById(id))
                              .filter(Boolean).map(e => textContent(e));
      const named = trim(labels.join(' '));
      if (named) return named;
    }
    for (const field of ['aria-label', 'alt']) {
      const supplied = trim(element.getAttribute(field));
      if (supplied) return supplied;
    }
    const labels = element.labels;
    let labelled = '';
    for (let i = 0; labels && i < Math.min(labels.length, 8); i++) labelled += textContent(labels[i]) + ' ';
    if (trim(labelled)) return trim(labelled);
    const title = trim(element.getAttribute('title'));
    const fromContents = ['button','link','heading','paragraph','label','menuitem','tab','option',
                          'status','listitem','cell','columnheader','rowheader','alert'].includes(value);
    return fromContents ? textContent(element) || title : title;
  }
  const round = value => Number.isFinite(value) ? Math.round(value * 100) / 100 : 0;
  const shape = ({x,y,width,height}) => ({x:round(x),y:round(y),width:round(width),height:round(height)});
  const body = document.body;
  if (!body) return {nodes, truncated:false, visited:0};
  // TreeWalker avoids materializing an unbounded children list. A stack of
  // visited ancestors stores the nearest emitted semantic parent.
  const walker = document.createTreeWalker(body, NodeFilter.SHOW_ELEMENT, {
    acceptNode(element) {
      const tag = element.tagName.toUpperCase();
      if (ignored.has(tag) || (element.namespaceURI === 'http://www.w3.org/2000/svg' && tag !== 'SVG')) {
        return NodeFilter.FILTER_REJECT;
      }
      return NodeFilter.FILTER_ACCEPT;
    }
  });
  const visited = new Map();
  let element, count = 0;
  while (count < limits.visited && nodes.length < limits.nodes && (element = walker.nextNode())) {
    count++;
    const parent = visited.get(element.parentElement);
    const semanticParent = parent?.semantic ?? null;
    const ariaHidden = (parent?.ariaHidden || element.getAttribute('aria-hidden') === 'true' || element.inert) === true;
    const value = role(element);
    if (!value) {
      visited.set(element, {semantic:semanticParent, ariaHidden});
      continue;
    }
    const rect = element.getBoundingClientRect();
    const style = getComputedStyle(element);
    const cssVisible = typeof element.checkVisibility !== 'function' ||
      element.checkVisibility({opacityProperty:true, visibilityProperty:true, contentVisibilityAuto:true});
    const visible = cssVisible && style.visibility === 'visible' && style.display !== 'none' &&
                    rect.width > 0 && rect.height > 0 && element.getClientRects().length > 0;
    const inViewport = visible && rect.right > 0 && rect.bottom > 0 &&
                       rect.left < window.innerWidth && rect.top < window.innerHeight;
    const id = nodes.length;
    nodes.push({id, parent:semanticParent, role:value, name:accessibleLikeName(element,value),
                visible, aria_hidden:ariaHidden, in_viewport:inViewport, rect:shape(rect)});
    visited.set(element, {semantic:id, ariaHidden});
  }
  return {nodes, visited:count, truncated:count === limits.visited || nodes.length === limits.nodes};
}

async function capture(browser, source, profile) {
  const {width,height,touch} = profile;
  const context = await browser.newContext({
    viewport:{width,height}, screen:{width,height}, deviceScaleFactor:1,
    hasTouch:touch, offline:true, serviceWorkers:'block', acceptDownloads:false,
  });
  try {
    await context.route('**/*', route => route.abort('blockedbyclient'));
    if (typeof context.routeWebSocket === 'function') {
      await context.routeWebSocket('**/*', socket => socket.close());
    }
    const page = await context.newPage();
    page.setDefaultTimeout(15_000);
    await page.setContent(source, {waitUntil:'load', timeout:15_000});
    await page.evaluate(async () => {
      await document.fonts.ready;
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    });
    const observed = await page.evaluate(semanticDOM, LIMITS);
    const png = await page.screenshot({type:'png', fullPage:false, timeout:15_000});
    if (png.readUInt32BE(16) !== width || png.readUInt32BE(20) !== height) {
      throw new Error('Browser screenshot dimensions differ from the declared viewport.');
    }
    return { png, data: { profile:profile.profile, viewport:{width,height,dpr:1,touch},
      screenshot:{path:profile.profile + '.png', sha256:sha(png), bytes:png.length}, ...observed } };
  } finally { await context.close(); }
}

function parse(args) {
  const values = {};
  for (let i = 0; i < args.length; i += 2) {
    const key = args[i];
    if (!['--source','--out'].includes(key) || key in values || !args[i+1] || args[i+1].startsWith('--')) {
      throw new Error('Usage: node tools/mossrail_feedback_ui.cjs --out NEW_DIR [--source LOCAL_HTML]');
    }
    values[key] = args[i+1];
  }
  if (!values['--out']) throw new Error('Choose a new capture directory with --out.');
  return { source:values['--source'] || 'tools/scene-editor.html', out:path.resolve(values['--out']) };
}

async function main() {
  const options = parse(process.argv.slice(2));
  try { fs.lstatSync(options.out); throw new Error('The capture output directory already exists.'); }
  catch (error) { if (error.code !== 'ENOENT') throw error; }
  const source = readSource(options.source);
  const browser = await chromium.launch({headless:true, executablePath:process.env.CHROMIUM,
    args:['--disable-background-networking','--disable-background-timer-throttling','--disable-renderer-backgrounding']});
  const images = [];
  try {
    for (const profile of PROFILES) images.push(await capture(browser, source.text, profile));
  } finally { await browser.close(); }
  const current = readSource(options.source);
  if (current.metadata.sha256 !== source.metadata.sha256) throw new Error('Source changed during capture.');
  const report = {schema:'mossrail.feedback-ui/v1', source:source.metadata, offline:true,
                  geometry:'css-pixels-relative-to-viewport', semantics:'dom-role-name-approximation',
                  captures:images.map(x => x.data)};
  fs.mkdirSync(options.out, {mode:0o700});
  for (const image of images) fs.writeFileSync(path.join(options.out,image.data.screenshot.path),image.png,{flag:'wx',mode:0o600});
  fs.writeFileSync(path.join(options.out,'ui.json'), JSON.stringify(report)+'\n', {flag:'wx',mode:0o600});
  console.log(JSON.stringify({schema:report.schema, captures:report.captures.map(x => x.profile), output:options.out}));
}

main().catch(error => { console.error(String(error.message || error).slice(0, 768)); process.exitCode = 1; });
