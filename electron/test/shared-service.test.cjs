const {test}=require('node:test');const assert=require('node:assert/strict');const fs=require('node:fs/promises');const os=require('node:os');const path=require('node:path');const net=require('node:net');const {randomUUID}=require('node:crypto');
const {SharedService}=require('../shared-service.cjs');const {initialize}=require('../service.cjs');
async function port(){const s=net.createServer();await new Promise(r=>s.listen(0,'127.0.0.1',r));const p=s.address().port;await new Promise(r=>s.close(r));return p}
async function stop(service){if(service?.child&&service.child.exitCode===null){const done=new Promise(r=>service.child.once('exit',r));service.child.kill('SIGINT');await done}}
async function wait(fn){for(let i=0;i<150;i++){const r=await fn();if(r)return r;await new Promise(r=>setTimeout(r,100))}throw Error('Timeout')}
test('shared Chat persists one task across two clients, window close and backend restart',async()=>{
 const w=await fs.mkdtemp(path.join(os.tmpdir(),'crews-shared-'));await initialize(w);const options={root:path.resolve(__dirname,'../..'),workspace:w,port:await port(),runtime:'mock'};let first=new SharedService(options),restarted;
 try{
  const url=await first.start(),other=new SharedService(options);assert.equal(await other.start(),url);assert.equal(other.child,null);
  const html=await(await fetch(url)).text(),token=html.match(/'X-Dashboard-Token':'([^']+)'/)[1],origin=new URL(url).origin;
  const api=async(p,b)=>{const r=await fetch(origin+p,{method:'POST',headers:{Origin:origin,'X-Dashboard-Token':token,'Content-Type':'application/json'},body:JSON.stringify(b)});const v=await r.json();assert.equal(r.status,200,JSON.stringify(v));return v};
  const route=await api('/workspace-status',{});const t=await api('/workspace-submit',{request_id:randomUUID(),title:'Shared test',message:'Fixture response',acceptance:'Text',identity:route.identity,confirmed:true});
  await wait(async()=>{const s=(await api('/workspace-sessions',{})).sessions[0];return s.status==='completed'&&s.can_reply});
  const a=await(await fetch(origin+'/snapshot')).json(),b=await(await fetch(origin+'/snapshot')).json();assert.deepEqual(a.tasks.map(x=>x.id),[t.task_id]);assert.deepEqual(b.tasks.map(x=>x.id),[t.task_id]);
  await other.stop();await first.stop();assert.equal((await first.inspect()).chat,true);
  const wrong=await fs.mkdtemp(path.join(os.tmpdir(),'crews-wrong-'));try{await initialize(wrong);await assert.rejects(new SharedService({...options,workspace:wrong}).start(),/does not match/)}finally{await fs.rm(wrong,{recursive:true})}
  await stop(first);restarted=new SharedService(options);await restarted.start();const saved=JSON.parse(await fs.readFile(path.join(w,'tasks.json')));assert.equal(saved.tasks.length,1);assert.equal(saved.tasks[0].execution.attempts.length,1);
 }finally{await stop(first);await stop(restarted);await fs.rm(w,{recursive:true})}
});
test('shared mode never initializes a missing workspace',async()=>{await assert.rejects(new SharedService({workspace:'/nonexistent/crews-shared',port:19991}).start());});
test('ordinary browser launcher can recover persisted Chat service settings',async()=>{
 const w=await fs.mkdtemp(path.join(os.tmpdir(),'crews-recover-'));await initialize(w);const options={root:path.resolve(__dirname,'../..'),workspace:w,port:await port(),runtime:'mock'};const owned=new SharedService(options);let proc;
 try{await owned.start();await stop(owned);const {spawn}=require('node:child_process');proc=spawn('python3',[path.join(options.root,'dashboard/serve.py'),'--port',String(options.port),'--tasks',path.join(w,'tasks.json'),'--workflows',path.join(w,'workflows.json'),'--dashboard',path.join(w,'dashboard.html')],{stdio:'ignore'});await wait(async()=>{try{return (await owned.inspect()).chat}catch{return false}});assert.equal((await owned.inspect()).runtime,'mock');}
 finally{await stop(owned);if(proc&&proc.exitCode===null){const done=new Promise(r=>proc.once('exit',r));proc.kill('SIGINT');await done}await fs.rm(w,{recursive:true})}
});
