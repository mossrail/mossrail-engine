'use strict';
const assert=require('node:assert/strict');
const {compileQuestGraph,QuestError}=require('../tools/quest-web-runtime');
const fs=require('node:fs'),os=require('node:os'),path=require('node:path'),cp=require('node:child_process'),vm=require('node:vm');
const graph={version:1,id:'forest',revision:3,variables:[
 {id:'pledge',type:'flag'},{id:'marks',type:'integer'},{id:'guide_rep',type:'reputation',initial:2},{id:'guide_trust',type:'relationship'}
],quests:[
 {id:'opening',title:'quest.open',kind:'main',start:'meet',codex:'codex.forest',
  stages:[
   {id:'meet',title:'stage.meet',objectives:[{id:'intro',text:'goal.intro',event:'interact',target:'guide'}],next:[
    {when:[{op:'eq',var:'pledge',value:true}],to:'collect'},
    {to:'deliver'}
   ]},
   {id:'collect',title:'stage.collect',objectives:[
    {id:'seeds',text:'goal.seeds',event:'pickup',target:'acorn',count:3,when:[{op:'gte',var:'guide_rep',value:3}]},
    {id:'water',text:'goal.water',event:'pickup',target:'water'}
   ],next:[{to:'deliver',effects:[{op:'add',var:'marks',value:3}]}]},
   {id:'deliver',title:'stage.deliver',objectives:[{id:'return',text:'goal.return',event:'interact',target:'guide'}],
    next:[{to:null,effects:[{op:'add',var:'guide_trust',value:1}]}]}
  ],rewards:[{op:'add',var:'marks',value:10}]},
 {id:'side',title:'quest.side',kind:'side',requires:['opening'],start:'gift',auto_event:'camp',
  stages:[{id:'gift',title:'stage.gift',objectives:[],next:[{to:null}]}]},
 {id:'optional',title:'quest.optional',kind:'optional',when:[{op:'completed',quest:'opening'},{op:'gte',var:'marks',value:13}],start:'a',
  stages:[{id:'a',title:'stage.optional',objectives:[],next:[{to:null}]}]}
],dialogues:[
 {id:'guide',start:'first',nodes:[
  {id:'first',speaker:'npc.guide',text:'guide.first',subtitle:'guide.sub',voice:'voice.guide.first',choices:[
   {id:'repeat',text:'guide.repeat',to:'thanks',when:[{op:'eq',var:'pledge',value:true}]},
   {id:'help',text:'guide.help',to:'thanks',when:[{op:'eq',var:'pledge',value:false}],effects:[
     {op:'set',var:'pledge',value:true},{op:'add',var:'guide_rep',value:1}]},
   {id:'leave',text:'guide.leave',to:null},{id:'inspect',text:'guide.inspect',to:null}]},
  {id:'thanks',text:'guide.thanks',choices:[]}]}
]};
const clone=()=>JSON.parse(JSON.stringify(graph));
const quest=compileQuestGraph(graph);
const fails=(fn,code)=>assert.throws(fn,e=>e instanceof QuestError&&e.code===code,e=>String(e));
const start={type:'start',quest:'opening'}, greet={type:'event',name:'interact',target:'guide'};
const open={type:'open_dialogue',dialogue:'guide'}, help={type:'choose',choice:'help'},
 close={type:'close_dialogue'}, acorn={type:'event',name:'pickup',target:'acorn',amount:60},
 water={type:'event',name:'pickup',target:'water'}, camp={type:'event',name:'camp'};
let s=quest.initial();
fails(()=>quest.reduce(s,{type:'start',quest:'side'}),'MQ_BLOCKED');
assert.deepEqual(quest.inspect(s).journal.map(x=>x.status),['available','locked','locked']);
const immutable=JSON.stringify(s);
const started=quest.reduce(s,start);assert.equal(JSON.stringify(s),immutable);
assert.deepEqual(started.events.map(x=>x.type),['quest_started','stage_entered']);
s=quest.reduce(started.state,open).state;
assert.deepEqual(quest.inspect(s).dialogue.choices.map(x=>x.id),['help','leave','inspect']);
assert.equal(quest.inspect(s).dialogue.voice,'voice.guide.first');
fails(()=>quest.reduce(s,{type:'choose',choice:'repeat'}),'MQ_BLOCKED');
s=quest.reduce(s,help).state;
assert.equal(s.variables.pledge,true);
assert.equal(s.variables.guide_rep,3);
s=quest.reduce(s,close).state;
s=quest.reduce(s,greet).state;
assert.equal(s.quests.opening.stage,'collect');
assert.equal(quest.reduce(s,{type:'event',name:'pickup',target:'rock'}).events.length,0);
s=quest.reduce(s,acorn).state;
assert.equal(s.quests.opening.counts.seeds,3);
assert.equal(quest.reduce(s,acorn).events.length,0);
s=quest.reduce(s,water).state;
assert.equal(s.variables.marks,3);
assert.equal(s.quests.opening.stage,'deliver');
s=quest.reduce(s,greet).state;
assert.equal(s.quests.opening.status,'complete');
assert.equal(s.variables.marks,13);
assert.equal(s.variables.guide_trust,1);
assert.deepEqual(quest.inspect(s).codex,['codex.forest']);
assert.equal(quest.inspect(s).journal[2].status,'available');
assert.equal(quest.reduce(s,greet).state.variables.marks,13);
const campResult=quest.reduce(s,camp);
assert.equal(campResult.state.quests.side.status,'complete');
assert.deepEqual(campResult.events.map(x=>x.type),['quest_started','stage_entered','quest_completed']);
assert.deepEqual(quest.restore(JSON.parse(JSON.stringify(campResult.state))),campResult.state);
assert.deepEqual(quest.reduce(s,camp),campResult);
const further=quest.reduce(campResult.state,{type:'start',quest:'optional'});
assert.equal(further.state.quests.optional.status,'complete');
fails(()=>quest.restore({...s,revision:1}),'MQ_VERSION');
fails(()=>quest.restore({...started.state,quests:{opening:{status:'active',stage:'meet',counts:{intro:1}}}}),'MQ_FIELDS');
fails(()=>quest.restore({...s,quests:{side:{status:'complete',stage:null,counts:{}}}}),'MQ_FIELDS');
const direct=quest.reduce(quest.reduce(quest.initial(),start).state,greet);
assert.equal(direct.state.quests.opening.stage,'deliver');
assert.equal(direct.state.quests.opening.counts.return,0,'same event cannot skip a stage');
const directDone=quest.reduce(direct.state,greet).state;
assert.equal(directDone.variables.marks,10);
assert.equal(quest.inspect(directDone).journal[2].status,'locked');

for(const [tweak,code] of [
 [g=>g.quests[0].stages[0].next[0].to='bad','MQ_REFERENCE'],
 [g=>g.quests[0].stages[2].next[0].to='meet','MQ_CYCLE'],
 [g=>g.quests[1].requires=['side'],'MQ_CYCLE'],
 [g=>g.quests[2].when=[{op:'completed',quest:'optional'}],'MQ_CYCLE'],
 [g=>g.quests[0].stages[0].next.reverse(),'MQ_UNREACHABLE'],
 [g=>g.quests[0].stages[0].next.pop(),'MQ_UNREACHABLE'],
 [g=>g.quests[0].stages[0].next.shift(),'MQ_UNREACHABLE'],
 [g=>g.quests[0].stages[0].objectives.push({...g.quests[0].stages[0].objectives[0]}),'MQ_DUPLICATE'],
 [g=>g.quests[0].id='constructor','MQ_ID'],
 [g=>g.dialogues[0].nodes[0].choices=[{id:'x',text:'text',to:null,when:[{op:'eq',var:'pledge',value:true}]}],'MQ_UNREACHABLE'],
 [g=>g.dialogues=null,'MQ_ARRAY'],
 [g=>g.quests[0].requires=null,'MQ_ARRAY']
]){const g=clone();tweak(g);fails(()=>compileQuestGraph(g),code);}
const source=clone();
const frozen=compileQuestGraph(source);source.quests[0].stages[0].next[1].to=null;
assert.equal(frozen.reduce(frozen.reduce(frozen.initial(),start).state,greet).state.quests.opening.stage,'deliver');
const overflow=clone();overflow.variables[1].initial=1000000;
const big=compileQuestGraph(overflow);let b=big.reduce(big.initial(),start).state;
b=big.reduce(b,greet).state;
const old=JSON.stringify(b);fails(()=>big.reduce(b,greet),'MQ_RANGE');assert.equal(JSON.stringify(b),old);

// The browser build does not load any Node-only global. Evaluate the exact shipped UMD source.
const sandbox=vm.createContext({});
vm.runInContext(fs.readFileSync(path.join(__dirname,'../tools/quest-web-runtime.js'),'utf8'),sandbox);
const serialized=JSON.stringify([graph,[start,open,help,close,greet,acorn,water,greet,camp]]);
const offline=JSON.parse(vm.runInContext(`(()=>{const [g,actions]=JSON.parse(${JSON.stringify(serialized)});const q=MossrailQuests.compileQuestGraph(g);let state=q.initial();for(const a of actions)state=q.reduce(state,a).state;return JSON.stringify(state);})()`,sandbox));
assert.deepEqual(offline,campResult.state);

const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'mossrail-quest-test-'));
try{
 const p=path.join(tmp,'graph.json'), a=path.join(tmp,'actions.json'), f=path.join(tmp,'state.json'), s=path.join(tmp,'step.json');
 fs.writeFileSync(p,JSON.stringify(graph));
 fs.writeFileSync(a,JSON.stringify([start,open,help,close,greet,acorn,water,greet,camp]));
 fs.writeFileSync(f,JSON.stringify(campResult.state));
 fs.writeFileSync(s,JSON.stringify({type:'start',quest:'optional'}));
 const cli=(...args)=>cp.spawnSync(process.execPath,[path.join(__dirname,'../tools/quest-run.cjs'),...args],{encoding:'utf8'});
 const parsed=(...args)=>{const r=cli(...args);assert.equal(r.status,0,r.stderr);return JSON.parse(r.stdout)};
 assert.deepEqual(parsed('validate',p),{ok:true});
 assert.deepEqual(parsed('initial',p),quest.initial());
 assert.deepEqual(parsed('replay',p,a).state,campResult.state);
 assert.deepEqual(parsed('inspect',p,f),quest.inspect(campResult.state));
 assert.deepEqual(parsed('step',p,f,s),further);
 fs.writeFileSync(a,JSON.stringify([start,{type:'start',quest:'side'}]));
 const blocked=cli('replay',p,a);assert.equal(blocked.status,2);assert.equal(blocked.stdout,'');
 assert.equal(JSON.parse(blocked.stderr).diagnostics[0].step,1);
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
console.log('Quest graph: branching, dependencies, dialogue gating, save/restore, atomic events, offline JS and JSON CLI verified');
if(process.argv.includes('--browser'))(async()=>{
 const {chromium}=require('playwright');
 const browser=await chromium.launch({executablePath:process.env.OFICINA_CHROMIUM||undefined,args:['--no-sandbox']});
 try{
  const ctx=await browser.newContext({offline:true});
  const page=await ctx.newPage();const errors=[];
  page.on('pageerror',e=>errors.push(String(e)));
  await page.addScriptTag({path:path.join(__dirname,'../tools/quest-web-runtime.js')});
  const out=await page.evaluate(data=>{
   const api=globalThis.MossrailQuests.compileQuestGraph(data.graph);
   let state=api.initial();
   for(const a of data.actions)state=api.reduce(state,a).state;
   return {state,view:api.inspect(state)};
  },{graph,actions:[start,open,help,close,greet,acorn,water,greet,camp]});
  assert.deepEqual(out,{state:campResult.state,view:quest.inspect(campResult.state)});
  assert.deepEqual(errors,[]);
  console.log('Quest graph: offline Chromium emits exactly the same save and journal as Node');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});

