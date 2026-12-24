import {test} from 'node:test';
import assert from 'node:assert/strict';
import {checkEvent,worker} from './worker.mjs';
import {bindSample} from './codex.mjs';
import {mkdtempSync,readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {randomUUID} from 'node:crypto';
test('Claude events bind and fail closed',()=>{
 const state={id:randomUUID()};
 const e={type:'prompt_suggestion',session_id:state.id,suggestion:'run that test'};
 assert.throws(()=>checkEvent(state,{...e,session_id:'different'}));
 assert.throws(()=>checkEvent(state,{...e,session_id:undefined}));
 checkEvent(state,e);
 assert.equal(state.event.suggestion,e.suggestion);
 assert.throws(()=>checkEvent(state,e));
 assert.throws(()=>checkEvent(state,{type:'assistant',message:{content:[{type:'tool_use'}]}}));
});
test('Codex requires matching source and response ID, preserves silence',()=>{
 const e={text:'  verify timing  ',sourceTurnId:'a',responseId:'r'};
 assert.equal(bindSample(e,'b','a').suggestion,e.text);
 assert.throws(()=>bindSample(e,'b','c'));
 assert.throws(()=>bindSample({...e,responseId:''},'b','a'));
 assert.equal(bindSample({...e,text:''},'b','a'),null);
 assert.equal(bindSample(null,'b','a'),null);
});
test('no invented automatic followup or seventh turn',async()=>{
 const base=mkdtempSync(join(tmpdir(),'autome-test-')),session=randomUUID(),dir=join(base,'runs',session);
 mkdirSync(dir,{recursive:true});
 writeFileSync(join(dir,'1.json'),JSON.stringify({id:session,turn:1,prompt:'goal',event:{suggestion:'verified'}}));
 const args={base,session,turn:2,prompt:'invented',goal:'goal'};
 await assert.rejects(worker(args),/native suggestion/);
 await assert.rejects(worker({...args,turn:7}),/Invalid job/);
});
import vm from 'node:vm';
const script=readFileSync(new URL('./autome-guided.ts',import.meta.url),'utf8').replace(/^import .*$/gm,'');
function simulate({mode='gpt',next=i=>'test '+i,decision='CONTINUE',reply,wrong=false,code=false,agentResult}={}){
 const approvals=[],checks=[],inputs=[],dir=mkdtempSync(join(tmpdir(),'autome-sim-'));
 const id=randomUUID();mkdirSync(join(dir,'runs',id),{recursive:true});
 let job;
 const emit=function*(x){return x};
 const T3={
  workflow:(name,schema,f)=>job=f,title:emit,stop:emit,
  step:function*(name,opts,f){return f()},
  agent:{try:function*(k){checks.push(k);if(agentResult)return agentResult(k);return {value:{decision,reason:'tested'}}}},
  ask:function*(k){approvals.push(k);return reply?{value:reply}:undefined}
 };
 const ctx={T3,Effect:{sync:f=>f,promise:f=>f,fn:f=>f},Schema:{Struct:x=>x,optional:x=>x},Option:{isNone:x=>!x},join,homedir:()=>dir,readFileSync:()=>dir,writeFileSync,randomUUID:()=>id};
 vm.runInNewContext(script,ctx);
 ctx.execute=({turn,prompt,human,code:active})=>{
  assert.equal(active,code);
  inputs.push([prompt,human]);
  return JSON.stringify({id:wrong?'other':id,turn,prompt,answer:'ok',event:{suggestion:next(turn)}});
 };
 const result=job({goal:'test zero',mode,code}).next().value;
 return {result,checks,approvals,inputs};
}
test('actual workflow gates after three and never exceeds six',()=>{
 const x=simulate();
 assert.equal(x.result.status,'CAP');assert.equal(x.inputs.length,6);
 assert.deepEqual(x.checks,['gpt-decision-3','gpt-decision-6']);assert.equal(x.approvals.length,0);
 for(const decision of ['ASK','STOP','COMPLETE','bad'])assert.equal(simulate({decision}).inputs.length,3);
 assert.equal(simulate({wrong:true}).result,'Unexpected response');
});
test('actual workflow guards invalid suggestions, repeats and risk before forwarding',()=>{
 for(const word of ['','...','delete files','https://example.com','test the zero','/command']){
  const x=simulate({next:()=>word});
  assert.equal(x.result.status,'HELD');assert.equal(x.inputs.length,1);
 }
});
test('batch and each modes honor human controls',()=>{
 assert.equal(simulate({mode:'batch'}).inputs.length,3);
 assert.equal(simulate({mode:'each',reply:{choice:'Stop'}}).inputs.length,1);
 assert.equal(simulate({mode:'each',reply:{choice:'Replace',reason:'install this'}}).inputs.length,1);
 assert.deepEqual(simulate({mode:'each',reply:{choice:'Replace',reason:'inspect case'}}).inputs[1],['inspect case',true]);
});
test('completed receipt is reusable, interrupted requests cannot be duplicated',async()=>{
 const base=mkdtempSync(join(tmpdir(),'autome-replay-')),session=randomUUID(),dir=join(base,'runs',session);
 mkdirSync(dir,{recursive:true});
 const args={base,session,turn:1,goal:'test',prompt:'test'};
 writeFileSync(join(dir,'1.input.txt'),'test');
 await assert.rejects(worker(args),/Interrupted/);
 writeFileSync(join(dir,'1.json'),JSON.stringify({id:session,turn:1,prompt:'test',answer:'ok',source:'goal',provider:'Claude'}));
 assert.equal((await worker(args)).answer,'ok');
 await assert.rejects(worker({...args,goal:'different',prompt:'different'}),/Mismatched/);
 assert.throws(()=>checkEvent({id:session},{type:'result',subtype:'success',result:'unbound'}));
});
test('final verdict and safety reason survive the cap',()=>{
 const x=simulate({agentResult:k=>({value:{decision:k.endsWith('6')?'COMPLETE':'CONTINUE',reason:k}})});
 assert.equal(x.result.status,'COMPLETE');
 assert.equal(x.result.reason,'gpt-decision-6');
 const held=simulate({next:i=>i===6?'':'case '+i});
 assert.equal(held.result.status,'HELD');
 assert.match(held.result.reason,/Missing/);
 const y=simulate({decision:'STOP',next:()=>''});
 assert.equal(y.result.status,'STOP');
 assert.match(y.result.reason,/Missing.*tested/);
 assert.deepEqual(simulate({mode:'batch',reply:{choice:'Replace',reason:'check fit'}}).inputs[3],['check fit',true]);
 for(const a of [{outcome:'failed',reason:'down'},{outcome:'timeout'},undefined]){
   const result=simulate({agentResult:()=>a});
   assert.match(result.result,/No supervisor decision/);assert.equal(result.inputs.length,3);
 }
});

test('default mode asks before sending a suggestion',()=>{
 const run=simulate({mode:null});
 assert.equal(run.inputs.length,1);
 assert.deepEqual(run.approvals,['approve-1']);
});

test('T3 code mode keeps the same review gates and cap',()=>{
 const x=simulate({code:true});
 assert.equal(x.inputs.length,6);
 assert.deepEqual(x.checks,['gpt-decision-3','gpt-decision-6']);
 assert.equal(simulate({code:true,mode:'each'}).inputs.length,1);
});
