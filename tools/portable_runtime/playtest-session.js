/* Explicitly opted-in, local-only bounded playtest observations. */
(function(root){
  'use strict';

  const SCHEMA='mossrail.playtest-session/v1';
  const EVENTS=Object.freeze(['goal','coin','jump','step','land','interact','volume_enter','volume_exit',
                              'ability_used','ability_denied','defeated','respawn']);
  const allowedEvents=new Set(EVENTS);
  const MAX_TICKS=3600;
  const MAX_EVENTS_PER_FRAME=256;
  const CELL_PX=64;
  const GRID=32;
  const CELL_COUNT=GRID*GRID;
  const MAX_ROUTES=1024;
  const MAX_MS=1000;
  const SLOW_MS=34;

  const coord=value=>Math.min(GRID-1,Math.max(0,Math.floor(value/CELL_PX)));
  const pair=id=>[id%GRID,Math.floor(id/GRID)];
  const increment=(map,key)=>map.set(key,(map.get(key)||0)+1);
  function cell(frame){
    // Native Scene::report always puts the controlled pawn first. Neither
    // entity IDs nor their exact pivot coordinates are retained.
    const pivot=Array.isArray(frame.entities)?frame.entities[0]?.pivot:null;
    if(!Array.isArray(pivot)||pivot.length!==2||!pivot.every(x=>typeof x==='number'&&Number.isFinite(x)))return null;
    return coord(pivot[1])*GRID+coord(pivot[0]);
  }
  function adjacent(a,b){
    return Math.abs(a%GRID-b%GRID)+Math.abs(Math.floor(a/GRID)-Math.floor(b/GRID))===1;
  }

  function create(){
    let state='idle',data=null;
    let lastFrame=-1,previousCell=null;
    function start(arm){
      if(state!=='idle'||(arm!=='A'&&arm!=='B'))return false;
      data={arm,outcome:null,ticks:0,events:new Map(),cells:new Map(),routes:new Map(),
            performance:{samples:0,total_ms:0,max_ms:0,slow:0},stability:{errors:0},feedback:null};
      lastFrame=-1;
      previousCell=null;
      state='active';
      return true;
    }
    function close(outcome){
      data.outcome=outcome;
      state='finished';
      lastFrame=-1;
      previousCell=null;
      return true;
    }
    function observeFrame(frame){
      if(state!=='active'||!Number.isSafeInteger(frame?.frame)||frame.frame<0||frame.frame<=lastFrame)return false;
      const contiguous=lastFrame<0||frame.frame===lastFrame+1;
      lastFrame=frame.frame;
      data.ticks++;
      if(Array.isArray(frame.events)){
        for(let i=0;i<Math.min(frame.events.length,MAX_EVENTS_PER_FRAME);i++){
          const code=frame.events[i]?.type;
          if(allowedEvents.has(code))increment(data.events,code);
        }
      }
      const here=cell(frame);
      if(here!==null){
        increment(data.cells,here);
        if(contiguous&&previousCell!==null&&adjacent(previousCell,here)){
          const edge=previousCell*CELL_COUNT+here;
          if(data.routes.has(edge)||data.routes.size<MAX_ROUTES)increment(data.routes,edge);
        }
      }
      previousCell=here;
      if(frame.goal===true)return close('completed');
      if(data.ticks>=MAX_TICKS)return close('stopped');
      return true;
    }
    function performance(ms){
      if(state!=='active'||typeof ms!=='number'||!Number.isFinite(ms)||ms<=0||
         data.performance.samples>=MAX_TICKS)return false;
      const value=Math.min(MAX_MS,Math.max(1,Math.round(ms)));
      data.performance.samples++;
      data.performance.total_ms+=value;
      data.performance.max_ms=Math.max(data.performance.max_ms,value);
      if(value>=SLOW_MS)data.performance.slow++;
      return true;
    }
    function fault(){
      if(state!=='active'||data.stability.errors>=MAX_TICKS)return false;
      data.stability.errors++;
      return true;
    }
    function finish(outcome){
      return state==='active'&&(outcome==='abandoned'||outcome==='stopped')?close(outcome):false;
    }
    function feedback(rating){
      if(state!=='finished'||!Number.isInteger(rating)||rating<1||rating>5)return false;
      data.feedback=rating;
      return true;
    }
    function withdraw(){
      data=null;
      state='idle';
      lastFrame=-1;
      previousCell=null;
      return true;
    }
    function reset(){
      // Resetting play ends an active study, but cannot silently erase the
      // opt-in report or start another. Withdrawal is the explicit erase.
      return state==='active'?close('stopped'):false;
    }
    function inspect(){
      return {state,arm:data?.arm??null,outcome:data?.outcome??null,ticks:data?.ticks??0,feedback:data?.feedback??null};
    }
    function report(){
      if(state!=='finished')return null;
      return {schema:SCHEMA,arm:data.arm,outcome:data.outcome,ticks:data.ticks,level_ticks:data.ticks,
        events:Object.fromEntries(EVENTS.filter(code=>data.events.has(code)).map(code=>[code,data.events.get(code)])),
        cells:[...data.cells.entries()].sort((a,b)=>a[0]-b[0]).map(([id,n])=>{
          const [x,y]=pair(id);
          return {x,y,n};
        }),
        routes:[...data.routes.entries()].sort((a,b)=>a[0]-b[0]).map(([id,n])=>({
          from:pair(Math.floor(id/CELL_COUNT)),to:pair(id%CELL_COUNT),n
        })),
        performance:{...data.performance},stability:{...data.stability},feedback:data.feedback};
    }
    return Object.freeze({start,observeFrame,performance,fault,finish,feedback,withdraw,reset,inspect,report});
  }

  const api=Object.freeze({create});
  if(typeof module==='object'&&module.exports)module.exports=api;
  else Object.defineProperty(root,'MossrailPlaytestSession',{value:api});
})(globalThis);
