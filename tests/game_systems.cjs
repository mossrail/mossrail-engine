const assert = require('node:assert/strict');
const {saves, actions, connectInput, catalog} = require('../tools/game-systems-web-runtime.js');
const memory = new Map();
const storage = {
 getItem: key => memory.get(key) ?? null,
 setItem: (key,data) => memory.set(key,data),
};
const opts = {storage,key:'fixture',version:2,initial:()=>({seeds:0}),
 validate:d=>Number.isInteger(d?.seeds) && d.seeds >= 0,
 migrations:{1:d=>({seeds:d.score})}};
const a = saves(opts), b = saves(opts);
assert.deepEqual(a.load(),{status:'new',data:{seeds:0}});
assert.equal(a.save({seeds:-1}).status,'invalid');
assert.equal(a.save({seeds:1}).revision,1);
assert.equal(b.load().data.seeds,1);
assert.equal(a.save({seeds:2}).revision,2);
assert.equal(b.save({seeds:5}).status,'conflict');
memory.set('fixture:b','{broken');
assert.deepEqual(b.load(),{status:'recovered',data:{seeds:1}});
assert.equal(b.save({seeds:9}).revision,2);
assert.equal(a.save({seeds:5}).status,'conflict'); // Recovery reused revision 2.
assert.deepEqual(a.load(),{status:'ok',data:{seeds:9}});
memory.clear();
memory.set('fixture:a','{"version":1,"revision":4,"data":{"score":7}}');
assert.deepEqual(a.load(),{status:'migrated',data:{seeds:7}});
assert.equal(a.save({seeds:8}).revision,5);
assert.equal(JSON.parse(memory.get('fixture:b')).version,2);
memory.set('fixture:b','{"version":3,"revision":6,"data":{"new":1}}');
const snapshot = [...memory];
assert.equal(a.load().status,'future');
assert.equal(a.save({seeds:3}).status,'future');
assert.deepEqual([...memory],snapshot);
memory.set('fixture:a','null'); memory.set('fixture:b','[]');
assert.equal(a.load().status,'corrupt'); assert.equal(a.save({seeds:1}).status,'corrupt');
memory.clear();
assert.equal(saves({...opts,maxChars:8}).save({seeds:1}).status,'oversized');
const blocked = saves({...opts,storage:{...storage,setItem:()=>{throw Error('quota')}}});
assert.equal(blocked.save({seeds:1}).status,'unavailable');
assert.equal(blocked.load().status,'new');
assert.equal(saves({...opts,storage:{...storage,getItem:()=>{throw Error('denied')}}}).load().status,'unavailable');
const state=actions();
state.set('key:a',['left']);
state.set('pad:0',['left']);
assert.deepEqual([...state.sample().pressed],['left']);
state.set('key:a',[]);
assert.deepEqual([...state.sample().down],['left']);
state.set('pad:0',[]);
assert.deepEqual([...state.sample().released],['left']);
state.set('touch:1',['left']);
state.set('touch:1',[]);
const frame=state.sample();
assert(frame.pressed.has('left') && frame.released.has('left') && !frame.down.has('left'));
let gamepads=[];
const win=new EventTarget(), surface=new EventTarget();
win.navigator={getGamepads:()=>gamepads};
const conn=connectInput({win,surface,actions:state,pads:{0:'jump'},axis:{0:['left','right']}});
gamepads=[{connected:true,mapping:'standard',index:0,buttons:[{pressed:true}],axes:[-.23]}];
conn.pollGamepads();assert.deepEqual([...state.sample().pressed],['jump']);
gamepads[0].axes[0]=-.9;conn.pollGamepads();assert.deepEqual([...state.sample().pressed],['left']);
gamepads=[];conn.pollGamepads();assert.deepEqual([...state.sample().released],['jump','left']);
conn.dispose();
const c=catalog({fallback:'pt-BR',locales:{'pt-BR':{hello:'Oi {name}',other:'e aí'},en:{hello:'Hi {name}'}}});
assert.equal(c.select('EN-gb'),'en');
assert.equal(c.select('invalid_region'),'pt-BR');
assert.equal(c.text('en-GB','hello',{name:'Edu'}),'Hi Edu');
assert.equal(c.text('en','other'),'e aí');
assert.equal(c.text('pt-BR','unknown'),'unknown');
console.log('OK save migration/recovery/conflict/compatibility/quota; input/source aggregation & pad polling; locale fallback');
