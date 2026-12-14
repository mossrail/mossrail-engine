const assert=require('node:assert/strict');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');

async function main(){
 const [input,output]=process.argv.slice(2);
 const browser=await chromium.launch({executablePath:process.env.OFICINA_CHROMIUM||undefined,args:['--no-sandbox']});
 try{
  for(const [width,height,touch] of [[1280,800,false],[844,390,true]]){
   const page=await browser.newPage({viewport:{width,height},isMobile:touch,hasTouch:touch,acceptDownloads:true});
   page.setDefaultTimeout(8000);
   const use=locator=>touch?locator.tap():locator.click();
   const errors=[];
   page.on('pageerror',e=>errors.push(String(e)));
   await page.goto(pathToFileURL(path.resolve(__dirname,'../tools/scene-editor.html')).href);
   await page.locator('#file').setInputFiles(input);
   const animal=page.locator('[data-node="Onça"]');
   await use(animal);
   assert.equal(await page.locator('#x').inputValue(),'137');
   assert.equal(await page.locator('#collider-w').inputValue(),'16');
   const edit=async (id,value)=>{const input=page.locator(id);await input.fill(value);await input.press('Tab');};
   await edit('#collider-w','0');
   await page.locator('#status.error').waitFor({state:'attached'});
   assert.equal(await page.locator('#collider-w').inputValue(),'16');
   await use(page.locator('#collider-remove'));
   assert(await page.locator('#collider-add').isVisible());
   await use(page.locator('#collider-add'));
   assert.equal(await page.locator('#collider-mask').inputValue(),'4294967295');
   await use(page.locator('#collider-undo'));
   assert(await page.locator('#collider-add').isVisible());
   await use(page.locator('#undo'));
   assert.equal(await page.locator('#collider-mask').inputValue(),'1');
   await edit('#collider-x','4');
   await edit('#collider-w','20');
   await edit('#collider-layer','4');
   await edit('#collider-mask','3');

   await page.locator('#sx').fill('0');
   await page.locator('#sx').press('Tab');
   await page.locator('#status.error').waitFor({state:'attached'});
   assert.equal(await page.locator('#sx').inputValue(),'1');
   await page.locator('#x').fill('160');
   await page.locator('#x').press('Tab');
   await page.reload();
   assert.equal(await page.locator('#x').inputValue(),'160');
   assert.equal(await page.locator('#collider-world').textContent(),'[164 · 170 · 20 · 25]');
   assert.equal(await page.locator('#collider-mask').inputValue(),'3');
   const [download]=await Promise.all([page.waitForEvent('download'),use(page.locator('#export'))]);
   await download.saveAs(touch?output.replace(/\.json$/,'-landscape.json'):output);
   assert.deepEqual(errors,[]);
   await page.close();
  }
 }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1});
