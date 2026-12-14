'use strict';
const assert=require('node:assert/strict');
const path=require('node:path');
const os=require('node:os');
const fs=require('node:fs');
const {spawnSync}=require('node:child_process');
const {create}=require('../tools/portable_runtime/narrative-session.js');
const root=path.resolve(__dirname,'..');
const bin=path.resolve(process.argv[2]||path.join(root,'build/engine'));

function fixture(){
  return {version:1,initial_locale:'pt-BR',catalog:{version:1,fallback:'pt-BR',locales:{'pt-BR':{
    'mission.title':'Passeio','stage.title':'Portão','obj.text':'Chegue ao portão',
    'codex.page':'Estação', 'hello':'Olá', 'speaker':'Guarda', 'yes':'Sim',
  }},assets:{}},starts:['mission'],quest:{version:1,id:'test-quest',revision:1,
    variables:[{id:'agreed',type:'flag'}],
    quests:[{id:'mission',title:'mission.title',kind:'main',start:'gate',codex:'codex.page',
      stages:[{id:'gate',title:'stage.title',objectives:[{id:'arrival',text:'obj.text',event:'exit',
        when:[{op:'eq',var:'agreed',value:true}]}],next:[{to:null}]}]}],
    dialogues:[{id:'keeper',start:'greet',nodes:[{id:'greet',text:'hello',speaker:'speaker',
      choices:[{id:'agree',text:'yes',to:null,effects:[{op:'set',var:'agreed',value:true}]}]}]}]},
    hooks:[{id:'guidance',match:{type:'interact',actor:'keeper'},action:{type:'open_dialogue',dialogue:'keeper'},once:true},
      {id:'finish',match:{type:'goal'},action:{type:'event',name:'exit'},once:true}]};
}

function runNative(){
  const temp=fs.mkdtempSync(path.join(os.tmpdir(),'mossrail-narrative-session-'));
  try{
    const demo=path.join(root,'demos/portable/ronda-neon');
    const p=spawnSync(bin,['--project',path.join(demo,'project.json'),'--input',path.join(demo,'input.json'),
      '--frames','200','--headless','1','--out',temp],{encoding:'utf8',timeout:20000});
    assert.equal(p.status,0,p.stdout+p.stderr);
    const frames=JSON.parse(fs.readFileSync(path.join(temp,'telemetry.json'),'utf8')).frames;
    const input=fixture(),session=create(input);
    const initial=session.inspect();
    assert.equal(initial.revision,0);
    assert.equal(initial.view.journal[0].status,'active');
    input.hooks[0].match.actor='changed-after-compilation';
    input.quest.dialogues[0].nodes[0].text='also-ignored';
    for(const frame of frames){
      assert.equal(session.observeFrame(frame),true);
      if(frame.frame===19){
        const actor=session.inspect();
        assert.equal(actor.view.dialogue.speaker,'speaker');
        assert.equal(actor.view.dialogue.text,'hello');
        assert.equal(actor.receipts[0].hook,'guidance');
        assert.equal(actor.revision,1);
        assert.throws(()=>session.choose('invalid'),{code:'MQ_BLOCKED'});
        assert.deepEqual(session.inspect(),actor);
        const accepted=session.choose('agree');
        assert.equal(accepted.state.variables.agreed,true);
        assert.equal(accepted.view.dialogue,null);
        assert.equal(accepted.revision,2);
      }
    }
    const end=session.inspect();
    assert.deepEqual(end.view.codex,['codex.page']);
    assert.equal(end.view.journal[0].status,'complete');
    assert.deepEqual(end.receipts.map(({frame,source})=>[frame,source]),[[19,'engine'],[19,'user'],[178,'engine']]);
    assert.equal(end.revision,3);
    assert.equal(session.observeFrame(frames.at(-1)),true);
    assert.deepEqual(session.inspect(),end);

    const ignored=create(fixture());
    for(const frame of frames)assert.equal(ignored.observeFrame(frame),true);
    assert.equal(ignored.inspect().view.journal[0].status,'active'); // observed goal alone cannot bypass authored choice
  }finally{fs.rmSync(temp,{recursive:true,force:true});}
}

function atomic(){
  const profile=fixture();
  profile.hooks.splice(1,0,{...profile.hooks[0],id:'bad-second'});
  const session=create(profile);
  const before=session.inspect();
  assert.equal(session.observeFrame({frame:0,events:[{type:'interact',actor:'keeper',raw:'not retained'}]}),false);
  const after=session.inspect();
  assert.equal(after.fault.code,'MQ_BLOCKED');
  assert.deepEqual(after.state,before.state);
  assert.deepEqual(after.receipts,before.receipts);
  assert.equal(after.frame,before.frame);
  assert.equal(after.revision,before.revision);
  assert.equal(session.observeFrame({frame:0,events:[]}),false);
  assert.throws(()=>session.closeDialogue(),{code:'MR_NARRATIVE_STATE'});
  session.reset();
  assert.deepEqual(session.inspect(),before);
  assert.equal(session.observeFrame({frame:1,events:[]}),false);
  assert.equal(session.inspect().fault.code,'MR_NARRATIVE_FRAME_GAP');

  for(const badHook of [{...profile.hooks[0],match:{type:'goal',actor:'keeper'}},
                        {...profile.hooks[0],action:{type:'open_dialogue',dialogue:'absent'}},
                        {...profile.hooks[0],action:{type:'event',name:'misspelled'}}]){
    assert.throws(()=>create({...fixture(),hooks:[badHook]}),{code:'MR_NARRATIVE_PROFILE'});
  }
}

function bounded(){
  const profile=fixture();
  const objective=profile.quest.quests[0].stages[0].objectives[0];
  objective.event='walking';objective.count=1000;objective.when=[];
  profile.hooks=[{id:'walk',match:{type:'step'},action:{type:'event',name:'walking'},once:false}];
  const session=create(profile);
  for(let frame=0;frame<80;frame++)assert.equal(session.observeFrame({frame,events:[{type:'step'}]}),true);
  const snapshot=session.inspect();
  assert.equal(snapshot.receipts.length,64);
  assert.equal(snapshot.receipts[0].revision,17);
  assert.equal(snapshot.revision,80);
  // Caller mutations to output never touch the running state.
  snapshot.receipts[0].events[0].count=0;
  snapshot.state.quests.mission.counts.arrival=0;
  assert.equal(session.inspect().state.quests.mission.counts.arrival,80);
  assert.equal(session.inspect().receipts[0].events[0].count,17);
}

runNative();
atomic();
bounded();
console.log('Narrative session: actual native keeper/goal, authored gating, atomic hooks, frozen snapshots and bounds.');
