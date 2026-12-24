#!/usr/bin/env node
import {createInterface} from 'node:readline/promises';
import {pathToFileURL} from 'node:url';
import {loop} from './loop.mjs';

export async function start(ask,run=loop){
  const route={
    '1':'verify','2':'review','3':'claude','4':'codex'
  }[(await ask('Choose a loop (1-4), or Enter to exit: ')).trim()];
  if(!['verify','review','claude','codex'].includes(route))return;
  const goal=await ask('What should the worker build? ');
  if(!goal.trim())return;
  const job={goal,route,code:true};
  if(route==='verify'){
    const check=(await ask('Path to your trusted .mjs checker (Enter to cancel): ')).trim().replace(/^"(.*)"$/,'$1');
    if(!check)return;
    job.check=check;
  }
  const turns=route==='verify'?6:3;
  const confirm=await ask('Send this goal and forward predictions automatically for up to '+turns+' turns? [y/N] ');
  if(!/^y(es)?$/i.test(confirm.trim()))return;
  return run(job);
}

if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  console.log('AutoMe · Direct autocomplete loops\n'+
    '  1  Claude builds, your checker tests, Codex verifies\n'+
    '  2  Claude builds, Codex reviews, Claude revises\n'+
    '  3  Claude alone\n  4  Codex alone\n\n'+
    'Live runs use your provider accounts and save local code snapshots.\n'+
    'For an offline replay, open AutoMe.html instead.\n');
  const input=createInterface({input:process.stdin,output:process.stdout});
  try{
    const result=await start(q=>input.question(q),async job=>{
      input.close();
      const outcome=await loop(job);
      if(job.route==='verify'&&outcome.status!=='COMPLETE')process.exitCode=2;
      return outcome;
    });
    if(!result)console.log('Cancelled. Nothing sent.');
  }catch(error){console.error(error.message);process.exitCode=1}
  finally{input.close()}
}
