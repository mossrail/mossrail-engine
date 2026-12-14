'use strict';
const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const {resolve}=require('node:path');
const {chromium}=require('playwright');
(async()=>{
 const b=await chromium.launch({executablePath:process.env.CHROMIUM||undefined,args:['--no-sandbox','--disable-gpu','--no-zygote']});
 try{
  const p=await b.newPage({offline:true,viewport:{width:1280,height:850}}),errors=[];
  p.on('pageerror',e=>errors.push(e.message));
  const main=pathToFileURL(resolve('tools/scene-editor.html')).href;
  await p.goto(main);
  await p.locator('#root').click();
  const name=await p.locator('#id').inputValue();
  const tool=p.locator('.file-menu summary').getByText('Ferramentas',{exact:true});
  await tool.click();
  await p.locator('#scene-open-space').click();
  await p.waitForURL('**/scene-space-editor.html');
  await p.locator('a[href="scene-editor.html"]').click();
  await p.waitForURL(main);
  assert.equal(await p.locator('#id').inputValue(),name);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({offline_navigation_to_spatial_editor:true,preserves_2d_autosave:true}));
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
