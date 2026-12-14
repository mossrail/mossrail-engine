'use strict';
// Isolated browser probe of synchronous decision time in an Oficina Web arena.
const {chromium}=require(process.env.PLAYWRIGHT_CORE||'playwright-core');
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {createHash}=require('node:crypto');
async function main(){
 const input=path.resolve(process.argv[2]||'');
 const output=process.argv[3];
 if(!process.argv[2]||!output)throw Error('Usage: node profile_arena_web.cjs HTML TRACE.jsonl');
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM,args:['--no-sandbox','--mute-audio']});
 try{
  const context=await browser.newContext({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
  await context.route(/^https?:/,r=>r.abort());
  const page=await context.newPage();
  await page.goto(pathToFileURL(input).href);
  const ready=page.frameLocator('iframe[title="Arena dos Seis Pares"]').locator('#board button').first();
  await ready.waitFor();
  const data=await ready.evaluate(()=>{
   if(typeof ArenaRules.cpuMove!=='function')throw Error('No arena CPU');
   const state=ArenaRules.newGame({mode:'solo',player:'X',difficulty:'impossivel'});
   const cases=[[0],[4],[0,4,8],[1,4,5],[2,0,3],[0,1,3,8,4],[8,2,4,6,7],[2,7,4,1,8]];
   const inputs=cases.map(c=>{
    const board=Array(9).fill(null);
    c.forEach((i,n)=>{board[i]=(n%2?'O':'X')});
    return {...state,board,turn:'O',player:'X',difficulty:'impossivel',moves:c.length,phase:'choose'};
   });
   const found=[];
   for(let tick=0;tick<600;tick++){
    const sample=inputs[tick%inputs.length], start=performance.now();
    const choice=ArenaRules.cpuMove(sample), elapsed=performance.now()-start;
    if(!Number.isInteger(choice)||choice<0||choice>8||sample.board[choice]) throw Error('Illegal move in bench '+tick);
    found.push({tick,duration_ns:Math.round(elapsed*1e6)});
   }
   return found;
  });
  fs.writeFileSync(output,data.map(x=>JSON.stringify(x)).join('\n')+'\n',{flag:'wx'});
  console.log(JSON.stringify({tool:'profile_arena_web',mode:'CPU move synchronous, no rendering',
    browser:browser.version(),samples:data.length,sha256:createHash('sha256').update(fs.readFileSync(input)).digest('hex')}));
 }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1});
