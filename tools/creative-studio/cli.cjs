#!/usr/bin/env node
'use strict';
const fs=require('node:fs');
const {Studio}=require('./core.js');
function read(p,cap=2**20){const q=fs.statSync(p);if(!q.isFile()||q.size>cap)throw Error('Invalid local input.');return JSON.parse(fs.readFileSync(p));}
try{
  const [doc,script]=process.argv.slice(2),m=new Studio(read(doc));
  if(script){
    const ops=read(script,128*1024);
    for(const x of ops){
      if(x.action==='undo')m.undo();
      else if(x.action==='redo')m.redo();
      else if(x.action==='snapshot')m.restoreSnapshot(x.at);
      else if(x.action==='transaction')m.transact(x.edits);
      else throw Error('Unknown local command.');
    }
  }
  const r=m.evaluate();
  process.stdout.write(JSON.stringify({state:m.serialized(),width:r.w,height:r.h,rgba:Array.from(r.rgba),evaluation:r.stats})+'\n');
}catch(e){process.stderr.write(JSON.stringify({error:e.message})+'\n');process.exitCode=2;}
