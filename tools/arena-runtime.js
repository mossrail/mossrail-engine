/* Oficina: data-configured deterministic round/CPU runtime. No view, storage or named combatants. */
(function(root){
'use strict';
function assertSpec(spec,grid){
  const valid=spec?.version===1&&spec.boardCells===9&&JSON.stringify(spec.marks)==='["X","O"]'&&
    spec.drawsForShift>=1&&Number.isInteger(spec.drawsForShift)&&grid.lines.length===8&&grid.version===1&&
    spec.difficulties.includes(spec.fallbackDifficulty)&&spec.difficulties.every(id=>spec.casual[id]?.length===4);
  if(!valid)throw new Error('Invalid Oficina arena policy');
}
function cpuEngine(grid,spec){
 assertSpec(spec,grid);
 'use strict';
 const ids=spec.difficulties, marks=spec.marks, rated=spec.ranked;
 const lines=grid.lines;
 const other=m=>m===marks[0]?marks[1]:marks[0];
 const code=m=>m===marks[0]?1:m===marks[1]?2:0;
 function normalize(id){
  const n=typeof id==='string'?id.trim().toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,''):'';
  return ids.includes(n)?n:spec.fallbackDifficulty;
 }
 function slots(b){const r=[];for(let i=0;i<9;i++)if(b[i]==null)r.push(i);return r;}
 const victor=grid.victor, threats=grid.threats, solve=grid.value;
 function count(bits){let n=0;while(bits){n++;bits&=bits-1;}return n;}
 const key=(b,turn)=>code(turn)*19683+grid.key(b);
 function mix(x){
  x=Math.imul(x^(x>>>16),0x7feb352d);x=Math.imul(x^(x>>>15),0x846ca68b);
  return (x^(x>>>16))>>>0;
 }
 function seed(input){if(Number.isFinite(input))return input>>>0;let h=2166136261;for(const c of String(input??''))h=Math.imul(h^c.codePointAt(0),16777619);return h;}
 function choose(state,id){
  if(!state||!Array.isArray(state.board)||state.board.length!==9||state.mode==='local'||
   (state.phase!=null&&state.phase!=='choose')||(!marks.includes(state.turn))||
   state.player===state.turn||state.board.some(m=>m!=null&&!marks.includes(m)))return -1;
  const b=Array.from(state.board,m=>m??null),m=state.turn,enemy=other(m);
  let free=slots(b);
  if(!free.length||victor(b))return -1;
  const level=normalize(id??state.difficulty);
  const entropy=mix(seed(state.seed)^Math.imul(key(b,m),0x85ebca6b)^
   Math.imul((state.round??1),0x9e3779b1)^Math.imul((state.active??0)+1,911));
  const rnd=s=>mix(entropy^Math.imul(s+11,0x27d4eb2d))/4294967296;
  const pick=(a,s)=>a[Math.floor(rnd(s)*a.length)];
  const wins=threats(b,m),blocks=threats(b,enemy);
  if(state.cpuPolicy!==spec.rated){
   // Casual solo: notice, react, or plan. No level is mechanically perfect.
   const [finish,read,tactics,plan]=spec.casual[level];
   if(wins){
    const winning=free.filter(i=>wins&(1<<i));
    if(rnd(1)<finish||winning.length===free.length)return pick(winning,2);
    free=free.filter(i=>!(wins&(1<<i)));
   }
   const cover=free.filter(i=>blocks&(1<<i));
   if(count(blocks)===1&&cover.length&&free.length>1){
    if(rnd(3)<read)return cover[0];
    free=free.filter(i=>!(blocks&(1<<i)));
   }
   if(free.length===1)return free[0];
   if(plan>0&&rnd(8)<plan){
    const graded=free.map(i=>{b[i]=m;const value=-solve(b,enemy);b[i]=null;return {i,value};});
    const best=Math.max(...graded.map(x=>x.value));
    return promising(graded.filter(x=>x.value===best).map(x=>x.i),b,m,rnd);
   }
   return rnd(9)<tactics?promising(free,b,m,rnd):pick(free,10);
  }
  // Frozen competitive policy keeps previous submitted scores comparable.
  if(wins&&(level!==rated.easy||rnd(1)<rated.finish))return pick(free.filter(i=>wins&(1<<i)),2);
  if(level===rated.easy){
   if(blocks&&rnd(3)<rated.easyBlock)return pick(free.filter(i=>blocks&(1<<i)),4);
   if(rnd(5)<rated.easyRandom)return pick(free,6);
   return promising(free,b,m,rnd);
  }
  if(blocks&&count(blocks)===1){
   const cover=free.filter(i=>blocks&(1<<i));
   if(level!==rated.medium||rnd(3)<rated.mediumBlock||free.length===1)return cover[0];
   // A missed threat should really stay open, not be accidentally blocked by search.
   return promising(free.filter(i=>!(blocks&(1<<i))),b,m,rnd);
  }
  if(free.length===1)return free[0];
  if(level===rated.medium){
   // This player usually reads this turn, not the entire outcome tree.
   if(rnd(9)<rated.mediumRandom)return pick(free,10);
   if(rnd(7)<rated.mediumTactics)return promising(free,b,m,rnd);
  }
  const graded=free.map(i=>{b[i]=m;const value=-solve(b,enemy);b[i]=null;return {i,value};});
  const best=Math.max(...graded.map(x=>x.value));
  const option=xs=>xs.map(x=>x.i);
  // When it does err it actually worsens the minimax outcome. Protect obvious
  // one-move wins and blocks; stronger errors instead concern future forks.
  const error=rated.errors[level]??0;
  const worse=graded.filter(q=>q.value<best);
  if(worse.length&&rnd(8)<error){
   const closest=Math.max(...worse.map(q=>q.value));
   return promising(option(worse.filter(q=>q.value===closest)),b,m,rnd);
  }
  return promising(option(graded.filter(q=>q.value===best)),b,m,rnd);
 }
 function promising(options,b,m,rnd){
  let best=options[0],grade=-Infinity,opp=other(m);
  for(const i of options){
   b[i]=m;
   let g=(i===4?2.8:i%2===0?1.9:.6)+count(threats(b,m))*1.8;
   for(const line of lines)if(line.includes(i)&&!line.some(j=>b[j]===opp))g+=.7;
   g+=rnd(i+20)*4.4;b[i]=null;
   if(g>grade){grade=g;best=i;}
  }
  return best;
 }
 return Object.freeze({normalize,choose});
}
function arenaEngine(balance,cpu,grid,spec,presentation){
 assertSpec(spec,grid);
 if(!Number.isInteger(balance.teams[spec.marks[0]]?.length)||balance.teams[spec.marks[0]].length!==balance.teams[spec.marks[1]]?.length)
   throw new Error('Unequal Oficina team sizes');
  'use strict';
  const [FIRST,SECOND]=spec.marks, COUNT=balance.teams[FIRST].length;
  function opposing(mark) { return mark === FIRST ? SECOND : FIRST; }
  function side(mark) { return mark === FIRST ? 0 : 1; }
  function startMark(round) { return (round & 1) === 1 ? FIRST : SECOND; }

  function seedValue(value) {
    if (typeof value === 'number' && Number.isFinite(value)) return Math.trunc(value) >>> 0;
    if (value == null) return 2166136261;
    let h = 2166136261;
    for (const c of String(value)) h = Math.imul(h ^ c.codePointAt(0), 16777619);
    return h >>> 0;
  }

  function newGame(options = {}) {
    if (options == null) options = {};
    const solo=options.mode!=='local', player=options.player===SECOND?SECOND:FIRST;
    const roster=Object.fromEntries(spec.marks.map(mark=>[mark,balance.teams[mark].slice()]));
    for(const mark of (solo?[player]:spec.marks)){
      const requested=solo?options.lineup:options.lineups?.[mark];
      if(Array.isArray(requested)&&requested.length===COUNT&&new Set(requested).size===COUNT&&requested.every(id=>
        balance.teams[mark].includes(id)||balance.fighters[id]?.mark===mark&&!spec.excludedRosterIds.includes(id)))roster[mark]=requested.slice();
    }
    // A separate, validated CPU formation is allowed only in a solo expedition.
    const configured=options.campaignOpponent, rival=opposing(player);
    if(solo&&Array.isArray(configured)&&configured.length===COUNT&&new Set(configured).size===COUNT&&configured.every(id=>balance.fighters[id]?.mark===rival))roster[rival]=configured.slice();
    const ranks=spec.marks.map(mark=>roster[mark].map(id=>solo&&mark===player?[2,3].includes(options.ranks?.[id])?options.ranks[id]:1:1));
    const maxHp=spec.marks.map((mark,side)=>roster[mark].map((id,i)=>balance.fighters[id].maxHp+(spec.rankHealth[ranks[side][i]]??0)));
    return {
      mode: options.mode === 'local' ? 'local' : 'solo',
      difficulty: options.mode === 'local' ? null : cpu.normalize(options.difficulty),
      seed: seedValue(options.seed),
      ...(options.cpuPolicy===spec.rated?{cpuPolicy:options.cpuPolicy}:{}),
      ...(options.campaignShift===true&&solo&&options.cpuPolicy!==spec.rated?{shift:{streak:0,[FIRST]:false,[SECOND]:false}}:{}),
      player, roster, ranks, maxHp,
      hp: maxHp.map(row=>row.slice()),
      visits: Array.from({length:COUNT},(_,i)=>i===0?1:0),
      active: 0,
      board: Array(spec.boardCells).fill(null),
      turn:FIRST,
      phase: 'choose',
      round: 1,
      outcome: null,
      line: [],
      winner: null,
      dmg: 0,
      strike: null,
      scores: {[FIRST]:0,[SECOND]:0},
      resolved: Array(COUNT).fill(false),
      remaining: COUNT,
      lastMove: null,
      target: null
    };
  }

  const winningLine=grid.line;

  function withScore(hp) {
    const resolved = hp[0].map((v, i) => v === 0 || hp[1][i] === 0);
    const scores = {
      [FIRST]: hp[1].reduce((count, v) => count + (v === 0 ? 1 : 0), 0),
      [SECOND]: hp[0].reduce((count, v) => count + (v === 0 ? 1 : 0), 0)
    };
    return { resolved, scores, remaining: COUNT - scores[FIRST] - scores[SECOND] };
  }

  const slot = index => Number.isInteger(index) && index>=0 && index<spec.boardCells;
  function canShift(state, from, to) {
    return Boolean(state?.phase==='choose'&&state.shift?.[state.turn]&&slot(from)&&slot(to)&&
      state.board[from]===state.turn&&state.board[to]===null);
  }

  // Consume the fiche and resolve the very same trinca/attack as a normal move.
  function slide(state, from, to){
    return canShift(state,from,to)?resolvePlay(state,to,from):state;
  }

  function play(state,index){return resolvePlay(state,index,null);}

  function resolvePlay(state, index, from) {
    if (!state || state.phase !== 'choose' || !slot(index) || state.board[index]!==null
        || (from!==null&&!canShift(state,from,index))) return state;
    const board = state.board.slice();
    const mark = state.turn;
    if(from!==null)board[from]=null;
    board[index] = mark;
    const spent=from===null?state:{...state,shift:{...state.shift,[mark]:false}};
    const line = winningLine(board);
    if (!line && board.includes(null)) {
      return { ...spent, board, turn: opposing(mark), lastMove: index };
    }
    if (!line) {
      return { ...spent, board, phase: 'round_over', outcome: 'draw', line: [],
        dmg: 0, strike:null, lastMove: index, target: null };
    }

    const target = opposing(mark), targetSide = side(target), attackerSide = side(mark), active=state.active;
    const attackerId=state.roster[mark][active],defenderId=state.roster[target][active];
    const hp = state.hp.map(row=>row.slice());
    const strike=balance.hit({attackerId,defenderId,attackerHp:hp[attackerSide][active],defenderHp:hp[targetSide][active],board,line,lastMove:index,mark,attackerRank:state.ranks[attackerSide][active],defenderRank:state.ranks[targetSide][active]});
    const damage=Math.min(hp[targetSide][active],strike.damage);
    hp[targetSide][active]-=damage;
    hp[attackerSide][active]=Math.min(state.maxHp[attackerSide][active],hp[attackerSide][active]+(strike.heal||0));
    const { resolved, scores, remaining } = withScore(hp);
    const winner = remaining !== 0 ? null : scores[FIRST] === scores[SECOND] ? 'draw' :
      scores[FIRST] > scores[SECOND] ? FIRST : SECOND;
    return {
      ...spent, board, hp, resolved, scores, remaining, line: line.slice(),
      phase: winner == null ? 'round_over' : 'match_over', winner,
      outcome: mark, dmg: damage, strike, lastMove: index, target
    };
  }

  function next(state) {
    if (!state || state.phase !== 'round_over') return state;
    for (let n = 1; n <= COUNT; n += 1) {
      const active = (state.active + n) % COUNT;
      if (state.hp[0][active] > 0 && state.hp[1][active] > 0) {
        const round = state.round + 1;
        // Alternate openings within each pair; a full six-pair rotation used to repeat the same starter.
        const visits=state.visits.slice();
        const turn=startMark(active+1+visits[active]);
        visits[active]++;
        // Fichas only exist during the round directly after two draws. Neither
        // unused nor consumed fichas accumulate, and a trinca resets the streak.
        const streak=state.outcome==='draw'?(state.shift?.streak??0)+1:0;
        const award=streak>=spec.drawsForShift;
        return { ...state, ...(state.shift?{shift:{streak:award?0:streak,[FIRST]:award,[SECOND]:award}}:{}), active, round, visits, turn,
          phase: 'choose', board: Array(spec.boardCells).fill(null), outcome: null, line: [],
          winner: null, dmg: 0, strike:null, target: null, lastMove: null };
      }
    }
    const { resolved, scores, remaining } = withScore(state.hp);
    const winner = scores[FIRST] === scores[SECOND] ? 'draw' : scores[FIRST] > scores[SECOND] ? FIRST : SECOND;
    return { ...state, resolved, scores, remaining, phase: 'match_over', winner };
  }

  function cpuMove(state) {
    if (!state || state.mode!=='solo' || state.phase!=='choose' || state.turn===state.player) return -1;
    return cpu.choose(state,state.difficulty);
  }

  // Keep the regular difficulty policy unless one of the parties can still
  // move a mark. Compare concrete tactics in an isolated, feature-only branch.
  function cpuAction(state){
    const normal=cpuMove(state);
    if(normal<0||(!state.shift?.[FIRST]&&!state.shift?.[SECOND]))return normal;
    const mark=state.turn, enemy=opposing(mark);
    const actions=(board,who,has)=>{
      const result=[];
      for(let to=0;to<spec.boardCells;to++)if(board[to]===null){
        result.push(to);
        if(has)for(let from=0;from<spec.boardCells;from++)if(board[from]===who)result.push({from,to});
      }
      return result;
    };
    const apply=(b,a,who)=>{
      const n=b.slice();
      if(typeof a==='number')n[a]=who;
      else{n[a.from]=null;n[a.to]=who;}
      return n;
    };
    const score=a=>{
      const b=apply(state.board,a,mark);
      if(winningLine(b))return 100;
      if(!b.includes(null))return 0;
      const reply=actions(b,enemy,state.shift?.[enemy]);
      const threats=reply.filter(x=>winningLine(apply(b,x,enemy))).length;
      if(threats)return -60-Math.min(threats,12);
      const shifted=typeof a==='object';
      const ownThreats=actions(b,mark,!shifted&&state.shift?.[mark]).filter(x=>winningLine(apply(b,x,mark))).length;
      // Saving a fiche beats using it for the same board value.
      return Math.min(ownThreats,4)*4 + (shifted?-.5:0) + (a===normal?.75:0);
    };
    const baseline=score(normal);
    const wouldDraw=state.board.filter(x=>x===null).length===1&&!winningLine(apply(state.board,normal,mark));
    const easier=state.difficulty===spec.ranked.easy||state.difficulty===spec.ranked.medium;
    let best=normal,grade=baseline;
    for(const a of actions(state.board,mark,state.shift?.[mark])){
      // Preserve the casual profile's occasional missed blocks/placements. It
      // still knows how to spend its own fiche on a concrete tactical payoff.
      if(easier&&typeof a==='number')continue;
      const tactical=score(a);
      // If the only placement draws, keep the table alive with a safe
      // displacement. Never make that exception if the reply wins outright.
      const g=tactical+(wouldDraw&&typeof a==='object'&&tactical>=-0.5?1:0);
      if(g>grade){best=a;grade=g;}
    }
    return best;
  }

  const {forestStage,forestVitality}=presentation;
  // The ranked constructor never consumes a saved lineup, upgrades, wallet or campaign.
  // Bump RANKED_RULES_VERSION when modifying rules that affect a recorded duel.
  const RANKED_RULES_VERSION=1;
  function newRankedGame({faction,level,seed}={}){
    return newGame({mode:'solo',player:faction,seed,difficulty:level,cpuPolicy:spec.rated});
  }
  return Object.freeze({ newGame, newRankedGame, RANKED_RULES_VERSION, play, slide, canShift, next, cpuMove, cpuAction, forestStage, forestVitality, PAIR_COUNT: COUNT, resolveDifficulty:cpu.normalize, fighters:balance.fighters, teams:balance.teams });
}
const api=Object.freeze({cpu:cpuEngine,arena:arenaEngine});
if(typeof module==='object'&&module.exports)module.exports=api;else root.OficinaArena=api;
})(globalThis);
