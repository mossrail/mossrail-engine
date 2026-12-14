#!/usr/bin/env node
'use strict';
// Read exactly one JSON request from stdin; no file-system writes.
const {readSync}=require('node:fs');
const {TextDecoder}=require('node:util');
const {create,InventoryError}=require('./game-inventory-runtime.js');
try {
  const cap=1_048_576,buf=Buffer.alloc(cap+1);
  let size=0;
  while(size<=cap){
    const n=readSync(0,buf,size,buf.length-size,null);
    if(!n)break;
    size+=n;
  }
  if(size>cap)throw new InventoryError('INV_LIMIT','Input exceeds 1 MiB.');
  let request;
  try {request=JSON.parse(new TextDecoder('utf8',{fatal:true}).decode(buf.subarray(0,size)));}
  catch {throw new InventoryError('INV_JSON','Invalid JSON or UTF-8.');}
  const modes={initial:['coins'],validate:['state'],inspect:['state','filter'],compare:['state','item'],apply:['state','batch']};
  const mode=request?.action;
  if(!request||typeof request!=='object'||Array.isArray(request)||!Object.hasOwn(modes,mode)||
     Object.keys(request).some(k=>!['action','catalog',...modes[mode]].includes(k)))
    throw new InventoryError('INV_SCHEMA','Invalid request action or fields.');
  const api=create(request.catalog);
  const value=mode==='initial'?api.initial(request.coins):
    mode==='validate'?api.validate(request.state):
    mode==='inspect'?api.inspect(request.state,request.filter):
    mode==='compare'?api.compareEquipment(request.state,request.item):api.apply(request.state,request.batch);
  process.stdout.write(JSON.stringify({ok:true,result:value})+'\n');
} catch(error) {
  if(!(error instanceof InventoryError))throw error;
  process.stderr.write(JSON.stringify({ok:false,diagnostic:{code:error.code,message:error.message,opIndex:error.opIndex}})+'\n');
  process.exitCode=error.code==='INV_CONFLICT'?3:2;
}
