'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'..');

function sandboxHtml(){
 const steps=path.join(root,'tools');
 let html=fs.readFileSync(path.join(steps,'scene-editor.html'),'utf8');
 if(html.includes('globalThis.MossrailSceneTerrain=Object.freeze')) return html;
 assert(!process.argv.includes('--require-integrated'),'Terrain is not embedded in scene-editor.html');
 const source=fs.readFileSync(path.join(steps,'editor-scene-terrain.js'),'utf8');
 const css=fs.readFileSync(path.join(steps,'editor-scene-terrain.css'),'utf8');
 html=html.replace('</head>',()=>'<style>'+css+'</style><script>'+source+'</script></head>');
 const boot='recalc();refresh();new ResizeObserver(resize).observe(c);resize();fit();';
 assert(html.includes(boot));
 return html.replace(boot,()=> 'MossrailSceneTerrain.mount({read:()=>doc.visual?.map,commit:(map,label)=>commit(()=>{art().map=map},label)});'+boot);
}

async function main(){
 const temp=fs.mkdtempSync(path.join(os.tmpdir(),'mr-scene-terrain-'));
 const target=path.join(temp,'editor.html');
 fs.writeFileSync(target,sandboxHtml());
 const binary=process.env.OFICINA_CHROMIUM||process.env.CHROMIUM||
       (fs.existsSync('/tmp/oficina-editor-chromium/chromium')?'/tmp/oficina-editor-chromium/chromium':undefined);
 let browser;
 try{
  browser=await chromium.launch({executablePath:binary,args:['--no-sandbox','--disable-dev-shm-usage','--disable-gpu','--no-zygote']});
  const page=await browser.newPage({viewport:{width:1420,height:840},acceptDownloads:true});
  page.setDefaultTimeout(10000);
  const errors=[];page.on('pageerror',e=>errors.push(String(e)));
  await page.goto(pathToFileURL(target).href);
  const get=id=>page.locator('#'+id);
  const open=async()=>{
   await page.getByText('Assets',{exact:true}).first().click();
   await get('mr-terrain-open').click();
   await get('mr-terrain-dialog').waitFor({state:'visible'});
  };
  const close=async()=>{
   await get('mr-terrain-close').click();
   await get('mr-terrain-dialog').waitFor({state:'hidden'});
  };
  const status=()=>get('mr-terrain-status').textContent();
  const exportScene=async()=>{
   const [d]=await Promise.all([page.waitForEvent('download'),get('export').click()]);
   return JSON.parse(fs.readFileSync(await d.path(),'utf8'));
  };
  const base=await exportScene();
  const region=await page.evaluate(()=>{
   const src={tile:8,rows:['..A','A.A','A..'],palette:{A:'#999999'}},
    o=MossrailSceneTerrain.flood(src,0,0,'A');
   return {n:o.cells,rows:o.map.rows,src:src.rows};
  });
  assert.deepEqual(region,{n:5,rows:['AAA','AAA','AAA'],src:['..A','A.A','A..']});
  await open();
  await get('mr-terrain-cols').fill('4');
  await get('mr-terrain-rows').fill('3');
  await get('mr-terrain-tile').fill('12');
  await get('mr-terrain-apply').click();
  assert.equal(await status(),'Grade de terreno criada.');
  await close();
  let blank=await exportScene();
  assert.deepEqual(blank.visual.map,{tile:12,rows:['....','....','....'],palette:{'#':'#77836e'}});
  assert.deepEqual(blank.nodes,base.nodes);

  await open();
  await get('mr-terrain-key').fill('A');
  await get('mr-terrain-color').fill('#102030');
  await get('mr-terrain-color-set').click();
  await get('mr-terrain-fill-brush').selectOption('A');
  await get('mr-terrain-fill').click();
  assert.equal(await status(),'12 tiles preenchidos.');
  await get('mr-terrain-cols').fill('3');
  await get('mr-terrain-apply').click();
  assert.match(await status(),/corte remove tiles/);
  await get('mr-terrain-crop').check();
  await get('mr-terrain-apply').click();
  assert.equal(await status(),'Grade de terreno atualizada.');
  await get('mr-terrain-colors').selectOption('A');
  await get('mr-terrain-color-remove').click();
  assert.match(await status(),/ainda pinta/);
  await close();
  let painted=await exportScene();
  assert.deepEqual(painted.visual.map,{tile:12,rows:['AAA','AAA','AAA'],
                                      palette:{'#':'#77836e',A:'#102030'}});
  await get('undo').click();
  assert.deepEqual((await exportScene()).visual.map.rows,['AAAA','AAAA','AAAA']);
  await get('redo').click();
  assert.deepEqual((await exportScene()).visual.map.rows,['AAA','AAA','AAA']);

  painted.visual.camera={x:24,y:18,width:72,height:72};
  await get('file').setInputFiles({name:'terrain-scene.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(painted))});
  await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('terrain-scene.json'));
  await get('fit-art').click();
  await get('paint-map').click();
  assert(await get('map-brush').isVisible());
  await get('map-brush').selectOption('#');
  const c=await get('canvas').boundingBox();
  const cover=await get('canvas').evaluate(el=>el.parentElement.hasAttribute('data-camera-fill'));
  const fit=cover?Math.max(c.width/72,c.height/72):Math.min((c.width-28)/72,(c.height-28)/72);
  const scale=Math.max(.2,Math.min(6,fit));
  await page.mouse.click(c.x+c.width/2+(6-24)*scale,c.y+c.height/2+(6-18)*scale);
  assert.deepEqual((await exportScene()).visual.map.rows,['#AA','AAA','AAA']);
  await page.reload();
  assert.deepEqual((await exportScene()).visual.map.rows,['#AA','AAA','AAA']);

  // Import the existing standalone map contract, then extend without touching originals.
  await get('map-file').setInputFiles({name:'terrain-map.json',mimeType:'application/json',
   buffer:Buffer.from(JSON.stringify({tile:8,rows:['A.','.A'],palette:{A:'#222333'}}))});
  await page.waitForFunction(()=>document.querySelector('#status').textContent==='Mapa importado.');
  await open();
  assert.equal(await get('mr-terrain-tile').inputValue(),'8');
  await get('mr-terrain-cols').fill('3');
  await get('mr-terrain-apply').click();
  await close();
  assert.deepEqual((await exportScene()).visual.map,{tile:8,rows:['A..','.A.'],palette:{A:'#222333'}});
  assert.deepEqual(errors,[]);
  console.log('Scene terrain Chromium: create, palette, bucket, crop guard, real tile brush, undo/reload and standalone map import PASS');
 }finally{
  if(browser)await browser.close();
  fs.rmSync(temp,{recursive:true,force:true});
 }
}
main().catch(e=>{console.error(e);process.exitCode=1});
