'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const cp=require('node:child_process');
const {compile}=require('../tools/mossrail_visual_script_runtime.js');
const {connect}=require('../tools/portable_runtime/visual-script-host.js');
const harvest=require('../fixtures/visual-script/harvest.json');
const ronda=require('../fixtures/visual-script/ronda-neon.json');
const temp=fs.mkdtempSync(path.join(os.tmpdir(),'mossrail-graph-node-'));
try{
 const withoutRevision=data=>{const {revision,...rest}=data;return rest};
 const script='tools/mossrail_visual_script.py';
 const oracle=(...args)=>{
   const p=cp.spawnSync('python3',[script,...args],{encoding:'utf8',cwd:path.join(__dirname,'..')});
   const body=JSON.parse(p.stdout);
   assert.equal(p.status,body.ok?0:2,p.stdout+p.stderr);
   return body.ok?withoutRevision(body.result):body.diagnostic;
 };
 assert.deepEqual(compile(harvest).inspect(),oracle('inspect','fixtures/visual-script/harvest.json'));
 let seed=1278264821;
 const next=()=> (seed=((Math.imul(seed,1664525)+1013904223)>>>0));
 for(let batch=0;batch<24;batch++){
   const inputs=Array.from({length:12},(_,i)=>({event:'harvest',args:{count:next()%9,plant:'planta-🌱-'+i}}));
   const name=path.join(temp,'inputs.json');fs.writeFileSync(name,JSON.stringify(inputs));
   assert.deepEqual(compile(harvest).run(inputs,{trace_limit:200}),
      oracle('run','fixtures/visual-script/harvest.json',name,'--trace','200'));
 }
 const engine=connect(ronda);
 const atom=connect(ronda,{maxSteps:4});
 const before=atom.inspect();
 assert.throws(()=>atom.observeFrame({frame:0,events:[{type:'interact',actor:'keeper'},{type:'goal'}]}),
               err=>err.diagnostic.code==='GRAPH_BUDGET');
 assert.deepEqual(atom.inspect(),before); // neither interact nor goal is committed
 assert.throws(()=>engine.observeFrame({frame:1,events:[]}),err=>err.diagnostic.code==='GRAPH_NATIVE_FRAME');
 engine.observeFrame({frame:0,events:[{type:'goal'}]}); // goal before briefing is not rewarded
 engine.observeFrame({frame:1,events:[{type:'interact',actor:'keeper'},{type:'step'},{type:'goal'}]});
 engine.observeFrame({frame:2,events:[{type:'goal'}]});
 assert.deepEqual(engine.inspect(),{state:{briefed:true,completed:true,goal_frame:1,steps_walked:1},
     last_frame:2,total_signals:1,recent_signals:[{event_index:2,frame:1,signal:'objective_complete',payload:{frame:1,step_events:1}}]});
 const outside=engine.inspect();
 outside.state.briefed=false;outside.recent_signals[0].payload.frame=999;
 assert.equal(engine.inspect().recent_signals[0].payload.frame,1);
 engine.reset();assert.equal(engine.inspect().total_signals,0);
 const wrong=structuredClone(ronda);wrong.events.goal.args.frame='text';
 assert.throws(()=>connect(wrong),err=>err.diagnostic.code==='GRAPH_NATIVE_BINDING'||err.diagnostic.code==='GRAPH_TYPE');
 console.log('OK: Python ↔ Node full trace in 24 batches; native event binding, transactional budget, chronology, isolated snapshots, reset.');
} finally {fs.rmSync(temp,{recursive:true,force:true})}
