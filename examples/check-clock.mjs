// Trusted host-side test. Only the pattern is supplied by the worker.
let input='';
for await(const chunk of process.stdin)input+=chunk;
const source=JSON.parse(input).files.find(f=>f.path==='clock.json')?.text;
function test(){
  let pattern;
  try{
    const value=JSON.parse(source).pattern;
    if(typeof value!=='string'||value.length>200)throw Error();
    pattern=new RegExp(value);
  }catch{return {passed:false,detail:'Supply clock.json with a valid pattern string of up to 200 characters.'}}
  const failures=[];
  let count=0;
  function check(text,expected){
    count++;
    if(pattern.test(text)!==expected)failures.push(text);
  }
  for(let h=0;h<100;h++)for(let m=0;m<100;m++)
    check(String(h).padStart(2,'0')+':'+String(m).padStart(2,'0'),h<24&&m<60);
  for(const s of ['','1:05','01:5',' 12:00','12:00 ','12:00\n','1200','x12:00','12:00x','AA:BB'])check(s,false);
  return {passed:!failures.length,detail:(count-failures.length)+'/'+count+' clock cases passed.'+
    (failures.length?' Mismatches: '+JSON.stringify(failures.slice(0,6)):'')};
}
console.log(JSON.stringify(test()));
