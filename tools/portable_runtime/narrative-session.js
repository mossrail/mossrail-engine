/* Atomic local narrative projection over native gameplay events. */
(function(root){
  'use strict';
  const isNode=typeof module==='object'&&module.exports;
  const engine=isNode?require('../quest-web-runtime.js'):root.MossrailQuests;
  const own=(o,k)=>Object.prototype.hasOwnProperty.call(o,k);
  const record=o=>o!==null&&typeof o==='object'&&[Object.prototype,null].includes(Object.getPrototypeOf(o));
  const identifier=x=>typeof x==='string'&&/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(x)&&
    !['constructor','prototype','__proto__'].includes(x);
  const NATIVE=Object.freeze({
    goal:[], coin:['item'], step:[], jump:[], land:[],
    interact:['actor'], volume_enter:['actor','volume'], volume_exit:['actor','volume'], dialogue_end:[],
  });
  const MAX_HOOKS=64, MAX_STARTS=32, MAX_EVENTS=256, MAX_HOOKS_PER_FRAME=64;
  const MAX_RECEIPTS=64, MAX_NOTES=128, MAX_NOTE_HISTORY=512;
  const copy=value=>JSON.parse(JSON.stringify(value));

  function fault(code,message,location='/narrative'){
    const problem=new Error(message);
    problem.code=code;
    problem.diagnostic={code,message,location};
    return problem;
  }
  function need(ok,code,message,location){
    if(!ok) throw fault(code,message,location);
  }
  function exact(value,required,optional=[]){
    return record(value)&&required.every(k=>own(value,k))&&
      Reflect.ownKeys(value).every(k=>required.includes(k)||optional.includes(k));
  }
  function playableSource(profile){
    need(exact(profile,['version','quest','starts','hooks','catalog','initial_locale'])&&profile.version===1&&
      exact(profile.catalog,['version','fallback','locales','assets'])&&profile.catalog.version===1&&
      record(profile.catalog.locales)&&record(profile.catalog.assets)&&
      typeof profile.catalog.fallback==='string'&&
      Object.keys(profile.catalog.locales).some(tag=>tag.toLowerCase()===profile.catalog.fallback.toLowerCase())&&
      typeof profile.initial_locale==='string'&&profile.initial_locale.length<=64&&
      Object.keys(profile.catalog.locales).some(tag=>tag.toLowerCase()===profile.initial_locale.toLowerCase())&&
      Array.isArray(profile.starts)&&profile.starts.length<=MAX_STARTS&&
      Array.isArray(profile.hooks)&&profile.hooks.length<=MAX_HOOKS,
      'MR_NARRATIVE_PROFILE','Expected a bounded narrative profile version 1.');
    const graph=engine.compileQuestGraph(profile.quest);
    const ids=new Set(profile.quest.quests.map(row=>row.id));
    const dialogues=new Set((profile.quest.dialogues??[]).map(row=>row.id));
    const events=new Map();
    for(const quest of profile.quest.quests){
      if(quest.auto_event)events.set(quest.auto_event,[null,...(events.get(quest.auto_event)??[])]);
      for(const stage of quest.stages){
        for(const objective of stage.objectives){
          if(!events.has(objective.event))events.set(objective.event,[]);
          events.get(objective.event).push(objective.target??null);
        }
      }
    }
    need(profile.starts.every(id=>identifier(id)&&ids.has(id))&&new Set(profile.starts).size===profile.starts.length,
      'MR_NARRATIVE_PROFILE','Expected unique known starting quests.');
    const hookIds=new Set();
    const hooks=profile.hooks.map(hook=>{
      need(exact(hook,['id','match','action','once'])&&identifier(hook.id)&&!hookIds.has(hook.id)&&
        typeof hook.once==='boolean'&&record(hook.match)&&identifier(hook.match.type)&&own(NATIVE,hook.match.type)&&
        exact(hook.match,['type'],NATIVE[hook.match.type])&&Object.values(hook.match).every(identifier),
        'MR_NARRATIVE_PROFILE','Invalid, duplicate or unsupported native narrative hook.');
      hookIds.add(hook.id);
      const {action}=hook;
      if(action?.type==='event'){
        need(exact(action,['type','name'],['target'])&&identifier(action.name)&&events.has(action.name)&&
          (!own(action,'target')||identifier(action.target))&&
          events.get(action.name).some(requested=>requested===null||requested===action.target),
          'MR_NARRATIVE_PROFILE','Narrative hook must dispatch a declared quest event and applicable target.');
      }else{
        need(exact(action,['type','dialogue'])&&action.type==='open_dialogue'&&identifier(action.dialogue)&&
          dialogues.has(action.dialogue),'MR_NARRATIVE_PROFILE','Narrative hook must open a declared dialogue.');
      }
      return {id:hook.id,match:{...hook.match},action:{...action},once:hook.once};
    });
    let initial=graph.initial();
    for(const quest of profile.starts)initial=graph.reduce(initial,{type:'start',quest}).state;
    return {graph,initial,hooks};
  }

  function create(profile){
    const {graph,initial,hooks}=playableSource(profile);
    let state,frame,revision,receipts,done,problem;
    function inspect(){
      return {frame,revision,state:copy(state),view:graph.inspect(state),
              receipts:copy(receipts),fault:problem?{...problem}:null};
    }
    function reset(){
      state=copy(initial);
      frame=-1;
      revision=0;
      receipts=[];
      done=new Set();
      problem=null;
    }
    function receipt(tick,seq,source,action,events,hook=null,eventType=null){
      need(events.length<=MAX_NOTES,'MR_NARRATIVE_LIMIT','One narrative action produced too many events.');
      return {frame:tick,revision:seq,source,...(hook?{hook,event_type:eventType}:{}),action:{...action},events};
    }
    function append(list,next){
      list.push(next);
      if(list.length>MAX_RECEIPTS)list.shift();
      let notes=list.reduce((sum,row)=>sum+row.events.length,0);
      while(notes>MAX_NOTE_HISTORY)notes-=list.shift().events.length;
    }
    function observeFrame(raw){
      if(problem)return false;
      try{
        need(record(raw)&&Number.isSafeInteger(raw.frame)&&raw.frame>=0,
          'MR_NARRATIVE_FRAME','Invalid native narrative frame.');
        if(raw.frame===frame)return true;
        need(raw.frame===frame+1,'MR_NARRATIVE_FRAME_GAP','Expected consecutive native narrative frames.');
        need(Array.isArray(raw.events)&&raw.events.length<=MAX_EVENTS&&
          raw.events.every(event=>record(event)&&typeof event.type==='string'&&event.type.length<=64),
          'MR_NARRATIVE_FRAME','Expected a bounded native event list.');
        let proposed=state,nextRevision=revision,attempts=0;
        const proposedOnce=new Set(done), recent=receipts.slice();
        for(const event of raw.events){
          for(const hook of hooks){
            if((hook.once&&proposedOnce.has(hook.id))||
               !Object.entries(hook.match).every(([key,value])=>own(event,key)&&event[key]===value))continue;
            need(++attempts<=MAX_HOOKS_PER_FRAME,'MR_NARRATIVE_LIMIT','Too many narrative hook actions in one frame.');
            const next=graph.reduce(proposed,hook.action);
            if(!next.events.length)continue;
            proposed=next.state;
            append(recent,receipt(raw.frame,++nextRevision,'engine',hook.action,next.events,hook.id,event.type));
            if(hook.once)proposedOnce.add(hook.id);
          }
        }
        state=proposed;
        revision=nextRevision;
        done=proposedOnce;
        receipts=recent;
        frame=raw.frame;
        return true;
      }catch(error){
        const code=typeof error.code==='string'?error.code:'MR_NARRATIVE_FRAME';
        const locations=error.diagnostic?.location??error.path??'/narrative';
        problem={code,message:String(error.message||'Narrative frame rejected.').slice(0,256),
                 location:String(locations).slice(0,256), frame:Number.isSafeInteger(raw?.frame)?raw.frame:null};
        return false;
      }
    }
    function user(action){
      need(!problem,'MR_NARRATIVE_STATE','Reset before issuing an action on a faulted narrative session.');
      const next=graph.reduce(state,action);
      if(next.events.length){
        const recent=receipts.slice();
        append(recent,receipt(frame,revision+1,'user',action,next.events));
        receipts=recent;
        state=next.state;
        revision++;
      }
      return inspect();
    }
    const choose=choice=>user({type:'choose',choice});
    const closeDialogue=()=>user({type:'close_dialogue'});
    const startQuest=quest=>user({type:'start',quest});
    reset();
    return Object.freeze({observeFrame,reset,inspect,choose,closeDialogue,startQuest});
  }
  const api=Object.freeze({create});
  if(isNode)module.exports=api;
  else Object.defineProperty(root,'MossrailNarrativeSession',{value:api});
})(globalThis);
