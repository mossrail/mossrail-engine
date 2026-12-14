/* Oficina Web: versioned flow state and transactional journal, platform-neutral. */
(function(root){
 'use strict';
 function journal({read,write,key,memory,validate,initial,revision,preferDiskOnTie=false}){
  function clean(s){try{return validate(s);}catch{return null;}}
  function get(){
   let disk=null;
   try{disk=clean(JSON.parse(read?.(key)||'null'));}catch{}
   const cached=clean(memory.doc);
   const win=disk&&(!cached||revision(disk)>revision(cached)||(preferDiskOnTie&&revision(disk)===revision(cached)))?disk:cached;
   if(win)memory.doc=win;
   return clean(win)??initial?.()??null;
  }
  function save(value){
   const next=clean(value);
   if(!next)return null;
   memory.doc=next;
   try{write?.(key,JSON.stringify(next));}catch{}
   return clean(next);
  }
  return Object.freeze({get,save});
 }
 function flow({start,states},store){
  if(!Object.hasOwn(states,start))throw new Error('Invalid flow start');
  function dispatch(event,context){
   const state=store.get();
   const current=state?.phase??start;
   const def=Object.hasOwn(states,current)?states[current]:null;
   const transition=def&&Object.hasOwn(def,event)?def[event]:null;
   if(!transition)return null;
   const value=transition(state,context);
   return value?store.save(value):null;
  }
  return Object.freeze({get:store.get,dispatch});
 }
 const api=Object.freeze({journal,flow});
 if(typeof module==='object'&&module.exports)module.exports=api;else root.OficinaFlow=api;
})(globalThis);
