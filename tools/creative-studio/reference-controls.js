'use strict';
const drawLegacy=draw;
let zoom=100,assetFilter='all',favor=false,playTimer=null;
const favorites=new Set();
const pretty={'actor-layer':'Ator (Jogador)','badge-layer':'Aliado','plane':'Ator (Jogador) · plano','badge-place':'Aliado · badge-place','comp':'Composição'};
function treeFilter(){
  const q=el('tree-search').value.trim().toLowerCase();
  for(const row of el('tree').children)row.hidden=q&&!row.textContent.toLowerCase().includes(q);
}
function assetFilterNow(){
  const q=el('asset-search').value.trim().toLowerCase();
  for(const x of el('asset-grid').children){const n=x.dataset.name||'';
    x.hidden=!!((q&&!x.textContent.toLowerCase().includes(q))||(favor&&!favorites.has(n))||
      (assetFilter==='scene'&&n!=='scene')||(assetFilter==='sprite'&&n==='scene'));
  }
}
draw=function(){
  drawLegacy();const model=m();
  el('execute').disabled=el('download').disabled=el('play').disabled=!model;
  el('first-frame').disabled=el('next-frame').disabled=!model;
  if(!model)return;
  const {s,doc}=rx(),node=selectNode();
  text('save-state','◈ Documento local');
  const transformKeys=['rx','ry','rz','sx','sy','sz'];
  const plane=doc.type!=='MossCanvas'&&['plane3d','move'].includes(node?.kind);
  el('rotation').hidden=el('scaling').hidden=!plane;
  for(const k of transformKeys){el(k).disabled=!plane;el(k).value=node?.[k]??(k[0]==='s'?100:0);}
  el('apply').onclick=guarded(()=>{
    const {doc}=rx(),x=+el('x').value,y=+el('y').value;
    if(doc.type==='MossCanvas')pixel(x,y);
    else fields({x,y,z:+el('z').value,...Object.fromEntries(transformKeys.map(k=>[k,+el(k).value]))});
  });
  text('entity-title',doc.type==='MossCanvas'?(s.active==='actor'?'Ator (Jogador)':s.active):(pretty[selected]||selected));
  const list=el('tree');
  const header=mk('li','▾ Cena Principal');header.className='group-label';list.prepend(header);
  for(const b of list.querySelectorAll('.child button')){
    const code=b.textContent.substring(2);b.setAttribute('aria-label',code);
    if(pretty[code])b.textContent='◈ '+pretty[code];
  }
  el('gizmo').parentElement.style.setProperty('--gizmo-left',node&&typeof node.x==='number'?`${Math.min(67,Math.max(20,35+node.x*.5))}%`:'40%');
  el('gizmo').parentElement.style.setProperty('--gizmo-top',node&&typeof node.y==='number'?`${Math.min(49,Math.max(16,25+node.y*.6))}%`:'30%');
  treeFilter();
  const ss=el('inspector-strip');ss.replaceChildren();
  Array.from(el('asset-grid').children).forEach(b=>{
    const n=b.querySelector('span')?.textContent||'';
    b.dataset.name=n;
    b.title='Clique para abrir. Alt+clique para alternar favorito.';
    const click=b.onclick;b.onclick=e=>{
      if(!e.altKey){click();return;}
      if(favorites.has(n))favorites.delete(n);else favorites.add(n);
      text('status',favorites.has(n)?`${n} favorito.`:`${n} removido dos favoritos.`);
      assetFilterNow();
    };
    if(n==='actor')b.querySelector('span').textContent='ator.png';
    if(n==='badge')b.querySelector('span').textContent='aliado.png';
    if(n==='actor'||n==='badge'){
      const original=b.querySelector('canvas'),c=mk('canvas');c.width=original.width;c.height=original.height;
      c.getContext('2d').drawImage(original,0,0);ss.append(c);
    }
  });
  for(const n of ['scene','background']){
    const b=mk('button');b.dataset.name='scene';
    if(n==='background'){const img=mk('img');img.src='reference-forest.png';img.alt='';img.className='asset-thumb';b.append(img,mk('span','bosque.png'));b.onclick=()=>{el('world-backdrop').hidden=!el('world-backdrop').hidden;};}
    else{b.append(mk('span','▣'),mk('span','Cena'));b.onclick=guarded(()=>workspace('hybrid'));}
    el('asset-grid').append(b);
  }
  assetFilterNow();
  text('event-list',sheets[current].labels.map((label,i)=>label?`Rev. ${i} · ${label}`:'').filter(Boolean).join('\n')||'Ainda não há eventos de edição.');
};
function section(id){el(id).scrollIntoView({block:'nearest'});el(id).focus();}
function exportDocument(){
  if(!m())throw Error('Abra um projeto primeiro.');
  const blob=new Blob([m().serialized()+'\n'],{type:'application/json'}),url=URL.createObjectURL(blob),a=mk('a');
  a.href=url;a.download='mossrail-documento.json';document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),1000);text('save-state','✓ JSON exportado');
}
function playRevisions(){
  if(!m())return;
  if(playTimer){clearInterval(playTimer);playTimer=null;el('play').textContent='▶';return;}
  const model=m(),fps=+el('timeline-speed').value;
  if(!model.timeline.length){text('status','Edite a cena para ter revisões a reproduzir.');return;}
  while(model.cursor)model.undo();draw();
  el('play').textContent='❚❚';
  playTimer=setInterval(()=>{
    if(m()!==model||model.cursor===model.timeline.length){clearInterval(playTimer);playTimer=null;el('play').textContent='▶';return;}
    model.redo();draw();
  },1000/fps);
}
el('execute').onclick=playRevisions;el('play').onclick=playRevisions;
el('first-frame').onclick=()=>{while(m()?.cursor)m().undo();draw();};
el('next-frame').onclick=()=>{m()?.redo();draw();};
el('events').onclick=()=>{const panel=el('event-list');panel.hidden=!panel.hidden;};
el('download').onclick=guarded(exportDocument);
el('add-tab').onclick=()=>el('sample').click();
el('tree-search').oninput=treeFilter;el('asset-search').oninput=assetFilterNow;
el('favorites').onclick=()=>{favor=!favor;press(el('favorites'),favor);assetFilterNow();};
document.querySelectorAll('[data-asset]').forEach(b=>b.onclick=()=>{assetFilter=b.dataset.asset;assetFilterNow();});
el('grid-size').onchange=()=>el('viewport').style.setProperty('--grid-step',el('grid-size').value);
el('pixel-perfect').onchange=()=>el('preview').style.imageRendering=el('pixel-perfect').checked?'pixelated':'auto';
for(const id of ['zoom-in','zoom-out'])el(id).onclick=()=>{zoom=Math.max(50,Math.min(200,zoom+(id==='zoom-in'?25:-25)));
  el('viewport').style.setProperty('--viewport-zoom',zoom/100);text('zoom-value',zoom+'%');};
el('assistant').onclick=()=>{const p=el('assistant-panel');p.open=!p.open;p.scrollIntoView({block:'nearest'});};
document.querySelectorAll('[data-action]').forEach(b=>b.onclick=guarded(()=>{
  const s=b.closest('.menubar details');if(s)s.open=false;
  const action=b.dataset.action;
  if(action==='scene')section('preview');
  else if(action==='timeline')section('play');
  else if(action==='assets')section('asset-search');
  else if(action==='shortcut'){el('shortcut').closest('details').open=true;section('shortcut');}
  else el(action).click();
}));
document.querySelectorAll('[data-area]').forEach(b=>b.onclick=()=>{
  document.querySelectorAll('[data-area]').forEach(x=>press(x,x===b));
  if(b.dataset.area==='hybrid'&&m()){workspace('hybrid');if(!el('depth').disabled)choose('depth');}
  else if(b.dataset.area==='tile'||b.dataset.area==='audio')section('asset-search');
  else if(b.dataset.area==='animation')el('raster-tab').click();
  else if(b.dataset.area==='cinema')section('play');
  else section('assistant');
});
draw();
if(location.hash!=='#empty')el('sample').click();
