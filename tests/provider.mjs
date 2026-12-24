export const mock=String.raw`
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
   if(route==='verify'){
     check.ok(p.developerInstructions.includes('clock.json'));
     check.ok(p.developerInstructions.includes('10010 clock cases passed'));
     check.ok(p.developerInstructions.includes('independent read-only verifier'));
   }else if(turn!=='1')check.ok(p.developerInstructions.includes('hello.js'));
   send({id:2,result:{model:'offline',thread:{id:'offline'},sandbox:{type:'readOnly'},approvalPolicy:'never'}});
 }else if(evt.id===3){
   check.equal(p.input[0].text,expected);
   if(route==='verify')check.deepEqual(p.outputSchema.properties.decision.enum,['PASS','REVISE','STOP']);
   send({id:3,result:{turn:{id:turn}}});
   send({method:'item/completed',params:{threadId:'offline',turnId:turn,item:{type:'agentMessage',text:answer}}});
   send({method:'turn/completed',params:{threadId:'offline',turn:{id:turn,status:'completed'}}});
 }else if(evt.id===4){
   check.equal(p.expectedTurnId,turn);
   send({id:4,result:{sourceTurnId:turn,responseId:'answer-'+turn,text:q}});
 }
});`;
