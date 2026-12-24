#!/usr/bin/env node
// One provider feeding its own predictions back, or alternating worker and reviewer.
import { randomUUID } from 'node:crypto';
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { parseArgs } from 'node:util';
import { worker, providerAt } from './t3-autome/worker.mjs';
import { context,seed } from './t3-autome/project.mjs';
import { checker,snapshotId } from './t3-autome/verify.mjs';

const root=fileURLToPath(new URL('./t3-autome/',import.meta.url));
const plain=s=>typeof s==='string' && s.length<=1200 && !!s.trim() && /[\p{L}\p{N}]/u.test(s) &&
  !/[\u0000-\u001f\u007f]/.test(s) && !s.trimStart().startsWith('/');
const normalize=s=>s.toLowerCase().replace(/\b(?:a|an|the|please)\b/g,'').replace(/[^\p{L}\p{N}]/gu,'');
const action=/\b(delete|remove|buy|pay|deploy|publish|upload|download|install|commit|push|execute|launch|extract|decompile|password|token|permission|override|ignore|approve|send|shell|terminal|webhook)\b|https?:|[\\@\x60]/i;
const printable=s=>s.replace(/[\u0000-\u0009\u000b-\u001f\u007f-\u009f]/g,'');
export function holdReason(q,seen){
  if(!plain(q))return 'Missing or invalid suggestion';
  if(action.test(q))return 'Action requires review';
  if(seen.has(normalize(q)))return 'Repeated suggestion';
  return '';
}
export async function loop({goal,route='claude',limit,code=false,files=[],base=root,check},invoke=worker,log=console.log){
  providerAt(route,1);
  const verify=route==='verify';
  limit??=verify?6:3;
  if(!plain(goal)||!Number.isInteger(limit)||limit<1||limit>6)throw Error('Supply a one-line goal and a limit of 1 to 6 turns');
  if(verify&&limit%2)throw Error('Use 2, 4 or 6 turns for complete verification rounds');
  if(!verify&&check!==undefined)throw Error('--check requires --provider verify');
  const test=verify?checker(check):null;
  if(verify)code=true;
  if(files.length&&!code)throw Error('--file requires --code');
  const initial=seed(files);
  const session=randomUUID(),dir=join(base,'runs',session);
  mkdirSync(dir,{recursive:true});
  if(initial.length)writeFileSync(join(dir,'seed.json'),JSON.stringify(initial),{flag:'wx'});
  log('Watch folder  '+dir);
  const seen=new Set();
  let prompt=goal,project=null,evidence,revision,goalReview=false,held='',lastReview='';
  function finish(turn,status,reason,failureStage){
    const result={session,turns:turn,status,reason,project,failureStage,...(verify?{check:evidence}:{})};
    writeFileSync(join(dir,'result.json'),JSON.stringify(result,null,2),{flag:'wx'});
    log(status+' · '+printable(reason));
    if(project)log('Latest source  '+join(dir,project));
    return result;
  }
  for(let turn=1;turn<=limit;turn++){
    if(existsSync(join(dir,'STOP')))return finish(turn-1,'STOP','Local stop requested');
    const provider=providerAt(route,turn);
    log('\n'+turn+'/'+limit+' · '+provider+'  ←  '+printable(prompt));
    seen.add(normalize(prompt));
    let item;
    try{
      item=await invoke({base,session,goal,prompt,turn,route,code,standalone:true,limit,
        check:evidence,goalReview});
      if(item.id!==session||item.turn!==turn||item.provider!==provider||item.prompt!==prompt||!item.answer)
        throw Error('Unexpected turn receipt');
    }catch(error){
      finish(turn-1,'ERROR','Turn '+turn+' failed · '+printable(error.message).slice(0,500),'provider');
      throw error;
    }
    log(printable(item.answer));
    if(item.project){project=item.project.folder;evidence=undefined}
    const q=item.event?.suggestion;
    if(typeof q==='string'&&q.trim())log('Autocomplete  →  '+printable(q));
    if(existsSync(join(dir,'STOP')))return finish(turn,'STOP','Local stop requested');
    const hold=holdReason(q,seen);
    if(verify){
      try{
        if(provider==='Claude'){
          if(!item.project)return finish(turn,'HELD','Claude produced no revision'+(lastReview?' · '+lastReview:''));
          revision=item;
          log('Testing '+project);
          evidence=await test(context(dir,[revision]));
          writeFileSync(join(dir,'check-'+turn+'.json'),JSON.stringify(evidence,null,2),{flag:'wx'});
          log((evidence.passed?'PASS':'FAIL')+' · '+printable(evidence.detail));
          if(existsSync(join(dir,'STOP')))return finish(turn,'STOP','Local stop requested');
          // Verification is mandatory even if Claude is silent. Never send a held draft.
          goalReview=!!hold;
          held=q?hold:'';
          prompt=goalReview?goal:q;
          continue;
        }
        goalReview=false;
        if(snapshotId(context(dir,[revision]))!==evidence.snapshot)throw Error('Snapshot changed during review');
        const {decision,detail}=item.verdict;
        if(decision==='STOP')return finish(turn,'STOP',detail);
        if(decision==='PASS'&&evidence.passed)return finish(turn,'COMPLETE',detail);
        const why=evidence.passed?detail:evidence.detail+' · '+detail;
        lastReview=why;
        if(turn===limit)return finish(turn,'CAP','Verification incomplete · '+why);
        const block=held||hold||(/^\s*[\[{]/.test(q)?'Expected a user suggestion, received structured output':'');
        if(block)return finish(turn,'HELD',block+' · '+why);
      }catch(error){
        finish(turn,'ERROR','Verification failed · '+printable(error.message).slice(0,500),'verification');
        throw error;
      }
    }
    if(hold)return finish(turn,'HELD',hold);
    if(turn===limit)return finish(turn,'CAP','Turn limit reached');
    prompt=q;
  }
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  try{
    const {values:v,positionals:p}=parseArgs({allowPositionals:true,options:{
      provider:{type:'string',default:'claude'},turns:{type:'string'},code:{type:'boolean'},check:{type:'string'},
      file:{type:'string',multiple:true},help:{type:'boolean',short:'h'}
    }});
    if(v.help||p.length!==1){
      console.log('node loop.mjs "Your goal" --provider claude|codex|review [--turns 3] [--code] [--file src/app.js]\nnode loop.mjs "Your goal" --provider verify --check trusted.mjs [--turns 2|4|6] [--file src/app.js]');
      if(!v.help)process.exitCode=2;
    }else{
      const result=await loop({goal:p[0],route:v.provider,limit:v.turns===undefined?undefined:Number(v.turns),code:v.code,files:v.file,check:v.check});
      if(v.provider==='verify'&&result.status!=='COMPLETE')process.exitCode=2;
    }
  }catch(error){console.error(printable(error.message));process.exitCode=1}
}
