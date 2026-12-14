'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const os=require('node:os');
const path=require('node:path');
const {spawnSync}=require('node:child_process');
const {create}=require('../tools/portable_runtime/playtest-session.js');
const root=path.resolve(__dirname,'..');
const engine=path.resolve(process.argv[2]||path.join(root,'build/engine'));

function frame(frame,x,y,events=[],goal=false){
  return {frame,entities:[{id:'discard-this-native-id',pivot:[x,y]}],events,goal,
          seed:'discard-this-seed',timestamp:'discard-this-timestamp'};
}

function lifecycle(){
  const session=create();
  assert.deepEqual(session.inspect(),{state:'idle',arm:null,outcome:null,ticks:0,feedback:null});
  const forbidden=new Proxy({}, {get(){throw Error('idle must not read native objects');}});
  assert.equal(session.observeFrame(forbidden),false);
  assert.equal(session.performance(20),false);
  assert.equal(session.fault(),false);
  assert.equal(session.reset(),false);
  assert.equal(session.report(),null);
  assert.equal(session.start('invalid'),false);
  assert.equal(session.start('A'),true);
  assert.equal(session.start('B'),false);
  assert.equal(session.finish('completed'),false);
  assert.equal(session.feedback(1),false);
  session.observeFrame(frame(40,63,0,[{type:'coin',item:'do-not-keep'},{type:'novel',actor:'discard-this-actor'}]));
  session.observeFrame(frame(41,64,0,[{type:'coin'},{type:'coin'},{type:'step'}]));
  assert.equal(session.observeFrame(frame(41,64,0,[{type:'defeated'}])),false);
  session.observeFrame(frame(43,128,0,[{type:'step'}])); // no edge across a missing tick
  session.observeFrame(frame(44,192,64)); // no diagonal edge
  session.observeFrame(frame(45,Infinity,64)); // no invalid pivot
  session.observeFrame(frame(46,192,64));
  session.observeFrame(frame(47,192,128));
  for(const n of [0,NaN,Infinity,-98,'17'])assert.equal(session.performance(n),false);
  session.performance(16.5);session.performance(34);session.performance(3333);session.fault();
  assert.equal(session.report(),null);
  assert.equal(session.reset(),true);
  assert.equal(session.reset(),false);
  assert.equal(session.start('B'),false);
  const report=session.report();
  assert.deepEqual(report,{
    schema:'mossrail.playtest-session/v1',arm:'A',outcome:'stopped',ticks:7,level_ticks:7,
    events:{coin:3,step:2},cells:[{x:0,y:0,n:1},{x:1,y:0,n:1},{x:2,y:0,n:1},{x:3,y:1,n:2},{x:3,y:2,n:1}],
    routes:[{from:[0,0],to:[1,0],n:1},{from:[3,1],to:[3,2],n:1}],
    performance:{samples:3,total_ms:1051,max_ms:1000,slow:2},stability:{errors:1},feedback:null
  });
  assert.ok(!JSON.stringify(report).includes('discard-this'));
  assert.ok(!JSON.stringify(report).includes('do-not-keep'));
  report.events.coin=77;
  report.routes[0].from[0]=3;
  assert.equal(session.report().events.coin,3);
  assert.equal(session.report().routes[0].from[0],0);
  assert.equal(session.feedback(0),false);
  assert.equal(session.feedback(5),true);
  assert.equal(session.report().feedback,5);
  assert.equal(session.withdraw(),true);
  assert.equal(session.report(),null);
  assert.equal(session.inspect().arm,null);
  assert.equal(session.start('B'),true);
  assert.equal(session.finish('abandoned'),true);
  assert.equal(session.report().outcome,'abandoned');
  assert.equal(session.report().ticks,0);
}

function bounded(){
  const session=create();
  session.start('B');
  for(let i=0;i<3700;i++){
    session.performance(.1);
    session.fault();
  }
  const walk=[];
  for(let y=0;y<32;y++)for(let i=0;i<32;i++)walk.push([y%2===0?i:31-i,y]);
  const replay=walk.concat([...walk].reverse());
  const wave=Array.from({length:256},()=>({type:'step'}));
  for(let i=0;i<3600;i++){
    const [x,y]=replay[i%replay.length];
    session.observeFrame(frame(i,x*64,y*64,wave,i===3599));
  }
  const full=session.report();
  assert.equal(full.outcome,'completed');
  assert.equal(full.ticks,3600);
  assert.deepEqual(full.events,{step:921600});
  assert.equal(full.cells.length,1024);
  assert.equal(full.routes.length,1024);
  assert.deepEqual(full.performance,{samples:3600,total_ms:3600,max_ms:1,slow:0});
  assert.deepEqual(full.stability,{errors:3600});
  assert.equal(session.observeFrame(frame(3600,0,0)),false);
  assert.equal(session.performance(33),false);
}

function nativeGoal(){
  const temp=fs.mkdtempSync(path.join(os.tmpdir(),'mossrail-playtest-native-session-'));
  try{
    const demo=path.join(root,'demos/portable/ronda-neon');
    const native=spawnSync(engine,['--project',path.join(demo,'project.json'),'--input',path.join(demo,'input.json'),
      '--frames','200','--headless','1','--out',temp],{encoding:'utf8',timeout:20000});
    assert.equal(native.status,0,native.stdout+native.stderr);
    const frames=JSON.parse(fs.readFileSync(path.join(temp,'telemetry.json'),'utf8')).frames;
    const session=create();
    for(const row of frames.slice(0,10))session.observeFrame(row);
    assert.equal(session.inspect().ticks,0);
    session.start('B');
    for(const row of frames.slice(10))session.observeFrame(row);
    const report=session.report();
    assert.equal(report.outcome,'completed');
    assert.equal(report.ticks,169);
    assert.equal(report.events.goal,1);
    assert.equal(report.events.interact,1);
    assert.ok(report.cells.length>1 && report.routes.length>0);
    assert.equal(report.events.defeated,undefined);
    assert.ok(!JSON.stringify(report).includes('keeper'));
  }finally{fs.rmSync(temp,{recursive:true,force:true});}
}

lifecycle();
bounded();
nativeGoal();
console.log('Playtest collection: consent lifecycle, bounds, coarse routes, exact schema, and native goal verified.');
