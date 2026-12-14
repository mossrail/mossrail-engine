(function(g){
'use strict';
function create(doc,w,o={}){
 const aliases={text:'label',richtext:'rich-text',bar:'progress',range:'slider','text-area':'textarea',virtualList:'virtual-list',img:'image',mask:'image'};
 const k=Object.hasOwn(aliases,w.kind)?aliases[w.kind]:w.kind,label=w.label??w.text??w.id,uid=':mr-widget:'+w.id;
 const add=(t,s)=>{const e=doc.createElement(t);if(s!=null)e.textContent=String(s);return e;};
 const emit=v=>{if(!w.disabled)o.action?.(w.id,v);};
 const options=(Array.isArray(w.options)?w.options:[]).slice(0,256),rows=(Array.isArray(w.rows??w.items)?(w.rows??w.items):[]).slice(0,1024);
 const opt=r=>typeof r==='string'?{id:r,label:r}:{id:r.id??r.value,label:r.label??r.text};
 let out;
 const wrap=e=>{const box=add('div'),l=add('label',label);e.id=uid+'-control';l.htmlFor=e.id;
  e.dataset.uiControl='';if(w.disabled&&'disabled' in e)e.disabled=true;box.append(l,e);return box;};
 if(k==='label'||k==='tooltip'||k==='spacer'){out=add('span',k==='spacer'?'':w.text??label);}
 else if(k==='button'){
  out=add('button',label);out.type='button';out.disabled=!!w.disabled;out.addEventListener('click',()=>emit(w.value??true));
 }else if(['input','textarea','checkbox','slider','select','dropdown','progress','number'].includes(k)){
  const e=add(k==='select'||k==='dropdown'?'select':k==='textarea'||k==='progress'?k:'input');
  if(['select','dropdown'].includes(k)){for(const r of options){const p=opt(r),x=add('option',p.label);x.value=p.id;e.append(x);}if(w.value!==undefined)e.value=w.value;}
  else if(k==='progress'){e.max=Number(w.max??100);if(w.value!=null)e.value=Number(w.value);}
  else if(k==='slider'||k==='number'){e.type=k==='slider'?'range':'number';e.min=w.min??0;e.max=w.max??100;e.step=w.step??1;e.value=w.value??e.min;}
  else if(k==='checkbox'){e.type='checkbox';e.checked=w.value===true||w.checked===true;}
  else{if(k==='input')e.type='text';e.value=w.value??'';e.placeholder=w.placeholder??'';e.maxLength=Math.min(2048,w.maxLength??512);}
  if(k!=='progress')e.addEventListener('change',()=>emit(k==='checkbox'?e.checked:k==='slider'||k==='number'?(Number.isFinite(e.valueAsNumber)?e.valueAsNumber:null):e.value));
  out=wrap(e);
 }else if(k==='radio'){
  out=add('fieldset');out.disabled=!!w.disabled;out.append(add('legend',label));
  options.forEach((r,i)=>{const p=opt(r),e=add('input'),l=add('label',p.label),row=add('div');e.type='radio';e.name=uid;
   e.id=uid+'-radio-'+i;e.value=p.id;e.checked=w.value===p.id;l.htmlFor=e.id;e.addEventListener('change',()=>{if(e.checked)emit(e.value);});row.append(e,l);out.append(row);});
 }else if(k==='table'){
  out=add('table');const head=add('thead'),h=add('tr'),body=add('tbody'),cols=Array.isArray(w.columns)?w.columns.slice(0,24):[];
  for(const v of cols){const e=add('th',v);e.scope='col';h.append(e);}head.append(h);
  for(const r of rows.slice(0,256)){const tr=add('tr');if(Array.isArray(r))for(const v of r.slice(0,cols.length))tr.append(add('td',v));body.append(tr);}
  out.append(add('caption',label),head,body);
 }else if(k==='list'||k==='virtual-list'){
  out=add('div');out.setAttribute('aria-label',label);out.setAttribute('role','region');const list=add('ul');out.append(list);
  const text=r=>Array.isArray(r)?r.join(' · '):r?.label??r;
  if(k==='list'){for(const r of rows.slice(0,256))list.append(add('li',text(r)));}
  else{
   const h=Number.isInteger(w.rowHeight)?Math.min(80,Math.max(20,w.rowHeight)):32,n=12;
   let last=-1;out.tabIndex=0;out.style.overflow='auto';out.style.maxHeight=n*h+'px';
   list.style.cssText='position:relative;margin:0';list.style.height=rows.length*h+'px';
   const draw=()=>{const start=Math.max(0,Math.floor(out.scrollTop/h)-2);if(start===last)return;last=start;list.replaceChildren();
    for(let i=start;i<Math.min(rows.length,start+n+4);i++){
     const li=add('li',text(rows[i]));li.style.cssText='position:absolute;left:1.5em;right:0;white-space:nowrap;overflow:hidden';
     li.style.top=i*h+'px';li.style.height=h+'px';li.setAttribute('aria-posinset',i+1);li.setAttribute('aria-setsize',rows.length);list.append(li);}};
   out.addEventListener('scroll',draw);draw();
  }
 }else if(k==='image'||k==='icon'){
  const url=o.asset?.(w.asset);
  if(typeof url==='string'&&/^data:image\/png;base64,[A-Za-z0-9+/]+={0,2}$/.test(url)){
   out=add('img');out.alt=String(w.alt??label);out.src=url;if(w.mask==='circle')out.style.borderRadius='50%';
  }else out=add('span',label);
 }else if(k==='atlas-text'){out=g.MossrailGameUIFont.create(doc,w,o.asset?.(w.asset));
 }else if(k==='rich-text'){
  out=add('span');for(const r of (Array.isArray(w.runs)?w.runs:[]).slice(0,128))out.append(add(r.strong?'strong':r.emphasis?'em':'span',r.text));
 }else throw new TypeError('Unsupported game UI widget: '+k);
 out.dataset.uiWidget=k;
 if(w.tooltip||k==='tooltip'){
  const selector='button,input,select,textarea,[tabindex]',anchor=out.matches(selector)?out:out.querySelector(selector)||out;
  if(!anchor.matches(selector))anchor.tabIndex=0;
  const box=add('div'),tip=add('span',w.tooltip??w.text??label);tip.id=uid+'-tooltip';tip.hidden=true;
  tip.setAttribute('role','tooltip');anchor.setAttribute('aria-describedby',tip.id);
  let over=false,focused=false,dismissed=false;const show=()=>{tip.hidden=dismissed||!(over||focused);};
  box.addEventListener('mouseenter',()=>{over=true;dismissed=false;show();});
  box.addEventListener('mouseleave',()=>{over=false;show();});
  box.addEventListener('focusin',()=>{focused=true;dismissed=false;show();});
  box.addEventListener('focusout',e=>{focused=box.contains(e.relatedTarget);show();});
  box.addEventListener('keydown',e=>{if(e.key==='Escape'){dismissed=true;show();}});
  box.append(out,tip);out=box;
 }
 return out;
}
g.MossrailGameUIWidgets=Object.freeze({create});
})(globalThis);
