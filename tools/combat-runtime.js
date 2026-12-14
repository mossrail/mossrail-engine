/* Oficina: deterministic turn effects for a grid. No DOM, audio, storage or game identities. */
(function(root,factory){
 const api=factory();
 if(typeof module==='object'&&module.exports)module.exports=api;
 else root.OficinaCombat=api;
})(globalThis,function(){
 'use strict';
 function compile(spec){
  if(spec?.version!==1||!Array.isArray(spec.lines)||!Array.isArray(spec.corners)||!Array.isArray(spec.edges))throw new Error('Invalid combat program');
  const {lines,corners,edges}=spec, C=spec.center;
  function features(board,line,at,mark,aHp,dHp,aMax,dMax){
   const known=mark==='X'||mark==='O',enemy=mark==='X'?'O':'X';
   let wins=known?lines.filter(w=>w.every(i=>board[i]===mark)):[];
   if(!wins.length&&line.length===3)wins=[line];
   const n=board.filter(m=>m==='X'||m==='O').length;
   const column=w=>w.length===3&&w.every(i=>i%3===w[0]%3);
   const diagonal=w=>w.length===3&&w.includes(C)&&w.filter(i=>corners.includes(i)).length===2;
   const d=wins.some(diagonal), corner=corners.includes(at);
   const four=board.filter(m=>m===enemy).length>=4;
   const centerLine=wins.some(w=>w.includes(C)), low=2*aHp<=aMax;
   return {
    hasLine:wins.length>0,center:at===C,seventh:n===7,second:n>=6&&n%2===0,first:n>=5&&n%2===1,
    horizontal:wins.some(w=>Math.floor(w[0]/3)===Math.floor(w[2]/3)),vertical:wins.some(column),
    diagonal:d,edgeDiagonal:d&&corner,edge:edges.includes(at),corner,
    middleRow:wins.some(w=>w[0]===3&&w[2]===5),innerColumn:wins.some(w=>w[0]===1&&w[2]===7),
    outerColumn:wins.some(w=>column(w)&&w[0]!==1),outerLine:wins.some(w=>!w.includes(C)),centerLine,
    early:n>=5&&n<=6,fifth:n===5,late:n>=8,last:n===9,rivalOwnCenter:board[C]===enemy,
    rivalCorner:corners.filter(i=>board[i]===enemy).length>=2,rivalEdges:edges.filter(i=>board[i]===enemy).length>=2,
    rivalFour:four,hurt:2*dHp<=dMax,low,
    knownEnemyCenter:known&&board[C]===enemy,knownRivalFour:known&&four,defenderWounded:dHp<dMax,defenderFull:dHp===dMax
   };
  }
  function hit(fighters,q){
   const {attackerId,defenderId,attackerHp,defenderHp,board=[],line=[],lastMove,mark,attackerRank=1,defenderRank=1}=q;
   const a=Object.hasOwn(fighters,attackerId)?fighters[attackerId]:null;
   const d=Object.hasOwn(fighters,defenderId)?fighters[defenderId]:null;
   if(!a||!d)throw new RangeError('Combatente sem configuração de equilíbrio.');
   const am=a.maxHp+(attackerRank>=3?2:0),dm=d.maxHp+(defenderRank>=3?2:0), trained=attackerRank>=2?1:0;
   const f=features(board,line,lastMove,mark,attackerHp,defenderHp,am,dm);
   const when=(id,group)=>Object.hasOwn(spec[group],id)?spec[group][id]:[];
   const first=rows=>rows.find(r=>Object.hasOwn(f,r[0])&&f[r[0]])?.[1]??0;
   const bonusRules=when(attackerId,'bonuses');
   const phase=(p,k)=>p.skill?.kind===k&&f.hasLine&&Object.hasOwn(f,p.skill.when)&&f[p.skill.when]?p.skill.points:0;
   const bonus=(bonusRules.length?first(bonusRules):first([[a.trigger,2]]))||phase(a,'bonus');
   const blocked=first(when(defenderId,'blocks'))||phase(d,'block');
   const recovery=first(when(attackerId,'heals'))||phase(a,'heal');
   const heal=attackerHp>0?Math.max(0,Math.min(recovery,am-attackerHp)):0;
   const rawDamage=Math.max(1,a.baseDamage+trained+bonus-blocked),damage=Math.max(0,Math.min(defenderHp,rawDamage));
   const effects=[];
   if(bonus)effects.push({id:a.id,label:a.effect,amount:bonus,kind:'bonus'});
   if(blocked)effects.push({id:d.id,label:d.effect,amount:blocked,kind:'block'});
   if(heal)effects.push({id:a.id,label:a.effect,amount:heal,kind:'heal'});
   return {damage,rawDamage,heal,bonus,blocked,effects};
  }
  return Object.freeze({hit});
 }
 return Object.freeze({compile});
});
