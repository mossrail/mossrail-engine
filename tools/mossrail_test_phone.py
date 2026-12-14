"""Create an offline phone witness from a prebuilt, pinned Mossrail WASM game."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import secrets

from mossrail_document import decode,encode,fail

JS=r"""
(() => {
  const cfg=JSON.parse(document.getElementById('mossrail-qa-config').textContent);
  const panel=document.createElement('section');
  panel.style.cssText='margin:.7rem auto;max-width:36rem;padding:.8rem;border:1px solid #536269';
  panel.setAttribute('aria-label','Teste offline do celular');
  const message=document.createElement('output');
  message.setAttribute('aria-live','polite');
  const button=document.createElement('button');
  button.type='button';button.textContent='Salvar resultado';button.disabled=true;
  panel.append(message,document.createElement('br'),button);
  document.body.append(panel);
  const tests={};
  let watch=null;
  const direction=()=>innerWidth>innerHeight?'landscape':'portrait';
  const data=()=>globalThis.OficinaPortable?.state()?.entities?.find(e=>e.id==='player');
  function update(){
    const pending=['portrait','landscape'].filter(n=>!tests[n]);
    message.textContent=!pending.length
      ?'Deslocamento por toque confirmado nas duas orientações. Salve o resultado.'
      :('Segure a seta da direita '+(pending[0]==='portrait'?'com o celular em pé.':'com o celular deitado.'));
    button.disabled=!!pending.length;
  }
  document.addEventListener('pointerdown',ev=>{
    if(!ev.isTrusted || ev.pointerType!=='touch' || !ev.target.closest?.('button[data-key="2"]'))return;
    const player=data();
    const d=direction();
    if(!player || tests[d])return;
    watch={d,start:player.pivot[0],frame:OficinaPortable.frame(),expiry:performance.now()+2500};
  },true);
  function track(){
    if(watch){
      if(performance.now()>watch.expiry || direction()!==watch.d)watch=null;
      else {
        const p=data();
        if(p && p.pivot[0]>watch.start+2 && OficinaPortable.frame()>watch.frame){
          tests[watch.d]={viewport:[innerWidth,innerHeight],trusted_touch:true,
            frame_before:watch.frame,frame_after:OficinaPortable.frame(),horizontal_delta:p.pivot[0]-watch.start};
          watch=null;update();
        }
      }
    }
    requestAnimationFrame(track);
  }
  button.addEventListener('click',()=>{
    if(button.disabled)return;
    const blob=new Blob([JSON.stringify({schema:'mossrail.browser-phone-witness/v1',...cfg,tests},null,2)+'
'],
                       {type:'application/json'});
    const url=URL.createObjectURL(blob), link=document.createElement('a');
    link.href=url;link.download='Mossrail-resultado-celular.json';
    link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  });
  update();requestAnimationFrame(track);
})();
"""


def package(base,out,challenge=None):
    base,out=Path(base),Path(out)
    source=(base/"index.html").read_bytes()
    metadata=decode((base/"IDENTIDADE.json").read_bytes())
    source_sha=sha256(source).hexdigest()
    if not (source_sha==metadata.get("index_sha256") and
            re.fullmatch(r"[a-f0-9]{64}",metadata.get("wasm_sha256","")) and
            source.count(b"</body>")==1 and len(source)<=4*1024**2):
        fail("MR_TEST_PHONE_PACKAGE","Phone witness needs the exact pinned standalone game and a safe size.")
    challenge=challenge or secrets.token_hex(12)
    if not re.fullmatch(r"[a-f0-9]{24}",challenge):
        fail("MR_TEST_PHONE_PACKAGE","Expected a bounded test challenge.")
    config={"challenge":challenge,"game_sha256":source_sha,"wasm_sha256":metadata["wasm_sha256"],
            "probe_sha256":sha256(JS.encode()).hexdigest()}
    inject=(b'<script id="mossrail-qa-config" type="application/json">'+encode(config)+b'</script>\n'
            +b'<script>'+JS.encode("utf8")+b'</script>\n')
    data=source.replace(b"</body>",inject+b"</body>",1)
    with out.open("xb") as f:
        f.write(data)
    return {**config,"artifact_sha256":sha256(data).hexdigest(),"bytes":len(data),
            "physical_device_tested":False}


def verify(raw, expected):
    if type(raw) is not bytes or len(raw)>32768:
        fail("MR_TEST_PHONE_RECEIPT","Invalid receipt size.")
    doc=decode(raw)
    keys={"challenge","game_sha256","wasm_sha256","probe_sha256"}
    if not (type(doc) is dict and doc.keys()==keys|{"schema","tests"}
            and doc["schema"]=="mossrail.browser-phone-witness/v1" and
            all(doc[k]==expected[k] for k in keys) and type(doc["tests"]) is dict and
            doc["tests"].keys()=={"portrait","landscape"}):
        fail("MR_TEST_PHONE_RECEIPT","Phone witness does not match the issued game and challenge.")
    for direction,row in doc["tests"].items():
        fields={"viewport","trusted_touch","frame_before","frame_after","horizontal_delta"}
        if not (type(row) is dict and row.keys()==fields and row["trusted_touch"] is True and
                type(row["viewport"]) is list and len(row["viewport"])==2 and
                all(type(v) is int and 1<=v<=8192 for v in row["viewport"]) and
                (row["viewport"][0]>row["viewport"][1])==(direction=="landscape") and
                type(row["horizontal_delta"]) in (int,float) and 2<row["horizontal_delta"]<=512 and
                all(type(row[k]) is int and 0<=row[k]<=2**31-1 for k in ("frame_before","frame_after")) and
                row["frame_after"]>row["frame_before"]):
            fail("MR_TEST_PHONE_RECEIPT","Missing trusted touch, progress, or viewport evidence.")
    return {"valid_browser_receipt":True,"physical_device_attested":False,"scope":"manual browser witness",
            "orientations":["portrait","landscape"]}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--base",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    print(json.dumps(package(args.base,args.out),ensure_ascii=False))
