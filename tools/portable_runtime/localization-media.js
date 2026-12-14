/* Localized media uses only assets already packaged inside the offline page. */
(function(scope){
  'use strict';

  const KINDS=Object.freeze(['image','audio','video']);
  const MIME=Object.freeze({
    image:'image/png',audio:'audio/wav',video:'video/webm',
  });
  const LABELS=Object.freeze({image:'Imagem localizada',audio:'Áudio localizado',video:'Vídeo localizado'});
  const MAX_ITEMS=128, MAX_BYTES=8*1024*1024, MAX_BASE64=4*Math.ceil(MAX_BYTES/3);
  const MIME_EXT=Object.freeze({'image/png':'.png','audio/wav':'.wav','video/webm':'.webm'});
  const HASH=/^[a-f0-9]{64}$/;
  const BASE64=/^[A-Za-z0-9+/]+={0,2}$/;
  const ID='mossrail-localized-media';

  function pathName(value){
    return typeof value==='string' && value.length>0 && value.length<=512 &&
      value.split('/').every(part=>part.length>0 && part.length<=180 && !part.startsWith('.') &&
        !/[\u0000-\u001f\u007f-\u009f\\:?#]/u.test(part));
  }
  function record(value){return value!==null && typeof value==='object' && !Array.isArray(value);}

  function create(host,payload) {
    const isDocument=host?.nodeType===9;
    const doc=isDocument?host:host?.ownerDocument;
    if(!doc || typeof doc.createElement!=='function' || (host.nodeType!==9 && host.nodeType!==1))
      throw new TypeError('Contêiner de mídia localizada indisponível.');
    if(!record(payload)) throw new TypeError('Catálogo de mídia localizada inválido.');
    const catalog=new Map();
    let count=0,total=0;
    for(const path of Object.keys(payload)){
      const entry=payload[path];
      if(++count>MAX_ITEMS || !pathName(path) || !record(entry) ||
         !Object.hasOwn(MIME_EXT,entry.mime) || !path.toLowerCase().endsWith(MIME_EXT[entry.mime]) ||
         typeof entry.sha256!=='string' || entry.sha256.length!==64 || !HASH.test(entry.sha256) ||
         typeof entry.data!=='string' || entry.data.length>MAX_BASE64 || entry.data.length%4 ||
         BASE64.exec(entry.data)?.[0]!==entry.data) throw new TypeError('Entrada de mídia localizada inválida.');
      const padding=entry.data.endsWith('==')?2:entry.data.endsWith('=')?1:0;
      total+=entry.data.length/4*3-padding;
      if(total>MAX_BYTES) throw new TypeError('Catálogo de mídia localizada excede o limite.');
      catalog.set(path,Object.freeze({mime:entry.mime,data:entry.data,sha256:entry.sha256}));
    }

    let root=isDocument?doc.getElementById(ID):host;
    if(!root){
      root=doc.createElement('section');root.id=ID;
      const target=doc.querySelector('main')||doc.body;
      if(!target) throw new Error('Interface de mídia localizada indisponível.');
      target.append(root);
    }
    root.setAttribute('aria-label','Mídia localizada');
    const active=new Map();
    const observations=new Map();

    function remove(kind){
      const el=active.get(kind);
      if(!el) return;
      active.delete(kind);
      if(kind!=='image') el.pause();
      el.removeAttribute('src');
      el.remove();
      if(kind!=='image') el.load();
    }
    function set(kind,path){
      if(!KINDS.includes(kind)) throw new TypeError('Tipo de mídia localizada indisponível.');
      const selected=pathName(path)?catalog.get(path):undefined;
      const valid=selected && MIME[kind]===selected.mime;
      if(!valid){
        remove(kind);
        const observed={kind,path:pathName(path)?path:null,available:false,status:'missing'};
        observations.set(kind,observed);
        return {...observed};
      }
      const prior=observations.get(kind);
      if(prior?.path===path && active.has(kind)) return {...prior};
      remove(kind);
      const el=doc.createElement(kind==='image'?'img':kind);
      el.dataset.mossrailLocalizedKind=kind;
      el.style.maxWidth='100%';
      if(kind==='image'){
        el.alt=LABELS[kind];
        el.decoding='async';
      } else {
        el.controls=true;
        el.autoplay=false;
        el.preload='metadata';
        el.setAttribute('aria-label',LABELS[kind]);
        if(kind==='video') el.playsInline=true;
      }
      const observed={kind,path,available:true,status:'selected',mime:selected.mime,sha256:selected.sha256};
      observations.set(kind,observed);
      active.set(kind,el);
      const update=status=>{if(active.get(kind)===el) observed.status=status;};
      el.addEventListener(kind==='image'?'load':'loadedmetadata',()=>update('ready'),{once:true});
      el.addEventListener('error',()=>update('error'),{once:true});
      el.src='data:'+selected.mime+';base64,'+selected.data;
      root.append(el);
      return {...observed};
    }
    const inspect=()=>KINDS.filter(kind=>observations.has(kind)).map(kind=>({...observations.get(kind)}));
    return Object.freeze({set,inspect,element:root});
  }
  scope.MossrailLocalizedMedia=Object.freeze({create});
})(globalThis);
