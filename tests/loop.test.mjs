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
import {mock} from './provider.mjs';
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
