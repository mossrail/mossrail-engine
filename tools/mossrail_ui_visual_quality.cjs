'use strict';
/* Browser-measured visual QA, offline and read-only on the source HTML. */
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const crypto=require('node:crypto');
const {chromium}=require('playwright');

const ROOT=path.resolve(__dirname,'..');
const EDITOR=path.join(ROOT,'tools/scene-editor.html');
const PROFILES=Object.freeze([
 {name:'desktop',width:1280,height:850,dpr:1,touch:false,canvas:{w:400,h:220}},
 {name:'telefone-retrato',width:390,height:844,dpr:3,touch:true,canvas:{w:300,h:190},bottom:24},
 {name:'telefone-paisagem',width:844,height:390,dpr:2,touch:true,canvas:{w:650,h:190}},
]);
const TEXT=['.brand h1','#stage-scene','#stage-preview','#tab-assets','#tab-timeline','#tab-console'];
const TARGETS=['#stage-scene','#stage-preview','#tab-assets','#tab-timeline','#tab-console'];
const FONTS=['.brand h1','#stage-preview','#tab-timeline'];
const GENERIC=new Set(['system-ui','ui-sans-serif','ui-serif','ui-monospace','ui-rounded','sans-serif',
 'serif','monospace','cursive','fantasy','emoji','math','fangsong','-apple-system']);

async function safeArea(page,cdp,profile){
 const insets={top:0,right:0,bottom:profile.bottom||0,left:0};
 if(!profile.bottom)return {insets,mode:'zero'};
 try{
  await cdp.send('Emulation.setSafeAreaInsetsOverride',{insets});
  const env=await page.evaluate(()=>{
   const p=document.createElement('div');
   p.style.cssText='position:fixed;visibility:hidden;padding-bottom:env(safe-area-inset-bottom)';
   document.body.append(p);const bottom=parseFloat(getComputedStyle(p).paddingBottom);p.remove();return bottom;
  });
  if(env===insets.bottom)return {insets,mode:'cdp-environment'};
 }catch(error){
  if(!/wasn't found|Invalid parameters|not supported/i.test(String(error)))throw error;
 }
 // Chromium versions without a working inset override still exercise the
 // existing CSS rules: substitute only the env() value, not the behavior.
 const substitutions=await page.evaluate(values=>{
  let count=0;
  for(const block of document.querySelectorAll('style')){
   const css=block.textContent;
   const updated=css.replace(/env\(\s*safe-area-inset-(top|right|bottom|left)(?:\s*,\s*[^)]+)?\s*\)/g,
    (_,side)=>{count++;return values[side]+'px'});
   if(updated!==css)block.textContent=updated;
  }
  return count;
 },insets);
 return {insets,mode:'css-synthetic',substitutions};
}

function geometry({profile,safe,textSelectors,targetSelectors}){
 const findings=[], boxes={}, text=[];
 const flag=(code,selector,details={})=>findings.push({code,selector,...details});
 const dims=r=>({x:r.x,y:r.y,width:r.width,height:r.height});
 const visible=e=>{
  if(!e||!e.getClientRects().length)return false;
  const s=getComputedStyle(e),r=e.getBoundingClientRect();
  return s.visibility!=='hidden'&&s.display!=='none'&&r.width>0&&r.height>0;
 };
 const present=selector=>{
  const e=document.querySelector(selector);
  if(!visible(e)){flag('UI_MISSING',selector);return null}
  return e;
 };
 const outside=(outer,inner,eps)=>inner.left<outer.left-eps||inner.top<outer.top-eps||
      inner.right>outer.right+eps||inner.bottom>outer.bottom+eps;
 const eps=1.5;
 const root=document.documentElement;
 const contentWidth=Math.max(root.scrollWidth,document.body.scrollWidth);
 if(contentWidth>profile.width+eps||Math.abs(root.clientWidth-profile.width)>eps)
  flag('UI_HORIZONTAL_OVERFLOW','html',{expected:profile.width,contentWidth,viewport:root.clientWidth});
 // Measure text glyph ranges in the DOM rather than relying on string length.
 // The checked controls must not be ellipsized. Scrollable content outside
 // these fixed controls, tooltips and intentional ellipsis are out of scope.
 for(const selector of textSelectors){
  const e=present(selector);if(!e)continue;
  const faults=new Set(), walker=document.createTreeWalker(e,NodeFilter.SHOW_TEXT);
  let n,count=0;
  while((n=walker.nextNode())){
   if(!/\S/.test(n.data)||!visible(n.parentElement)||n.parentElement.closest('svg,[aria-hidden=true]'))continue;
   const range=document.createRange();range.selectNodeContents(n);
   for(const r of range.getClientRects()){
    if(r.width===0||r.height===0)continue;
    count++;
    for(let a=n.parentElement;a&&a!==root;a=a.parentElement){
     const s=getComputedStyle(a), b=a.getBoundingClientRect();
     const left=b.left+a.clientLeft, top=b.top+a.clientTop;
     // Exclude auto/scroll ancestors: clipping by a scroll viewport is recoverable.
     if(['hidden','clip'].includes(s.overflowX)&&(r.left<left-eps||r.right>left+a.clientWidth+eps))faults.add('x');
     if(['hidden','clip'].includes(s.overflowY)&&(r.top<top-eps||r.bottom>top+a.clientHeight+eps))faults.add('y');
    }
   }
  }
  if(count===0)flag('UI_TEXT_MISSING',selector);
  if(e.clientWidth>0&&e.scrollWidth>e.clientWidth+eps)faults.add('x');
  if(faults.size)flag('UI_TEXT_CLIPPED',selector,{axes:[...faults].sort()});
  text.push({selector,rectangles:count});
 }
 for(const selector of targetSelectors){
  const e=present(selector);if(!e)continue;
  const b=e.getBoundingClientRect();boxes[selector]=dims(b);
  if(b.width<30||b.height<28)flag('UI_TARGET_SIZE',selector,{expected:[30,28],actual:[b.width,b.height]});
 }
 const c=present('#canvas'),v=present('.viewport');
 if(c&&v){
  const cb=c.getBoundingClientRect(),vb=v.getBoundingClientRect();
  const dpr=Math.min(devicePixelRatio||1,2);
  boxes['#canvas']=dims(cb);
  if(cb.width<profile.canvas.w-eps||cb.height<profile.canvas.h-eps)
   flag('UI_VIEWPORT_SIZE','#canvas',{expected:[profile.canvas.w,profile.canvas.h],actual:[cb.width,cb.height]});
  if(outside(vb,cb,eps)||outside(cb,vb,eps))
   flag('UI_VIEWPORT_COVERAGE','#canvas',{canvas:dims(cb),viewport:dims(vb)});
  if(Math.abs(c.width-cb.width*dpr)>1.5||Math.abs(c.height-cb.height*dpr)>1.5||
     Math.abs((c.width/c.height)/(cb.width/cb.height)-1)>.012)
   flag('UI_CANVAS_ASPECT','#canvas',{backing:[c.width,c.height],css:[cb.width,cb.height],dpr});
 }
 if(profile.bottom){
  const viewportMeta=document.querySelector('meta[name=viewport]')?.getAttribute('content')||'';
  if(!/viewport-fit\s*=\s*cover(?:\s|,|$)/.test(viewportMeta))flag('UI_SAFE_AREA_ENV','meta[name=viewport]');
  const dock=present('.mobile-jump');
  if(dock){
   if(safe.mode==='css-synthetic'&&!safe.substitutions)
    flag('UI_SAFE_AREA_ENV','.mobile-jump',{mode:safe.mode});
   const anchors=[...dock.querySelectorAll('a')], paddingBottom=parseFloat(getComputedStyle(dock).paddingBottom);
   if(anchors.length!==4)flag('UI_MISSING','.mobile-jump a',{expected:4,actual:anchors.length});
   if(paddingBottom<safe.insets.bottom)
    flag('UI_SAFE_AREA_PADDING','.mobile-jump',{requiredBottom:safe.insets.bottom,paddingBottom});
   const usable={left:safe.insets.left,right:profile.width-safe.insets.right,
     top:safe.insets.top,bottom:profile.height-safe.insets.bottom};
   for(const item of anchors){
    if(!visible(item)){flag('UI_MISSING','.mobile-jump a');continue}
    const b=item.getBoundingClientRect(),selector='.mobile-jump a[href="'+item.getAttribute('href')+'"]';
    boxes[selector]=dims(b);
    if(outside(usable,b,eps))flag('UI_SAFE_AREA',selector,{usable,actual:dims(b)});
    if(b.width<44-.25||b.height<44-.25)
     flag('UI_TARGET_SIZE',selector,{expected:[44,44],actual:[b.width,b.height]});
   }
  }
 }
 return {findings,boxes,text,documentWidth:contentWidth};
}

const normalizedFont=s=>s.trim().replace(/^(['"])(.*)\1$/,'$2').toLowerCase();
async function fonts(page,cdp){
 const metrics=await page.evaluate(async selectors=>{
  const timed=await Promise.race([document.fonts.ready.then(()=>false),
    new Promise(resolve=>setTimeout(()=>resolve(true),2500))]);
  const faces=[...document.fonts].map(f=>({family:f.family,status:f.status}));
  return {timed,faces,computed:selectors.map(selector=>{
   const target=document.querySelector(selector);
   return target?getComputedStyle(target).fontFamily:null;
  })};
 },FONTS);
 const {root}=await cdp.send('DOM.getDocument'),rows=[],findings=[];
 if(metrics.timed)findings.push({code:'UI_FONT_TIMEOUT',selector:'document.fonts'});
 for(const [i,selector] of FONTS.entries()){
  const computed=metrics.computed[i];
  const {nodeId}=await cdp.send('DOM.querySelector',{nodeId:root.nodeId,selector});
  if(!nodeId||!computed){findings.push({code:'UI_FONT_MISSING',selector});continue}
  const primary=normalizedFont(computed.split(',')[0]);
  const {fonts:actual}=await cdp.send('CSS.getPlatformFontsForNode',{nodeId});
  const used=actual.filter(f=>f.glyphCount>0);
  const declared=metrics.faces.filter(f=>normalizedFont(f.family)===primary);
  const row={selector,computed,used,declared};rows.push(row);
  if(!used.length)findings.push({code:'UI_FONT_NO_GLYPHS',selector,computed});
  else if(declared.length&&!declared.some(f=>f.status==='loaded'))
   findings.push({code:'UI_FONT_NOT_LOADED',selector,computed,declared});
  else if(declared.length&&!used.some(f=>f.isCustomFont))
   findings.push({code:'UI_FONT_FALLBACK',selector,computed,used:used.map(f=>f.familyName)});
  else if(!declared.length&&!GENERIC.has(primary)&&!used.some(f=>[f.familyName,f.postScriptName].some(n=>n&&normalizedFont(n)===primary)))
   findings.push({code:'UI_FONT_FALLBACK',selector,computed,used:used.map(f=>f.familyName)});
 }
 return {findings,rows};
}

async function settled(page){
 await page.evaluate(()=>new Promise(resolve=>{
  // Headless pages may be backgrounded between contexts. The timeout still
  // lets the ensuing DOM measurements force style and layout synchronously.
  const timer=setTimeout(resolve,250);
  requestAnimationFrame(()=>requestAnimationFrame(()=>{clearTimeout(timer);resolve()}));
 }));
}

async function opened(browser,url,profile){
 const context=await browser.newContext({viewport:{width:profile.width,height:profile.height},
  deviceScaleFactor:profile.dpr,isMobile:profile.touch,hasTouch:profile.touch,offline:true,
  reducedMotion:'reduce',locale:'pt-BR'});
 try{
  const page=await context.newPage(), errors=[], network=[];
  page.on('pageerror',error=>errors.push(error.message));
  page.on('request',request=>{if(/^https?:/.test(request.url()))network.push(request.url())});
  const cdp=await context.newCDPSession(page);
  await cdp.send('DOM.enable');await cdp.send('CSS.enable');
  await page.goto(url,{waitUntil:'load',timeout:10000});
  await page.locator('#canvas').waitFor({timeout:10000});
  const safe=await safeArea(page,cdp,profile);
  await settled(page);
  return {context,page,cdp,errors,network,safe};
 }catch(error){await context.close();throw error}
}

async function snapshot(session,profile,stage){
 const {page,cdp,safe,errors,network}=session;
 const extra=profile.bottom?['.mobile-jump a[href="#palco"]','.mobile-jump a[href="#project-dock"]',
                           '.mobile-jump a[href="#hierarchy"]','.mobile-jump a[href="#inspector"]']:[];
 const result=await page.evaluate(geometry,{profile,safe,textSelectors:[...TEXT,...extra],targetSelectors:TARGETS});
 const fontsResult=await fonts(page,cdp);
 return {profile:profile.name,stage,viewport:[profile.width,profile.height],touch_emulated:profile.touch,safe_area:safe,
         ...result,fonts:fontsResult.rows,findings:[...result.findings,...fontsResult.findings,
          ...errors.map(message=>({code:'UI_RUNTIME_ERROR',message})),
          ...network.map(url=>({code:'UI_NETWORK_REQUEST',url}))]};
}

const FAULTS=[
 {id:'clipping',code:'UI_TEXT_CLIPPED',target:'#stage-preview',css:'#stage-preview{width:30px!important;max-width:30px;overflow:hidden!important}'},
 {id:'font',code:'UI_FONT_NOT_LOADED',target:'.brand h1',css:'@font-face{font-family:MossrailMissingVisualQA;src:url(data:font/woff2;base64,AA==) format("woff2")} .brand h1{font-family:MossrailMissingVisualQA,system-ui!important}'},
 {id:'overflow',code:'UI_HORIZONTAL_OVERFLOW',target:'html',inject:page=>page.evaluate(()=>{
  const e=document.createElement('div');e.style.cssText='position:absolute;top:0;left:0;width:calc(100vw + 160px);height:1px';
  document.body.append(e);
 })},
 {id:'aspect',code:'UI_CANVAS_ASPECT',target:'#canvas',inject:page=>page.evaluate(()=>{document.querySelector('#canvas').height*=2})},
 {id:'preview-size',code:'UI_VIEWPORT_SIZE',target:'#canvas',css:'#canvas{width:100px!important}'},
 {id:'phone-target',code:'UI_TARGET_SIZE',target:'.mobile-jump a[href="#palco"]',css:'.mobile-jump a:first-child{min-height:0!important;height:18px!important}'},
 {id:'safe-area',code:'UI_SAFE_AREA',target:'.mobile-jump a[href="#palco"]',css:'.mobile-jump{padding-bottom:3px!important}'},
];

async function gate(editor=EDITOR,{executablePath=process.env.CHROMIUM,selfTest=false}={}){
 const abs=path.resolve(editor);
 if(!fs.statSync(abs).isFile())throw Error('O editor deve ser um arquivo HTML local.');
 const original=fs.readFileSync(abs),url=pathToFileURL(abs).href;
 const browser=await chromium.launch({headless:true,executablePath,args:['--no-sandbox','--disable-background-timer-throttling','--disable-renderer-backgrounding','--disable-backgrounding-occluded-windows']});
 const runs=[],injected=[];
 try{
  for(const profile of PROFILES){
   const s=await opened(browser,url,profile);
   try{
    runs.push(await snapshot(s,profile,'cena'));
    const preview=s.page.locator('#stage-preview');
    if(profile.touch)await preview.tap({timeout:5000});else await preview.click({timeout:5000});
    await s.page.waitForFunction(()=>document.querySelector('.viewport').dataset.mode==='preview',null,{timeout:5000});
    await settled(s.page);
    runs.push(await snapshot(s,profile,'previa'));
   }finally{await s.context.close()}
  }
  if(selfTest){
   const profile=PROFILES[1];
   for(const fault of FAULTS){
    const s=await opened(browser,url,profile);
    try{
     if(fault.css)await s.page.addStyleTag({content:fault.css});
     if(fault.inject)await fault.inject(s.page);
     await settled(s.page);
     const r=await snapshot(s,profile,'regressao');
     const hit=r.findings.some(d=>d.code===fault.code&&d.selector===fault.target);
     injected.push({id:fault.id,expected:fault.code,target:fault.target,detected:hit,findings:r.findings});
    }finally{await s.context.close()}
   }
  }
  const unchanged=original.equals(fs.readFileSync(abs));
  return {
   schema:'mossrail.ui-visual-quality/v1',ok:runs.every(r=>!r.findings.length)&&injected.every(r=>r.detected)&&unchanged,
   browser:browser.version(),html_sha256:crypto.createHash('sha256').update(original).digest('hex'),
   source_unchanged:unchanged,runs,injected,
  };
 }finally{await browser.close()}
}

async function main(argv){
 const options={selfTest:false};let editor=EDITOR;
 for(let i=0;i<argv.length;i++){
  const k=argv[i];
  if(k==='--self-test')options.selfTest=true;
  else if((k==='--editor'||k==='--chromium')&&i+1<argv.length){
   if(k==='--editor')editor=argv[++i];else options.executablePath=argv[++i];
  }else if(k==='--help'){console.log('Uso: node tools/mossrail_ui_visual_quality.cjs [--editor HTML] [--chromium BIN] [--self-test]');return 0}
  else throw Error('Opção inválida: '+k);
 }
 const result=await gate(editor,options);
 console.log(JSON.stringify(result));
 return result.ok?0:1;
}
module.exports={gate,EDITOR,PROFILES,FAULTS};
if(require.main===module)main(process.argv.slice(2)).then(code=>{process.exitCode=code}).catch(error=>{
 console.error(JSON.stringify({ok:false,code:'UI_QUALITY_ENVIRONMENT',message:String(error.message||error)}));
 process.exitCode=2;
});
