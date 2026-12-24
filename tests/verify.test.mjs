import {test} from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdtempSync,readFileSync,writeFileSync,existsSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {fileURLToPath} from 'node:url';
import {loop} from '../loop.mjs';
import {worker} from '../t3-autome/worker.mjs';
import {checker,verdict} from '../t3-autome/verify.mjs';
import {mock} from './provider.mjs';

const temp=()=>mkdtempSync(join(tmpdir(),'autome-check-'));
const check=fileURLToPath(new URL('../examples/check-clock.mjs',import.meta.url));
const goal='Validate the time';
const clock=pattern=>'\x60\x60\x60file clock.json\n'+JSON.stringify({pattern})+'\n\x60\x60\x60';
const bad=clock('^[0-9]{2}:[0-9]{2}$'),good=clock('^(?:[01][0-9]|2[0-3]):[0-5][0-9]$');
const review=decision=>JSON.stringify({decision,detail:'Check the upper bound.'});
const quiet=()=>{};

async function run(answers,suggestions,options={},inspect=()=>{}){
  const base=temp(),prompts=[];
  const result=await loop({base,goal,route:'verify',check,...options},async job=>{
    const i=job.turn-1;
    prompts.push(job.prompt);
    const item=await worker(job,(cmd,args,opts)=>{
      const api=i%2?'codex':'claude';
      if(api==='claude'&&i>0){
        const data=readFileSync(args[args.indexOf('--append-system-prompt-file')+1],'utf8');
        assert.match(data,/Check the upper bound/);
        assert.match(data,/10010 clock cases passed/);
      }
      assert.ok(answers[i]);
      return spawn(process.execPath,['-e',mock,api,String(i+1),suggestions[i]??'',job.prompt,answers[i],'verify'],opts);
    });
    inspect(item,join(base,'runs',job.session));
    return item;
  },quiet);
  const dir=join(base,'runs',result.session);
  const read=name=>JSON.parse(readFileSync(join(dir,name+'.json'),'utf8'));
  return {result,read,dir,prompts};
}
test('Claude → check → Codex → exact sample → fix and recheck, with independent receipts',async()=>{
  const qa='  Is 25:00 valid?  ',qb=' Fix the hour range  ',qc='Can you verify now?';
  const {result,read,prompts,dir}=await run([bad,review('REVISE'),good,review('PASS')],[qa,qb,qc,'More?']);
  assert.deepEqual(prompts,[goal,qa,qb,qc]);
  assert.equal(result.status,'COMPLETE');
  assert.equal(read(1).event.type,'prompt_suggestion');
  assert.equal(read(2).event.type,'thread/sample');
  assert.equal(read('check-1').passed,false);
  assert.equal(read('check-3').passed,true);
  assert.deepEqual(read(4).check,read('check-3'));
  assert.equal(read('result').check.snapshot,read(4).check.snapshot);
  assert.notEqual(read(2).check.snapshot,read(4).check.snapshot);
  assert.equal(existsSync(join(dir,'5.input.txt')),false);
});
test('neither a PASS on failing tests nor green tests alone can finish',async()=>{
  const a=await run([bad,review('PASS')],['Review?','Fix?'],{limit:2});
  const b=await run([good,review('REVISE')],['Review?','Fix?'],{limit:2});
  const c=await run([good,review('REVISE')],['Review?'],{limit:2});
  assert.equal(a.result.status,'CAP');
  assert.equal(b.result.status,'CAP');
  assert.equal(c.result.status,'CAP');
  assert.match(c.result.reason,/Check the upper bound/);
});
test('held drafts never reach reviewers, but completed revisions still get verified',async()=>{
  for(const q of ['push it',goal]){
    const {read,result,prompts}=await run([bad,review('REVISE')],[q,'Try again']);
    assert.deepEqual(prompts,[goal,goal]);
    assert.equal(read(2).source,'verification');
    assert.equal(result.status,'HELD');
  }
  const done=await run([good,review('PASS')],[]);
  assert.equal(done.result.status,'COMPLETE');
  const silent=await run([bad,review('REVISE'),good,review('PASS')],['','Tighten ranges']);
  assert.deepEqual(silent.prompts,[goal,goal,'Tighten ranges',goal]);
  assert.equal(silent.read(2).source,'verification');
  assert.equal(silent.result.status,'COMPLETE');
});
test('stop, silence, review echo, repetition, and a local STOP prevent any next revision',async()=>{
  for(const q of ['',review('REVISE'),goal,'Please deploy']){
    const {result}=await run([bad,review('REVISE')],['Review?',q]);
    assert.equal(result.status,'HELD');
  }
  assert.equal((await run([good,review('STOP')],['Review?','More?'])).result.status,'STOP');
  const stop=await run([bad],['Review?'],{},(_,dir)=>writeFileSync(join(dir,'STOP'),''));
  assert.equal(stop.result.status,'STOP');
  assert.equal(existsSync(join(stop.dir,'check-1.json')),false);
  assert.equal((await run(['No revision'],['Try?'])).result.status,'HELD');
});
test('six-turn ceiling prevents another revision even with fresh predictions',async()=>{
  const {result,prompts}=await run(Array(3).fill([bad,review('REVISE')]).flat(),
    ['first','second','third','fourth','fifth','sixth']);
  assert.equal(result.status,'CAP');
  assert.equal(result.turns,6);
  assert.deepEqual(prompts,[goal,'first','second','third','fourth','fifth']);
});
test('changed snapshots and malformed reviews fail closed',async()=>{
  await assert.rejects(run([good,review('PASS')],['Review?'],{},(item,dir)=>{
    if(item.turn===2)writeFileSync(join(dir,'project-1/clock.json'),'{}');
  }),/changed during review/);
  let path;
  await assert.rejects(run([good,'PASS'],['Review?'],{},(_,dir)=>{path=dir}),SyntaxError);
  assert.equal(readFileSync(join(path,'2.md'),'utf8'),'PASS');
  assert.equal(existsSync(join(path,'2.json')),false);
  const result=JSON.parse(readFileSync(join(path,'result.json'),'utf8'));
  assert.equal(result.failureStage,'provider');
  assert.match(result.reason,/JSON/);
  for(const decision of ['yes','pass','CONTINUE'])assert.throws(()=>verdict(review(decision)));
});
test('a long review reaches the worker intact and survives a missing revision',async()=>{
  const detail='Check the upper bound. '+'\n'.repeat(2900)+'Last finding';
  const answer=JSON.stringify({decision:'REVISE',detail});
  const {result,dir}=await run([good,answer,'No files'],['Review?','Try again']);
  assert.match(readFileSync(join(dir,'3.instructions.txt'),'utf8'),/Last finding/);
  assert.equal(result.status,'HELD');
  assert.ok(result.reason.endsWith(detail));
});
test('only an explicitly selected trusted checker can run, with strict typed results',async()=>{
  const file=join(temp(),'my check.mjs');
  await assert.rejects(loop({goal,route:'verify'}),/--check/);
  await assert.rejects(loop({goal,route:'review',check}),/requires --provider/);
  await assert.rejects(loop({goal,route:'verify',check,limit:3}),/complete verification rounds/);
  for(const code of ["console.log('bad')","console.log(JSON.stringify({passed:'yes',detail:'no'}))","process.exit(1)"]){
    writeFileSync(file,code);
    await assert.rejects(checker(file)([]));
  }
  const locked=checker(file);
  writeFileSync(file,'console.error("fixture failure");process.exit(7)');
  await assert.rejects(locked([]),/changed/);
  await assert.rejects(checker(file)([]),/7.*fixture failure/);
});
