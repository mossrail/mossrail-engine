'use strict';
// Pure data contract shared by offline Node tooling and browser gameplay.
(function(root, factory) {
  const api=factory();
  if(typeof module==='object' && module.exports) module.exports=api;
  else root.MossrailInventory=api;
})(globalThis,()=>{
  const LIMIT=1_000_000_000, VERSION=1;
  const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
  class InventoryError extends Error {
    constructor(code, message, opIndex=null) { super(message); this.name='InventoryError';this.code=code;this.opIndex=opIndex; }
  }
  const fail=(code,message)=>{throw new InventoryError(code,message);};
  function object(v, fields, required, code='INV_SCHEMA') {
    if(!v || typeof v!=='object' || Array.isArray(v) ||
       ![null,Object.prototype].includes(Object.getPrototypeOf(v)) ||
       Object.keys(v).some(k=>!fields.includes(k)) || required.some(k=>!own(v,k)))
      fail(code,'Missing or unexpected object fields.');
    return v;
  }
  function integer(v,min,max,label,code='INV_SCHEMA') {
    if(!Number.isSafeInteger(v)||v<min||v>max) fail(code,`${label} must be an integer in [${min}, ${max}].`);
    return v;
  }
  function id(v,label) {
    if(typeof v!=='string'||!/^([A-Za-z0-9][A-Za-z0-9_.-]{0,63})$/.test(v))
      fail('INV_SCHEMA',`${label} is not an identifier.`);
    return v;
  }
  function list(v,min,max,label) {
    if(!Array.isArray(v)||v.length<min||v.length>max||Object.keys(v).length!==v.length)
      fail('INV_SCHEMA',`${label} must be a dense array in [${min}, ${max}].`);
    for(let i=0;i<v.length;i++) if(!own(v,i)) fail('INV_SCHEMA',`${label} is sparse.`);
    return v;
  }
  function table(rows,life,read) {
    const result=new Map();
    for(const entry of list(rows,0,life,'table')) {
      const v=read(entry);
      if(result.has(v.id)) fail('INV_SCHEMA',`Duplicate identifier: ${v.id}.`);
      result.set(v.id,v);
    }
    return result;
  }
  function attributes(src) {
    if(!src||typeof src!=='object'||Array.isArray(src)||![null,Object.prototype].includes(Object.getPrototypeOf(src))||Object.keys(src).length>32)
      fail('INV_SCHEMA','Invalid attribute map.');
    return Object.fromEntries(Object.entries(src).map(([k,v])=>[id(k,'attribute'),integer(v,-1_000_000,1_000_000,'value')]));
  }
  const copyStack=(v)=>v===null?null:{item:v.item,count:v.count,...(own(v,'durability')?{durability:v.durability}:{})};

  function create(spec) {
    object(spec,['version','id','slots','maxWeight','equipment','items','recipes'],['version','id','slots','maxWeight','equipment','items']);
    if(spec.version!==VERSION) fail('INV_VERSION','Unsupported catalog version.');
    const catalogId=id(spec.id,'catalog id');
    const capacity=integer(spec.slots,1,256,'inventory slots');
    const maxWeight=integer(spec.maxWeight,0,LIMIT,'maximum weight');
    const equipIds=list(spec.equipment,0,32,'equipment slots').map(v=>id(v,'equipment slot'));
    const equipSet=new Set(equipIds);
    if(equipIds.length!==equipSet.size) fail('INV_SCHEMA','Duplicate equipment slot.');
    const items=table(spec.items,1024,row=>{
      object(row,['id','kind','maxStack','weight','slot','rarity','maxDurability','modifiers','consume'],['id','kind','maxStack','weight']);
      const v={id:id(row.id,'item id'),kind:row.kind,maxStack:integer(row.maxStack,1,999,'maxStack'),
          weight:integer(row.weight,0,1_000_000,'weight'),rarity:row.rarity===undefined?'common':id(row.rarity,'rarity')};
      if(!['material','equipment','consumable'].includes(v.kind)) fail('INV_SCHEMA','Unknown item kind.');
      if(v.kind==='equipment'){
        v.slot=id(row.slot,'equipment slot');
        if(!equipSet.has(v.slot)||v.maxStack!==1||own(row,'consume')) fail('INV_SCHEMA','Invalid equipment definition.');
        if(own(row,'maxDurability')) v.maxDurability=integer(row.maxDurability,1,LIMIT,'maxDurability');
        v.modifiers=attributes(row.modifiers??{});
      }else if(own(row,'slot')||own(row,'maxDurability')||own(row,'modifiers')){
        fail('INV_SCHEMA','Equipment-only fields on an ordinary item.');
      }else if(v.kind==='consumable') v.consume=attributes(row.consume??{});
      else if(own(row,'consume')) fail('INV_SCHEMA','Invalid non-consumable effects.');
      return v;
    });
    const lookup=(key)=>{const v=items.get(key);if(!v)fail('INV_ITEM',`Unknown item: ${key}.`);return v;};
    const ingredient=(v)=>{
      object(v,['item','count'],['item','count']);
      lookup(id(v.item,'item'));
      return {item:v.item,count:integer(v.count,1,256*999,'ingredient count')};
    };
    const recipes=table(spec.recipes??[],512,row=>{
      object(row,['id','inputs','outputs','cost'],['id','inputs','outputs']);
      const parts=(v,label)=>{
        const result=list(v,1,32,label).map(ingredient);
        if(new Set(result.map(a=>a.item)).size!==result.length) fail('INV_SCHEMA','Duplicate item in recipe side.');
        return result;
      };
      return {id:id(row.id,'recipe'),inputs:parts(row.inputs,'inputs'),outputs:parts(row.outputs,'outputs'),
              cost:integer(row.cost??0,0,LIMIT,'recipe cost')};
    });
    function normalizeStack(raw, equipmentSlot=null) {
      if(raw===null) return null;
      object(raw,['item','count','durability'],['item','count']);
      const v=lookup(id(raw.item,'item'));
      integer(raw.count,1,v.maxStack,'stack count');
      if(v.maxDurability!==undefined) integer(raw.durability,0,v.maxDurability,'durability');
      else if(own(raw,'durability')) fail('INV_SCHEMA','Item has no durability.');
      if(equipmentSlot!==null&&(v.kind!=='equipment'||v.slot!==equipmentSlot||raw.durability===0))
        fail('INV_SLOT','Invalid item in equipment slot.');
      return copyStack(raw);
    }
    function weight(s) {
      let total=0;
      for(const v of [...s.slots,...Object.values(s.equipment)]) if(v) total+=lookup(v.item).weight*v.count;
      return total;
    }
    function validate(raw) {
      object(raw,['version','catalog','revision','slots','equipment','coins'],['version','catalog','revision','slots','equipment','coins']);
      if(raw.version!==VERSION||raw.catalog!==catalogId) fail('INV_VERSION','State version or catalog id differs.');
      object(raw.equipment,equipIds,equipIds);
      const state={version:VERSION,catalog:catalogId,revision:integer(raw.revision,0,LIMIT,'revision'),
        slots:list(raw.slots,capacity,capacity,'slots').map(v=>normalizeStack(v)),coins:integer(raw.coins,0,LIMIT,'coins'),
        equipment:Object.fromEntries(equipIds.map(k=>[k,normalizeStack(raw.equipment[k],k)]))};
      if(weight(state)>maxWeight) fail('INV_WEIGHT','Inventory weight limit exceeded.');
      return state;
    }
    function initial(coins=0) {
      return {version:VERSION,catalog:catalogId,revision:0,coins:integer(coins,0,LIMIT,'coins'),
        slots:Array(capacity).fill(null),equipment:Object.fromEntries(equipIds.map(k=>[k,null]))};
    }
    const slot=(i)=>integer(i,0,capacity-1,'slot index','INV_SLOT');
    const equipped=(k)=>{if(!equipSet.has(k)) fail('INV_SLOT','Unknown equipment slot.');return k;};
    const count=(n)=>integer(n,1,capacity*999,'count','INV_QUANTITY');
    const same=(a,b)=>a.item===b.item&&a.durability===b.durability;
    function insert(s,item,qty,data={}) {
      const v=lookup(item);
      const stack={item,count:1};
      if(v.maxDurability!==undefined) stack.durability=own(data,'durability')?
        integer(data.durability,0,v.maxDurability,'durability'):v.maxDurability;
      else if(own(data,'durability')) fail('INV_SCHEMA','Item has no durability.');
      // A stable order makes the same action trace portable and replayable.
      for(const existing of s.slots) if(qty&&existing&&same(existing,stack)) {
        const n=Math.min(qty,v.maxStack-existing.count);existing.count+=n;qty-=n;
      }
      for(let i=0;i<s.slots.length&&qty;i++) if(!s.slots[i]) {
        const n=Math.min(qty,v.maxStack);s.slots[i]={...stack,count:n};qty-=n;
      }
      if(qty) fail('INV_CAPACITY','Inventory has no compatible free slots.');
    }
    function remove(s,item,qty) {
      lookup(item);
      for(let i=0;i<s.slots.length&&qty;i++) {
        const v=s.slots[i];
        if(v?.item!==item) continue;
        const n=Math.min(qty,v.count);v.count-=n;qty-=n;
        if(!v.count)s.slots[i]=null;
      }
      if(qty) fail('INV_QUANTITY','Not enough unequipped items.');
    }
    function amount(s,delta) {
      if(s.coins+delta<0||s.coins+delta>LIMIT) fail('INV_COINS','The coin balance cannot support this change.');
      s.coins+=delta;
    }
    function act(s,op) {
      if(!op||typeof op.op!=='string') fail('INV_SCHEMA','Invalid operation.');
      switch(op.op) {
      case 'add':
        object(op,['op','item','count','durability'],['op','item','count']);
        insert(s,id(op.item,'item'),count(op.count),op);
        return {type:'item_added',item:op.item,count:op.count};
      case 'remove':
        object(op,['op','item','count'],['op','item','count']);
        remove(s,id(op.item,'item'),count(op.count));
        return {type:'item_removed',item:op.item,count:op.count};
      case 'move': {
        object(op,['op','from','to','count'],['op','from','to','count']);
        const from=slot(op.from),to=slot(op.to),n=count(op.count),a=s.slots[from],b=s.slots[to];
        if(!a||from===to||n>a.count) fail('INV_SLOT','Invalid source, destination or quantity.');
        if(b&&!same(a,b)){
          if(n!==a.count) fail('INV_SLOT','Only complete stacks can swap.');
          [s.slots[from],s.slots[to]]=[b,a];
        }else{
          if((b?.count??0)+n>lookup(a.item).maxStack) fail('INV_CAPACITY','Destination stack would overflow.');
          if(b)b.count+=n;else s.slots[to]={...a,count:n};
          a.count-=n;if(!a.count)s.slots[from]=null;
        }
        return {type:'stack_moved',from,to,count:n};
      }
      case 'equip': {
        object(op,['op','from','slot'],['op','from','slot']);
        const from=slot(op.from),to=equipped(op.slot),a=s.slots[from];
        if(!a||lookup(a.item).slot!==to||a.durability===0) fail('INV_SLOT','Item does not fit this equipment slot.');
        s.slots[from]=s.equipment[to];s.equipment[to]=a;
        return {type:'equipped',item:a.item,slot:to};
      }
      case 'unequip': {
        object(op,['op','slot'],['op','slot']);
        const k=equipped(op.slot),a=s.equipment[k];
        if(!a) fail('INV_SLOT','Equipment slot is empty.');
        insert(s,a.item,a.count,a);s.equipment[k]=null;
        return {type:'unequipped',item:a.item,slot:k};
      }
      case 'wear': {
        object(op,['op','slot','amount'],['op','slot','amount']);
        const k=equipped(op.slot),a=s.equipment[k],n=integer(op.amount,1,LIMIT,'wear amount');
        if(!a||a.durability===undefined) fail('INV_SLOT','Equipped item has no durability.');
        a.durability=Math.max(0,a.durability-n);
        if(!a.durability) s.equipment[k]=null; // Broken equipment is destroyed, not duplicated or silently relocated.
        return {type:a.durability?'worn':'broken',slot:k,item:a.item,durability:a.durability};
      }
      case 'consume': {
        object(op,['op','from'],['op','from']);
        const i=slot(op.from),v=s.slots[i],def=v?lookup(v.item):null;
        if(def?.kind!=='consumable') fail('INV_SLOT','Selected item is not consumable.');
        if(--v.count===0)s.slots[i]=null;
        return {type:'consumed',item:v.item,effects:{...def.consume}};
      }
      case 'coins':
        object(op,['op','delta'],['op','delta']);
        amount(s,integer(op.delta,-LIMIT,LIMIT,'coin delta'));
        return {type:'coins_changed',balance:s.coins};
      case 'craft': {
        object(op,['op','recipe'],['op','recipe']);
        const recipe=recipes.get(id(op.recipe,'recipe'));
        if(!recipe)fail('INV_RECIPE','Unknown recipe.');
        amount(s,-recipe.cost);
        for(const {item,count} of recipe.inputs)remove(s,item,count);
        for(const {item,count} of recipe.outputs)insert(s,item,count);
        return {type:'crafted',recipe:recipe.id,outputs:recipe.outputs.map(v=>({...v}))};
      }
      default: fail('INV_SCHEMA','Unknown operation.');
      }
    }
    function apply(raw, request) {
      const state=validate(raw);
      object(request,['expectedRevision','operations'],['expectedRevision','operations']);
      if(integer(request.expectedRevision,0,LIMIT,'expectedRevision')!==state.revision)
        fail('INV_CONFLICT','Inventory revision mismatch.');
      if(state.revision===LIMIT) fail('INV_CONFLICT','Revision ceiling reached.');
      const ops=list(request.operations,1,128,'operations'),events=[];
      for(let i=0;i<ops.length;i++) {
        try {
          events.push(act(state,ops[i]));
          if(weight(state)>maxWeight)fail('INV_WEIGHT','Inventory weight limit exceeded.');
        }catch(error){if(error instanceof InventoryError)error.opIndex=i;throw error;}
      }
      state.revision++;
      return {state,events};
    }
    function inspect(raw, filter={}) {
      const state=validate(raw);
      object(filter,['kind','rarity','sort'],[]);
      if(own(filter,'kind')&&!['equipment','material','consumable'].includes(filter.kind))fail('INV_SCHEMA','Invalid kind filter.');
      if(own(filter,'rarity'))id(filter.rarity,'rarity filter');
      const order=filter.sort??'slot';
      if(!['slot','item','weight'].includes(order))fail('INV_SCHEMA','Invalid sort.');
      const rows=[];
      for(let i=0;i<state.slots.length;i++){
        const stack=state.slots[i];if(!stack)continue;
        const v=lookup(stack.item);
        if((filter.kind&&v.kind!==filter.kind)||(filter.rarity&&v.rarity!==filter.rarity))continue;
        rows.push({slot:i,...stack,kind:v.kind,rarity:v.rarity,weight:v.weight*stack.count});
      }
      const lexical=(a,b)=>a===b?0:a<b?-1:1;
      if(order==='item')rows.sort((a,b)=>lexical(a.item,b.item)||a.slot-b.slot);
      if(order==='weight')rows.sort((a,b)=>b.weight-a.weight||a.slot-b.slot);
      const modifiers=new Map();
      for(const v of Object.values(state.equipment))if(v)
        for(const [k,n] of Object.entries(lookup(v.item).modifiers))modifiers.set(k,(modifiers.get(k)??0)+n);
      return {revision:state.revision,coins:state.coins,weight:weight(state),maxWeight,slots:capacity,
              usedSlots:state.slots.filter(Boolean).length,rows,equipment:state.equipment,modifiers:Object.fromEntries(modifiers)};
    }
    function compareEquipment(raw,item) {
      const state=validate(raw),candidate=lookup(id(item,'item'));
      if(candidate.kind!=='equipment')fail('INV_SLOT','Item is not equipment.');
      const equippedStack=state.equipment[candidate.slot],equippedItem=equippedStack?lookup(equippedStack.item):null;
      const before=equippedItem?.modifiers??{},after=candidate.modifiers;
      const delta=Object.fromEntries([...new Set([...Object.keys(before),...Object.keys(after)])].sort()
        .map(k=>[k,(own(after,k)?after[k]:0)-(own(before,k)?before[k]:0)]));
      const available=state.slots.some(v=>v?.item===item&&v.durability!==0);
      return {revision:state.revision,slot:candidate.slot,available,current:equippedStack,
              target:{item:candidate.id,rarity:candidate.rarity,weight:candidate.weight,modifiers:{...after}},
              weightDelta:candidate.weight-(equippedItem?.weight??0),modifierDelta:delta};
    }
    return Object.freeze({initial,validate,apply,inspect,compareEquipment});
  }
  return Object.freeze({VERSION,InventoryError,create});
});
