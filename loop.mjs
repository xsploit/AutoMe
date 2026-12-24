#!/usr/bin/env node
// One provider feeding its own predictions back, or alternating worker and reviewer.
import { randomUUID } from 'node:crypto';
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { parseArgs } from 'node:util';
import { worker, providerAt } from './t3-autome/worker.mjs';
import { seed } from './t3-autome/project.mjs';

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
export async function loop({goal,route='claude',limit=3,code=false,files=[],base=root},invoke=worker,log=console.log){
  providerAt(route,1);
  if(!plain(goal)||!Number.isInteger(limit)||limit<1||limit>6)throw Error('Supply a one-line goal and a limit of 1 to 6 turns');
  if(files.length&&!code)throw Error('--file requires --code');
  const initial=seed(files);
  const session=randomUUID(),dir=join(base,'runs',session);
  mkdirSync(dir,{recursive:true});
  if(initial.length)writeFileSync(join(dir,'seed.json'),JSON.stringify(initial),{flag:'wx'});
  log('Watch folder  '+dir);
  const seen=new Set();
  let prompt=goal, project=null;
  function finish(turn,status,reason){
    const result={session,turns:turn,status,reason,project};
    writeFileSync(join(dir,'result.json'),JSON.stringify(result,null,2),{flag:'wx'});
    log(status+' · '+reason);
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
      item=await invoke({base,session,goal,prompt,turn,route,code,standalone:true,limit});
      if(item.id!==session||item.turn!==turn||item.provider!==provider||item.prompt!==prompt||!item.answer)
        throw Error('Unexpected turn receipt');
    }catch(error){
      finish(turn-1,'ERROR','Turn '+turn+' failed. Check the local run folder.');
      throw error;
    }
    log(printable(item.answer));
    if(item.project)project=item.project.folder;
    const q=item.event?.suggestion;
    if(typeof q==='string'&&q.trim())log('Autocomplete  →  '+printable(q));
    if(existsSync(join(dir,'STOP')))return finish(turn,'STOP','Local stop requested');
    const hold=holdReason(q,seen);
    if(hold)return finish(turn,'HELD',hold);
    if(turn===limit)return finish(turn,'CAP','Turn limit reached');
    prompt=q;
  }
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  try{
    const {values:v,positionals:p}=parseArgs({allowPositionals:true,options:{
      provider:{type:'string',default:'claude'},turns:{type:'string',default:'3'},code:{type:'boolean'},
      file:{type:'string',multiple:true},help:{type:'boolean',short:'h'}
    }});
    if(v.help||p.length!==1){
      console.log('node loop.mjs "Your goal" --provider claude|codex|review [--turns 3] [--code] [--file src/app.js]');
      if(!v.help)process.exitCode=2;
    }else await loop({goal:p[0],route:v.provider,limit:Number(v.turns),code:v.code,files:v.file});
  }catch(error){console.error(printable(error.message));process.exitCode=1}
}
