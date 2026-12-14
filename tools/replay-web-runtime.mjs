/* Oficina Web: authoritative, deterministic verifier for player action traces. */
export function verifyRoundReplay(rules, ticket, turns, contract) {
 const {maxMoves,maxCell,roundDelay,drawDelay,cpuDelay}=contract;
 if(!Array.isArray(turns)||!turns.length||turns.length>maxMoves||
    turns.some(tile=>!Number.isInteger(tile)||tile<0||tile>maxCell))return null;
 let state=rules.newRankedGame(ticket),consumed=0,minTime=0;
 for(let steps=0;steps<=maxMoves*2+1;steps++){
  if(state.phase==='match_over')return consumed===turns.length&&state.winner===ticket.faction
   ?{score:state.scores[ticket.faction],moves:consumed,minTime}:null;
  if(state.phase==='round_over'){
   minTime+=state.outcome==='draw'?drawDelay:roundDelay;
   state=rules.next(state);
  }
  const human=state.turn===state.player;
  if(!human)minTime+=cpuDelay;
  const move=human?turns[consumed++]:rules.cpuMove(state);
  const next=rules.play(state,move);
  if(next===state)return null;
  state=next;
 }
 return null;
}
