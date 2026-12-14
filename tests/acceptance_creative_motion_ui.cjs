"use strict";
const assert=require("node:assert/strict"), fs=require("node:fs/promises"), path=require("node:path");
const {chromium}=require("playwright");
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.MOSSRAIL_CHROMIUM,headless:true,args:["--no-sandbox"]});
 try{
  const page=await browser.newPage({acceptDownloads:true}); await page.route("https://moss.test/",r=>r.fulfill({path:path.resolve(__dirname,"../tools/creative-studio/motion-graph.html")}));
  await page.goto("https://moss.test/");await page.locator("#file").setInputFiles(process.argv[2]);await page.locator("#keys button").nth(1).click();
  await page.locator("#time").fill("0.45");await page.locator("#apply").click();
  assert.match(await page.locator("#keys").innerText(),/0.450 s/);assert.equal(await page.locator("#graph path").count(),4);
  const download=page.waitForEvent("download");await page.locator("#save").click();let a=await download;
  let doc=JSON.parse(await fs.readFile(await a.path(),"utf8"));assert.equal(doc.clips.walk.curves.Hip.translation[1][0],.45);
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
