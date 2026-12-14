'use strict';
const e=id=>document.getElementById(id);
let model=null,last=null;
const status=x=>e('status').textContent=x;
function paint(){
  const r=model.evaluate(),canvas=e('view');canvas.width=r.w;canvas.height=r.h;
  canvas.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(r.rgba),r.w,r.h),0,0);
  last=r;status('Prévia pronta');
}
const safe=fn=>()=>{try{if(!model)throw Error('Abra um documento primeiro.');fn();}catch(e){status(e.message);}};
e('open').addEventListener('change',async()=>{
  try{
    const file=e('open').files[0];if(!file||file.size>1048576)throw Error('Documento fora do limite.');
    model=new MossCreative.Studio(JSON.parse(await file.text()));e('workspace').value=model.state().workspace;paint();
  }catch(e){status(e.message);}
});
e('workspace').onchange=safe(()=>{
  const workspace=e('workspace').value, doc=model.state().documents;
  const active=Object.keys(doc).find(k=>doc[k].type===(workspace==='2d'?'MossCanvas':'MossGraph'));
  model.transact([{op:'workspace',workspace,active}]);paint();
});
e('edit').onclick=safe(()=>{
  const doc=model.state().documents,active=Object.keys(doc).find(k=>doc[k].type==='MossCanvas');
  const hex=e('color').value.slice(1),rgba=(hex.match(/../g)||[]).map(k=>parseInt(k,16));rgba.push(255);
  model.transact([{op:'pixel',doc:active,x:Number(e('x').value),y:Number(e('y').value),rgba}]);paint();
});
e('undo').onclick=safe(()=>{model.undo();e('workspace').value=model.state().workspace;paint();});
e('redo').onclick=safe(()=>{model.redo();e('workspace').value=model.state().workspace;paint();});
e('gpu').onclick=safe(()=>{const r=MossGpuPresent(last);e('view').dataset.gpu=r.available?'verified':'unavailable';status(r.available?'WebGL executado':'WebGL indisponível');});
globalThis.mossDocumentPreview=()=>last&&({state:model.serialized(),width:last.w,height:last.h,
  rgba:Array.from(last.rgba),visible:Array.from(e('view').getContext('2d').getImageData(0,0,last.w,last.h).data),
  evaluation:last.stats});
globalThis.mossDocumentGpu=()=>MossGpuPresent(last);
