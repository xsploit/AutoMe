import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync,existsSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {spawn} from 'node:child_process';
import {loop} from '../loop.mjs';
import {worker} from '../t3-autome/worker.mjs';
import {saveProject,seed} from '../t3-autome/project.mjs';

const temp=()=>mkdtempSync(join(tmpdir(),'autome-offline-'));
// Spawn Node fixtures in place of both provider CLIs. Exercise the real transport parsers.
const mock=String.raw`
const {createInterface}=require('node:readline');
const [api,turn,q,expected,answer,route]=process.argv.slice(1);
const send=x=>console.log(JSON.stringify(x));
const check=require('node:assert/strict');
createInterface({input:process.stdin}).on('line',raw=>{
 const evt=JSON.parse(raw),p=evt.params;
 if(api==='claude'){
   check.equal(evt.message.content,expected);
   const session_id=evt.session_id;
   send({type:'system',subtype:'init',model:'claude-offline',session_id});
   send({type:'result',session_id,subtype:'success',result:answer});
   send({type:'prompt_suggestion',session_id,suggestion:q});
 }else if(evt.id===1)send({id:1,result:{}});
 else if(evt.id===2){
   check.equal(evt.method,route==='codex'&&turn!=='1'?'thread/resume':'thread/start');
   if(evt.method==='thread/resume')check.equal(p.threadId,'offline');
   if(turn!=='1')check.ok(p.developerInstructions.includes('hello.js'));
   send({id:2,result:{model:'offline',thread:{id:'offline'},sandbox:{type:'readOnly'},approvalPolicy:'never'}});
 }else if(evt.id===3){
   check.equal(p.input[0].text,expected);
   send({id:3,result:{turn:{id:turn}}});
   send({method:'item/completed',params:{threadId:'offline',turnId:turn,item:{type:'agentMessage',text:answer}}});
   send({method:'turn/completed',params:{threadId:'offline',turn:{id:turn,status:'completed'}}});
 }else if(evt.id===4){
   check.equal(p.expectedTurnId,turn);
   send({id:4,result:{sourceTurnId:turn,responseId:'answer-'+turn,text:q}});
 }
});`;
for(const route of ['claude','codex','review'])test(route+' loops exact predictions and produces versioned code',async()=>{
  const base=temp(),seen=[];
  const prompts=['Write a greeting','  Add a name argument  ','What about an empty name?','One more question'];
  function invoke(job){
    const i=job.turn-1;
    assert.equal(job.prompt,prompts[i]);
    return worker(job,(cmd,args,options)=>{
      const api=args[0]==='app-server'?'codex':'claude';
      seen.push(api);
      if(api==='claude'){
        const instructions=readFileSync(args[args.indexOf('--append-system-prompt-file')+1],'utf8');
        assert.match(instructions,/Implement the requested code/);
        if(i>0)assert.match(instructions,/hello.js/);
      }
      if(api==='claude'&&route==='claude'&&i>0)assert.ok(args.includes('--resume'));
      const answer=(route==='review'&&api==='codex')?'Review only.\n```file bad.js\nno\n```':'Revision '+i+'\n```file src/hello.js\nexport const revision='+i+';\n```';
      return spawn(process.execPath,['-e',mock,api,String(job.turn),prompts[i+1],prompts[i],answer,route],options);
    });
  }
  const result=await loop({base,goal:prompts[0],route,code:true},invoke,()=>{});
  assert.equal(result.status,'CAP');
  assert.deepEqual(seen,route==='review'?['claude','codex','claude']:[route,route,route]);
  const folder=join(base,'runs',result.session);
  assert.equal(readFileSync(join(folder,result.project,'src/hello.js'),'utf8'),'export const revision=2;\n');
  assert.equal(readFileSync(join(folder,'project-1/src/hello.js'),'utf8'),'export const revision=0;\n');
  if(route==='review')assert.equal(existsSync(join(folder,'project-2')),false);
  assert.equal(existsSync(join(folder,'4.input.txt')),false);
});
test('no guessed fallback, repeat, action, or turn seven',async()=>{
  for(const q of [null,'','  ','GOAL!','Please push to main','/command']){
    let calls=0;
    const r=await loop({goal:'goal',base:temp()},async job=>{
      calls++;return {...job,id:job.session,provider:'Claude',answer:'ok',event:q===null?null:{suggestion:q}};
    },()=>{});
    assert.equal(r.status,'HELD');assert.equal(calls,1);
  }
  await assert.rejects(loop({goal:'goal',limit:7}),/1 to 6/);
});
test('explicit seed files remain untouched and paths cannot escape the output',()=>{
  const base=temp();writeFileSync(join(base,'one.js'),'original');
  const files=seed(['one.js'],base);
  saveProject(base,1,files,'```file one.js\nupdated\n```');
  assert.equal(readFileSync(join(base,'one.js'),'utf8'),'original');
  for(const path of ['../outside','/etc','D:/file','x\\file','.git/config','nul.js','file:stream','dir/../out']){
    assert.throws(()=>saveProject(base,2,files,'```file '+path+'\nhello\n```'),/Invalid/);
    assert.equal(existsSync(join(base,'project-2')),false);
  }
});
