"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const {chromium}=require("playwright");
const root=path.resolve(__dirname,"..");
(async()=>{
 const bow=await chromium.launch({executablePath:process.env.MOSSRAIL_CHROMIUM,headless:true,args:["--no-sandbox"]});
 try{
  const page=await bow.newPage();
  const types={'.html':'text/html','.css':'text/css','.png':'image/png','.js':'application/javascript','.json':'application/json'};
  await page.route("https://moss.test/**",r=>{
    const u=new URL(r.request().url());const f=path.join(root,u.pathname);
    if(!f.startsWith(root+path.sep)||!fs.existsSync(f))return r.abort();
    const allowed=u.pathname.startsWith('/tools/creative-studio/')||u.pathname.startsWith('/fixtures/studio-grade/creative-core/');
    return allowed?r.fulfill({path:f,contentType:types[path.extname(f)]}):r.abort();
  });
  await page.goto("https://moss.test/tools/creative-studio/workbench.html");
  await page.locator("#files").setInputFiles(process.argv[2]);await page.waitForFunction(()=>window.mossWorkbenchFrame?.w===12);
  const r=JSON.parse(fs.readFileSync(process.argv[2],"utf8")).documents.actor.rgba;
  assert.deepEqual(await page.evaluate(()=>window.mossWorkbenchFrame.rgba),r);
 }finally{await bow.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
