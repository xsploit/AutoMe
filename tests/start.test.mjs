import {test} from 'node:test';
import assert from 'node:assert/strict';
import {start} from '../start.mjs';

async function select(...answers){
  const jobs=[];
  await start(()=>{assert.ok(answers.length);return answers.shift()},job=>jobs.push(job));
  assert.equal(answers.length,0);
  return jobs;
}

test('launcher sends literal goals and an explicit checker only to the direct runner',async()=>{
  const goal='Build a parser for A & B | C';
  const check='my tests/check.mjs';
  assert.deepEqual(await select('1',goal,check,'yes'),[{route:'verify',goal,code:true,check}]);
  assert.deepEqual(await select('1',goal,'"'+check+'"','y'),[{route:'verify',goal,code:true,check}]);
  for(const [key,route] of [['2','review'],['3','claude'],['4','codex']])
    assert.deepEqual(await select(key,goal,'Y'),[{route,goal,code:true}]);
});
test('empty choice, bad choice, missing goal or checker, and declining all cancel locally',async()=>{
  for(const input of [[''],['8'],['2',' '],['1','build',''],['3','build','n'],['1','test','check.mjs','']])
    assert.deepEqual(await select(...input),[]);
});
