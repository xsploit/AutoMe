import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';

// T3 Nightly 20261223.6670, CodexAdapter.samplePromptSuggestion and promptSuggestion.mjs.
export const T3_SAMPLE="Predict the human user's next message in their own words, under 20 words. Never mimic automatic notifications. If there's no clear follow-up, reply with nothing. Output only the message. Do not use tools.";
export function bindSample(sample,thread,turn){
  if(!sample)return null;
  if(sample.sourceTurnId!==turn||!sample.responseId)throw Error('Unbound Codex suggestion');
  const suggestion=typeof sample.text==='string'?sample.text:'';
  if(!/[\p{L}\p{N}]/u.test(suggestion)||suggestion.trimStart().startsWith('Delegated task')||/^Update on pull request #\d+(?: \(|[,:])/i.test(suggestion))return null;
  return {type:'thread/sample',threadId:thread,sourceTurnId:turn,responseId:sample.responseId,suggestion};
}
export async function codexTurn({dir,prompt,instructions,cli,resume,outputSchema},spawnProvider=spawn){
  const env={...process.env};
  for(const key in env)if(/^(T3_|T3CODE_|CODEX_)/.test(key) && key!=='CODEX_HOME')delete env[key];
  const proc=spawnProvider(cli,['app-server','-c','features.shell_tool=false','-c','features.unified_exec=false','-c','web_search="disabled"'],{windowsHide:true,cwd:dir,env,stdio:['pipe','pipe','ignore']});
  const lines=createInterface({input:proc.stdout})[Symbol.asyncIterator]();
  const done=new Promise(resolve=>{proc.once('error',resolve);proc.once('close',resolve)});
  proc.stdin.on('error',()=>{});
  const timer=setTimeout(()=>proc.kill(),155000);
  function send(data){proc.stdin.write(JSON.stringify(data)+'\n')}
  async function read(){
    const line=await lines.next();
    if(line.done)throw Error('No Codex response or timeout');
    const evt=JSON.parse(line.value);
    if(evt.method && evt.id!=null)throw Error('Unexpected server request');
    if(['item/started','item/completed'].includes(evt.method)&&!['agentMessage','userMessage','reasoning','plan'].includes(evt.params?.item?.type))throw Error('Unexpected tool request');
    return evt;
  }
  async function rpc(id,method,params){
    send({id,method,params});
    for(;;){
      const evt=await read();
      if(evt.id!==id)continue;
      if(evt.error)throw Error(method+' failed, code '+evt.error.code+' '+String(evt.error.message).slice(0,130));
      return evt.result;
    }
  }
  try{
    await rpc(1,'initialize',{clientInfo:{name:'autome_t3',version:'1.0'},capabilities:{experimentalApi:true}});
    send({method:'initialized'});
    const setup=await rpc(2,resume?'thread/resume':'thread/start',{
      ...(resume?{threadId:resume}:{ephemeral:false}),
      ...(process.env.AUTOME_CODEX_MODEL?{model:process.env.AUTOME_CODEX_MODEL}:{}),
      cwd:dir,sandbox:'read-only',approvalPolicy:'never',developerInstructions:instructions});
    if(resume&&setup.thread.id!==resume)throw Error('Codex changed threads');
    if(setup.sandbox.type!=='readOnly'||setup.approvalPolicy!=='never')throw Error('Read-only policy missing');
    const threadId=setup.thread.id;
    const started=await rpc(3,'turn/start',{threadId,input:[{type:'text',text:prompt,text_elements:[]}],effort:'low',outputSchema});
    const expectedTurnId=started.turn.id;
    let answer='';
    for(;;){
      const evt=await read(), p=evt.params;
      if(p?.threadId!==threadId)continue;
      if(evt.method==='item/completed'&&p.turnId===expectedTurnId&&p.item.type==='agentMessage')answer=p.item.text;
      if(evt.method==='turn/completed'&&p.turn.id===expectedTurnId){
        if(p.turn.status!=='completed'||!answer.trim())throw Error('Codex did not complete a text reply. Check the app-server version and model. '+String(p.turn.error?.message??'').slice(0,160));
        break;
      }
    }
    const sample=await rpc(4,'thread/sample',{threadId,expectedTurnId,turnTrigger:'automation',prompt:T3_SAMPLE,effort:'low'});
    return {threadId,model:setup.model,answer,resultId:expectedTurnId,event:bindSample(sample,threadId,expectedTurnId)};
  }finally{
    proc.stdin.end();
    const force=setTimeout(()=>proc.kill(),4500);
    await done;
    clearTimeout(force);clearTimeout(timer);
  }
}
