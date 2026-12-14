'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'..');

function sandboxHtml(){
 const scripts=path.join(root,'tools');
 let html=fs.readFileSync(path.join(scripts,'scene-editor.html'),'utf8');
 if(html.includes("id:'mr-geometry'"))return html;
 const inject=(find,replace)=>{
  assert(html.includes(find),'Expected editor attachment: '+find);
  html=html.replace(find,()=>replace);
 };
 const prelude=fs.readFileSync(path.join(scripts,'editor-scene-geometry.js'),'utf8');
 const css=fs.readFileSync(path.join(scripts,'editor-scene-geometry.css'),'utf8');
 inject('</head>', '<style>'+css+'</style><script>'+prelude+'</script></head>');
 const validation='const out=resolve(next);if(raw.visual)next.visual=cleanVisual(raw.visual,out.table);';
 inject(validation,validation+'if(raw.editor_geometry!==undefined)next.editor_geometry=MossrailSceneGeometry.clean(raw.editor_geometry);');
 inject('renderArt(preview);','renderArt(preview);if(!previewing)MossrailSceneGeometry.draw(g,screenX,screenY);');
 const boot='recalc();refresh();new ResizeObserver(resize).observe(c);resize();fit();';
 inject(boot,'MossrailSceneGeometry.mount({canvas:c,read:()=>doc.editor_geometry,worldAt,paint,preview:()=>previewing,commit:(value,label)=>commit(()=>{doc.editor_geometry=value},label)});'+boot);
 return html;
}
async function main(){
 const temp=fs.mkdtempSync(path.join(os.tmpdir(),'mr-scene-geometry-'));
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
  const math=await page.evaluate(()=>{
   const m=MossrailSceneGeometry,s=m.curve([[0,0],[8,0],[8,4]],true);
   return {distance:m.distance([0,0],[3,4]),count:s.length,first:s[0],last:s.at(-1),
           length:m.length(m.curve([[0,0],[3,4]]))};
  });
  assert.deepEqual(math,{distance:5,count:73,first:[0,0],last:[0,0],length:5});
  const exportScene=async()=>{
   const [d]=await Promise.all([page.waitForEvent('download'),page.locator('#export').click()]);
   return JSON.parse(fs.readFileSync(await d.path(),'utf8'));
  };
  const createdThread=async(mode)=>{
   await page.locator('#mr-geo-mode').selectOption(mode);
  };
  const place=async (x,y)=>{
   await page.locator('#mr-geo-x').fill(String(x));
   await page.locator('#mr-geo-y').fill(String(y));
   await page.locator('#mr-geo-add').click();
  };
  const open=async()=>{
   await page.getByText('Ferramentas',{exact:true}).click();
   await page.locator('#mr-geometry-open').click();
   await page.locator('#mr-geometry').waitFor({state:'visible'});
  };
  const base=await exportScene();
  await open();
  await place(0,0);await place(3,4);
  assert.match(await page.locator('#mr-geo-info').textContent(),/Distância: 5 u/);
  await page.locator('#mr-geo-reset').click();
  const c=await page.locator('#canvas').boundingBox();
  await page.mouse.click(c.x+c.width-70,c.y+c.height-42);
  await page.mouse.click(c.x+c.width-25,c.y+c.height-42);
  assert.match(await page.locator('#mr-geo-info').textContent(),/Distância: .+ u \(2 pontos\)/);
  await createdThread('splines');
  await place(0,0);await place(12,0);await place(12,8);
  await page.locator('#mr-geo-closed').check();
  await page.locator('#mr-geo-label').fill('Trilha de teste');
  await page.locator('#mr-geo-save').click();
  await createdThread('volumes');
  await place(9,15);await place(0,0);
  assert.match(await page.locator('#mr-geo-info').textContent(),/Área 2D: 135 u²/);
  await page.locator('#mr-geo-label').fill('Área de encontro');
  await page.locator('#mr-geo-save').click();

  let authored=await exportScene();
  assert.deepEqual(authored.nodes,base.nodes);
  assert.deepEqual(authored.editor_geometry,{
    version:1,splines:[{id:'spline-1',label:'Trilha de teste',closed:true,points:[[0,0],[12,0],[12,8]]}],
    volumes:[{id:'volume-1',label:'Área de encontro',min:[0,0],max:[9,15]}]
  });
  await page.reload();
  assert.deepEqual((await exportScene()).editor_geometry,authored.editor_geometry);
  await open();
  await createdThread('splines');
  await page.locator('#mr-geo-library').selectOption('spline-1');
  await page.locator('#mr-geo-delete').click();
  await page.locator('#undo').click();
  assert.deepEqual((await exportScene()).editor_geometry,authored.editor_geometry);
  await page.locator('#redo').click();
  assert.equal((await exportScene()).editor_geometry.splines.length,0);
  await page.locator('#mr-geo-close').click();

  const input=page.locator('#file');
  const setFile=async value=>input.setInputFiles({name:'geometry.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(value))});
  await setFile(authored);
  await page.waitForFunction(()=>document.getElementById('status').textContent.includes('geometry.json'));
  assert.deepEqual((await exportScene()).editor_geometry,authored.editor_geometry);
  const bad=structuredClone(authored);
  bad.editor_geometry.volumes[0].max=[0,0];
  await setFile(bad);
  await page.waitForFunction(()=>document.getElementById('status').textContent.includes('positivas'));
  assert.deepEqual((await exportScene()).editor_geometry,authored.editor_geometry);
  assert.deepEqual(errors,[]);
  console.log('Scene geometry Chromium: ruler + pointer/coordinates + spline + volume + export/reload/import/undo PASS');
 }finally{
  if(browser)await browser.close();
  fs.rmSync(temp,{recursive:true,force:true});
 }
}
main().catch(e=>{console.error(e);process.exitCode=1});
