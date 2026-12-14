'use strict';
const assert=require('node:assert/strict');
const cp=require('node:child_process');
const crypto=require('node:crypto');
const fs=require('node:fs/promises');
const os=require('node:os');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');
const ROOT=path.resolve(__dirname,'..');

function pack(bytes,mime){
  return {mime,data:bytes.toString('base64'),sha256:crypto.createHash('sha256').update(bytes).digest('hex')};
}
function wav(){
  const body=Buffer.alloc(44+800);
  body.write('RIFF');body.writeUInt32LE(body.length-8,4);body.write('WAVEfmt ',8);
  body.writeUInt32LE(16,16);body.writeUInt16LE(1,20);body.writeUInt16LE(1,22);
  body.writeUInt32LE(8000,24);body.writeUInt32LE(8000,28);body.writeUInt16LE(1,32);
  body.writeUInt16LE(8,34);body.write('data',36);body.writeUInt32LE(800,40);
  body.fill(128,44);
  return body;
}

async function main(){
  const dir=await fs.mkdtemp(path.join(os.tmpdir(),'mossrail-local-media-'));
  let browser;
  try{
    const video=path.join(dir,'fixture.webm');
    // Purely technical silent color frame, not authored or bundled game art.
    const encoded=cp.spawnSync('ffmpeg',['-hide_banner','-loglevel','error','-f','lavfi','-i',
      'color=black:s=16x16:d=0.5','-c:v','libvpx','-threads','1','-an',video],{timeout:10000});
    const videoOK=encoded.status===0;
    const png=await fs.readFile(path.join(ROOT,'demos/studio/art/letras.png'));
    const payload={
      'pt/menu.png':pack(png,'image/png'),
      'pt/cue.wav':pack(wav(),'audio/wav'),
      'pt/scene.webm':pack(videoOK?await fs.readFile(video):Buffer.from('inert'),'video/webm'),
    };
    const source=await fs.readFile(path.join(ROOT,'tools/portable_runtime/localization-media.js'),'utf8');
    const fixture=path.join(dir,'fixture.html');
    await fs.writeFile(fixture,'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"></head>'+
      '<body><main><aside id="existing"></aside></main><script>'+source+'</script></body></html>');
    browser=await chromium.launch({executablePath:process.env.CHROMIUM||'/tmp/mossrail-select-chromium',
                                    headless:true,args:['--no-sandbox']});
    const context=await browser.newContext({offline:true});
    const page=await context.newPage();
    page.setDefaultTimeout(8000);
    const network=[],errors=[];
    page.on('request',r=>{if(/^https?:/.test(r.url())) network.push(r.url());});
    page.on('pageerror',e=>errors.push(String(e)));
    await page.goto(pathToFileURL(fixture).href);
    const first=await page.evaluate(payload=>{
      globalThis.media=MossrailLocalizedMedia.create(document.getElementById('existing'),payload);
      return [media.set('image','pt/menu.png'),media.set('audio','pt/cue.wav'),media.set('video','pt/scene.webm')];
    },payload);
    assert.deepEqual(first.map(({kind,path,available,sha256})=>[kind,path,available,sha256]),[
      ['image','pt/menu.png',true,payload['pt/menu.png'].sha256],
      ['audio','pt/cue.wav',true,payload['pt/cue.wav'].sha256],
      ['video','pt/scene.webm',true,payload['pt/scene.webm'].sha256],
    ]);
    const container=page.locator('#existing');
    await page.waitForFunction(()=>document.querySelector('#existing img')?.naturalWidth>0 &&
      document.querySelector('#existing audio')?.readyState>=1);
    assert.equal(await container.getByRole('img',{name:'Imagem localizada'}).count(),1);
    for(const kind of ['audio','video']){
      assert.deepEqual(await container.locator(kind).evaluate(e=>[e.controls,e.autoplay,e.paused]),
                       [true,false,true]);
    }
    if(videoOK){
      await page.waitForFunction(()=>document.querySelector('#existing video')?.videoWidth===16);
    }
    const state=await page.evaluate(()=>media.inspect());
    assert.equal(state[0].status,'ready');
    assert.equal(state[1].status,'ready');
    assert.equal(state[2].status,videoOK?'ready':'error');
    const stale=await page.evaluate(()=>[
      media.set('audio','pt/menu.png'),
      media.set('image','https://example.invalid/remote.png'),
      media.set('video',null),
    ]);
    assert.deepEqual(stale,[
      {kind:'audio',path:'pt/menu.png',available:false,status:'missing'},
      {kind:'image',path:null,available:false,status:'missing'},
      {kind:'video',path:null,available:false,status:'missing'}
    ]);
    assert.equal(await container.locator('img,audio,video').count(),0);
    assert.deepEqual(await page.evaluate(()=>media.inspect()),[stale[1],stale[0],stale[2]]);
    const security=await page.evaluate(payload=>{
      const img=payload['pt/menu.png'];
      let invalid=0;
      for(const catalog of [{'../pt/menu.png':img},{'pt/menu.svg':{...img,mime:'image/svg+xml'}},
                            {'pt/menu.png':{...img,data:'AAAAAA=\n'}}]){
        try{MossrailLocalizedMedia.create(document,catalog);}catch{++invalid;}
      }
      return invalid;
    },payload);
    assert.equal(security,3);
    assert.deepEqual(network,[]);
    assert.deepEqual(errors,[]);
    console.log('Localização de mídia: PNG real, WAV silencioso de teste, '+(videoOK?'WebM decodificado':'erro de vídeo contido')+
                ', controles sem autoplay, remoção por ausência e zero HTTP no Chromium offline.');
  } finally {
    if(browser) await browser.close();
    await fs.rm(dir,{recursive:true,force:true});
  }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
