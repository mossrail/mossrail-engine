#!/usr/bin/env node
'use strict';
const fs=require('node:fs');
const {compileQuestGraph,QuestError}=require('./quest-web-runtime.js');
function input(path){
 const stat=fs.statSync(path);
 if(!stat.isFile()||stat.size>1048576)throw new QuestError('MQ_LIMIT',path,'Expected a regular JSON file of at most 1 MiB.');
 try{return JSON.parse(fs.readFileSync(path,'utf8'));}
 catch(e){if(e instanceof SyntaxError)throw new QuestError('MQ_JSON',path,'Invalid JSON input.');throw e;}
}
try{
 const [action,graph,arg1,arg2,extra]=process.argv.slice(2);
 if(process.argv.length===3&&process.argv[2]==='--help'){
  console.log('quest-run.cjs validate GRAPH | initial GRAPH | inspect GRAPH STATE | step GRAPH STATE ACTION | replay GRAPH ACTIONS');
 }else{
  if(extra!==undefined||!graph||!['validate','initial','inspect','step','replay'].includes(action)||
     (['validate','initial'].includes(action)&&(arg1!==undefined||arg2!==undefined))||
     (['inspect','replay'].includes(action)&&(!arg1||arg2!==undefined))||(action==='step'&&(!arg1||!arg2)))
   throw new QuestError('MQ_ARGUMENT','$','See quest-run.cjs --help for usage.');
  const quest=compileQuestGraph(input(graph));let out;
  if(action==='validate')out={ok:true};
  else if(action==='initial')out=quest.initial();
  else if(action==='inspect')out=quest.inspect(input(arg1));
  else if(action==='step')out=quest.reduce(input(arg1),input(arg2));
  else {
   const actions=input(arg1);
   if(!Array.isArray(actions)||actions.length>512)throw new QuestError('MQ_LIMIT','actions','At most 512 trace actions are supported.');
   const events=[];let state=quest.initial(), traceBytes=0;
   for(const [i,step] of actions.entries()){
    try{
     const turn=quest.reduce(state,step);
     traceBytes+=Buffer.byteLength(JSON.stringify(turn.events))+1;
     if(traceBytes>16*1048576)throw new QuestError('MQ_LIMIT','actions','Replay event report exceeds 16 MiB; segment the trace.');
     state=turn.state;events.push(turn.events);
    }
    catch(e){if(e instanceof QuestError)e.step=i;throw e;}
   }
   out={state,events,view:quest.inspect(state)};
  }
  process.stdout.write(JSON.stringify(out)+'\n');
 }
}catch(e){
 const cause=e instanceof QuestError?e:new QuestError('MQ_IO','$','Cannot read input data.');
 process.stderr.write(JSON.stringify({ok:false,diagnostics:[{code:cause.code,path:cause.path,message:cause.message,
   ...(cause.step===undefined?{}:{step:cause.step})}]})+'\n');
 process.exitCode=2;
}
