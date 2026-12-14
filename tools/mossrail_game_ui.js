(function(g){
'use strict';
const structural=new Set(['canvas','container','flex','grid','hud','scroll','window','modal','tabs','tab','row','column','group','section','stack','viewport','diegetic','panel']);
const fonts={system:'system-ui,sans-serif','system-ui':'system-ui,sans-serif','sans-serif':'sans-serif',serif:'serif',mono:'ui-monospace,monospace',monospace:'monospace'};
const anchors={'top-left':{top:'0',left:'0'},'top-right':{top:'0',right:'0'},
 'bottom-left':{bottom:'0',left:'0'},'bottom-right':{bottom:'0',right:'0'},center:{top:'50%',left:'50%',transform:'translate(-50%,-50%)'}};
const color=(x,f)=>typeof x==='string'&&/^#[a-f\d]{6}([a-f\d]{2})?$/i.test(x)?x:f;
const px=(x,d=0)=>(Number.isInteger(x)&&x>=0&&x<=160?x:d)+'px';
function mount(root,manifest,options={}){
 if(!root||root.nodeType!==1||manifest?.schema!=='mossrail.game-ui/v1'||!Array.isArray(manifest.components))throw new TypeError('Invalid Game UI root or manifest');
 const doc=root.ownerDocument,view=doc.defaultView,theme=manifest.theme||{},nodes=new Map(),targets=new Map(),tabs=new Map(),dialogs=new Map(),projected=[];
 const create=(tag,text)=>{const e=doc.createElement(tag);if(typeof text==='string')e.textContent=text;return e;};
 const surface=create('main');surface.className='mossrail-game-ui';surface.setAttribute('aria-label','Interface do jogo');surface.dataset.mruiSafe='';
 surface.style.cssText='display:flex;flex-direction:column;position:relative';
 surface.style.setProperty('--mr-accent',color(theme.accent,'#83d9bb'));surface.style.setProperty('--mr-surface',color(theme.surface,'#222a33'));
 surface.style.setProperty('--ui-accent',color(theme.accent,'#83d9bb'));surface.style.setProperty('--ui-surface',color(theme.surface,'#222a33'));
 surface.style.background=color(theme.background,'#111820');surface.style.color=color(theme.text,'#eef5f2');
 surface.style.fontFamily=Object.hasOwn(fonts,theme.font)?fonts[theme.font]:fonts.system;
 surface.style.fontSize=(typeof theme.scale==='number'&&theme.scale>=.75&&theme.scale<=2?theme.scale:1)*100+'%';
 function close(id){const e=dialogs.get(id);if(e?.open){e.close();return true;}return false;}
 function open(id){const e=dialogs.get(id);if(e?.isConnected&&!e.open){if(['modal','dialog'].includes(e.dataset.uiType))e.showModal();else e.show();return true;}return false;}
 function action(id,value){if(targets.has(id))open(targets.get(id));options.action?.(id,value);}
 function build(node,depth=0){
  if(!node||typeof node.id!=='string'||!/^[A-Za-z][A-Za-z0-9_.-]{0,62}$/.test(node.id)||nodes.has(node.id)||depth>12||nodes.size>=512)throw new TypeError('Invalid UI component');
  const id=node.id,type=node.type??node.kind,kids=Array.isArray(node.children)?node.children:[];
  nodes.set(id,null);if(typeof node.target==='string')targets.set(id,node.target);
  let el;
  if(['modal','dialog','window'].includes(type)){
   el=create('dialog');el.setAttribute('aria-label',node.label||id);dialogs.set(id,el);
   const header=create('header'),button=create('button','Fechar');button.type='button';button.addEventListener('click',()=>close(id));
   header.append(create('strong',node.label||id),button);el.append(header);
  }else if(type==='tabs'){
   el=create('section');const list=create('div');list.setAttribute('role','tablist');list.setAttribute('aria-label',node.label||id);el.append(list);
   const entries=kids.map(child=>{
    if(child.type!=='tab')throw new TypeError('Tabs require tab components');
    const panel=build(child,depth+1),tab=create('button',child.label||child.id);tab.type='button';tab.id=':mr-tab:'+child.id;
    tab.setAttribute('role','tab');tab.setAttribute('aria-controls',child.id);panel.setAttribute('aria-labelledby',tab.id);list.append(tab);el.append(panel);
    return {id:child.id,tab,panel};
   });
   function activate(selected,notify){for(const x of entries){const yes=x.id===selected;x.tab.setAttribute('aria-selected',String(yes));x.tab.tabIndex=yes?0:-1;x.panel.hidden=!yes;}tabs.set(id,selected);if(notify)action(id,selected);}
   for(const x of entries)x.tab.addEventListener('click',()=>activate(x.id,true));
   if(entries.length)activate(entries.find(x=>x.id===node.value)?.id||entries[0].id,false);
  }else if(structural.has(type)){
   el=create(type==='hud'?'section':'div');if(type==='tab')el.setAttribute('role','tabpanel');if(type==='hud')el.setAttribute('aria-label',node.label||'HUD');
   if(node.label&&type!=='tab')el.append(create('strong',node.label));
   if(node.text)el.append(create('span',node.text));
   if(type==='grid'){el.style.display='grid';const n=Number.isInteger(node.columns)&&node.columns>0&&node.columns<=12?node.columns:2;
    el.style.gridTemplateColumns=`repeat(auto-fit,minmax(min(100%,max(9rem,calc((100% - ${px(node.gap,8)} * ${n-1}) / ${n}))),1fr))`;}
   else if(['flex','container','hud','canvas','row','column'].includes(type)){el.style.display='flex';el.style.flexDirection=node.direction==='row'||type==='row'?'row':'column';if(el.style.flexDirection==='row')el.style.flexWrap='wrap';}
   if(type==='scroll'){el.style.overflow='auto';el.style.maxHeight='45dvh';el.tabIndex=0;el.setAttribute('aria-label',node.label||id);}
   if(type==='canvas'){el.style.position='relative';el.style.minHeight='40dvh';}
  }else{
   el=g.MossrailGameUIWidgets.create(doc,{...node,kind:type},{action,asset:options.asset});
   if(!el||el.nodeType!==1)throw new TypeError('Unsupported UI component type: '+type);
  }
  el.id=id;el.dataset.uiType=type;el.dataset.mruiId=id;nodes.set(id,el);
  if(node.draggable===true||node.drag===true){el.dataset.dragId=id;if(el.tabIndex<0)el.tabIndex=0;}
  if(node.droppable===true||node.drop===true||node.dropTarget===true){el.dataset.dropId=id;if(el.tabIndex<0)el.tabIndex=0;}
  if(node.hidden===true)el.hidden=true;
  if(typeof node.tooltip==='string'&&!el.title)el.title=node.tooltip;
  if(node.padding!==undefined)el.style.padding=px(node.padding);
  if(node.margin!==undefined)el.style.margin=px(node.margin);
  if(node.gap!==undefined||['grid','flex','hud'].includes(type))el.style.gap=px(node.gap,8);
  if(Object.hasOwn(anchors,node.anchor)){el.style.position='absolute';Object.assign(el.style,anchors[node.anchor]);}
  if(Array.isArray(node.point??node.world))projected.push([el,node.point??node.world,node.matrix??manifest.camera?.matrix??manifest.camera]);
  if(type!=='tabs')for(const child of kids)el.append(build(child,depth+1));
  return el;
 }
 surface.append(...manifest.components.map(node=>build(node)));root.append(surface);
 const stage=g.MossrailGameUISurface.mount(surface);
 stage.setOptions({theme:theme.name==='high'?'high':'default',reducedMotion:manifest.reducedMotion===true||theme.reducedMotion===true});
 const reposition=()=>{for(const [el,p,m] of projected)stage.position(el,p,m);};
 reposition();view.addEventListener('resize',reposition);
 const input=g.MossrailGameUIInput.install(surface,{onDrop:options.onDrop,getGamepads:options.getGamepads});
 return Object.freeze({open,close,poll:(...a)=>input.poll(...a),position:(id,p,m)=>stage.position(nodes.get(id),p,m),
  setOptions:stage.setOptions,inspect:()=>({components:[...nodes].map(([id,el])=>({id,type:el.dataset.uiType})),
    activeTabs:Object.fromEntries(tabs),openDialogs:[...dialogs].filter(([,el])=>el.open).map(([id])=>id),...stage.inspect()}),
  destroy(){input.destroy();view.removeEventListener('resize',reposition);for(const id of dialogs.keys())close(id);stage.dispose();surface.remove();}});
}
g.MossrailGameUI=Object.freeze({mount});
})(globalThis);
