/* Oficina Web: reusable version-1 roster, rewards, upgrade and currency transactions. */
(function(root){
'use strict';
function compile(oficina,policy) {
 const {slots,sides:SIDES,knockout:KO,victory:BONUS_WIN,other:BONUS_OTHER}=policy;
 const amount=x=>Number.isSafeInteger(x)&&x>=0;
 if(!Number.isInteger(slots)||slots<1||slots>28||SIDES.length!==2||new Set(SIDES).size!==2||
    ![KO,BONUS_WIN,BONUS_OTHER,policy.starterStipend].every(amount))throw new Error('Invalid Oficina wallet policy');
 const endBit=1<<slots, allBits=2*endBit-1;
 const own=(obj,k)=>Object.prototype.hasOwnProperty.call(obj,k);
 const validId=id=>typeof id==='string'&&/^[A-Za-z0-9][A-Za-z0-9_-]{0,47}$/.test(id)&&id!=='constructor';
 const validMark=x=>SIDES.includes(x);
 const upgradeCost=rank=>policy.upgradeCost[rank]??null;
 function create(spec,store=null,memory={},key=policy.defaultKey){
  function teamIDs(side){
   const t=spec?.teams?.[side];
   return Array.isArray(t)?t.filter((id,i)=>validId(id)&&t.indexOf(id)===i).slice(0,slots):[];
  }
  const teams=Object.fromEntries(SIDES.map(side=>[side,teamIDs(side)]));
  function fighter(id){
   const map=spec?.fighters;
   if(!validId(id)||!map||!own(map,id))return null;
   const f=map[id];
   return f&&validMark(f.mark)?f:null;
  }
  function initial(){
   return {
    version:1,revision:0,coins:0,firstStop:false,
    owned:Object.fromEntries(SIDES.flatMap(side=>teams[side]).map(id=>[id,1])),
    lineups:Object.fromEntries(SIDES.map(side=>[side,teams[side].slice()])),rewards:Object.create(null)
   };
  }
  function restore(src){
   if(!src||src.version!==1||!amount(src.revision)||!amount(src.coins))return null;
   const data=initial();
   data.revision=src.revision;data.coins=src.coins;data.firstStop=src.firstStop===true;
   for(const [id,rank] of Object.entries(src.owned??{})){
    if(fighter(id)&&Number.isInteger(rank)&&rank>=1&&rank<=3)data.owned[id]=rank;
   }
   for(const side of SIDES){
    const list=Array.isArray(src.lineups?.[side])?src.lineups[side]:[];
    const good=list.slice(0,slots).every(id=>fighter(id)?.mark===side&&own(data.owned,id));
    if(list.length===slots&&good&&new Set(list).size===slots)data.lineups[side]=list.slice();
   }
   for(const [m,bits] of Object.entries(src.rewards??{})){
    if(/^m:[ -~]{1,144}$/.test(m)&&Number.isInteger(bits)&&bits>=1&&bits<=allBits)data.rewards[m]=bits;
   }
   return data;
  }
  const journal=oficina.journal({read:k=>store?.getItem(k),write:(k,v)=>store?.setItem(k,v),
    key,memory,validate:restore,initial,revision:d=>d.revision});
  const load=journal.get;
  function save(d){
   d.revision+=1;
   journal.save(d);
  }
  function view(d){
   return {coins:d.coins,owned:{...d.owned},lineups:Object.fromEntries(SIDES.map(side=>[side,d.lineups[side].slice()]))};
  }
  const result=(d,ok,reason,details)=>({ok,reason,state:view(d),...details});
  function read(){return view(load());}
  // A single starter stipend per save, never a replayable match bonus.
 function firstStop(){
  const d=load();
  if(d.firstStop)return result(d,false,'duplicate',{earned:0});
  const earned=Math.max(0,policy.starterStipend-d.coins);
  d.coins+=earned;d.firstStop=true;save(d);
  return result(d,true,'first-stop',{earned});
 }
 function buy(id){
   const d=load(), f=fighter(id);
   if(!f||!amount(f.price))return result(d,false,'invalid');
   if(own(d.owned,id))return result(d,false,'owned');
   if(d.coins<f.price)return result(d,false,'coins');
   d.coins-=f.price;d.owned[id]=1;save(d);
   return result(d,true,'bought',{id});
  }
  function rankCost(id,destination){
   if(destination!==2&&destination!==3)return null;
   const f=fighter(id);if(!f)return null;
   const price=f.upgrade?.[destination];
   return amount(price)&&price>0?price:upgradeCost(destination-1);
  }
  function upgrade(id){
   const d=load(),f=fighter(id);
   if(!f||!own(d.owned,id))return result(d,false,'not-owned');
   const rank=d.owned[id], cost=rankCost(id,rank+1);
   if(cost==null)return result(d,false,'max');
   if(d.coins<cost)return result(d,false,'coins');
   d.coins-=cost;d.owned[id]=rank+1;save(d);
   return result(d,true,'upgraded',{id,rank:rank+1});
  }
  function equip(id,lane){
   const d=load(),f=fighter(id);
   if(!f||!own(d.owned,id))return result(d,false,'not-owned');
   if(!Number.isInteger(lane)||lane<0||lane>=slots)return result(d,false,'lane');
   const list=d.lineups[f.mark];
   if(list.length!==slots)return result(d,false,'formation');
   const old=list.indexOf(id);
   if(old===lane)return result(d,false,'equipped');
   if(old>=0)list[old]=list[lane];
   list[lane]=id;save(d);
   return result(d,true,'equipped',{id,lane,mark:f.mark});
  }
  function reward({matchId,slot,player,mode,kind,winner}={}){
   const d=load(), bad=(reason)=>result(d,false,reason,{earned:0});
   if(mode!==policy.rewardMode||!validMark(player))return bad('mode');
   if(typeof matchId!=='string'||!matchId.trim()||!/^[ -~]{1,144}$/.test(matchId))return bad('match');
   let bit,value;
   if(kind==='ko'){
    if(winner!==player||!Number.isInteger(slot)||slot<0||slot>=slots)return bad('ko');
    bit=1<<slot;value=KO;
   }else if(kind==='match'){
    if(!validMark(winner)&&winner!=='draw')return bad('winner');
    bit=endBit;value=winner===player?BONUS_WIN:BONUS_OTHER;
   }else return bad('kind');
   const k='m:'+matchId, mask=d.rewards[k]??0;
   if(mask&bit)return bad('duplicate');
   d.rewards[k]=mask|bit;d.coins+=value;save(d);
   return result(d,true,'rewarded',{earned:value});
  }
  // Presentation only: restore the tally without granting already recorded rewards.
  function earnedFor(matchId,{player,winner}={}){
   if(typeof matchId!=='string'||!matchId.trim()||!/^[ -~]{1,144}$/.test(matchId))return 0;
   const mask=load().rewards['m:'+matchId]??0;
   let total=0;
   for(let slot=0;slot<slots;slot++)if(mask&(1<<slot))total+=KO;
   if((mask&endBit)&&validMark(player)&&(validMark(winner)||winner==='draw'))total+=winner===player?BONUS_WIN:BONUS_OTHER;
   return total;
  }
  return Object.freeze({read,buy,upgrade,equip,reward,earnedFor,firstStop,upgradeCost,rankCost});
 }
 return Object.freeze({create});
}
const api=Object.freeze({compile});
if(typeof module==='object'&&module.exports)module.exports=api;else root.OficinaWallet=api;
})(globalThis);
