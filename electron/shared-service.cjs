const {spawn}=require('node:child_process');
const {realpath,access,open,writeFile,readFile}=require('node:fs/promises');
const {createHash}=require('node:crypto');
const path=require('node:path');
const {available}=require('./service.cjs');
class SharedService{
 constructor({root,workspace,port,python='python3',runtime='codex'}){Object.assign(this,{root,workspace,port,python,runtime});this.child=null;this.started=false}
 async inspect(){
  const r=await fetch(this.origin+'/runtime-info',{signal:AbortSignal.timeout(1500)});
  if(!r.ok)throw Error('Running Dashboard lacks shared Chat support; update it before connecting');
  const v=await r.json();
  if(v.application!=='crews-bot'||v.protocol!==1||v.workspace_id!==this.identity||v.chat!==true||v.runtime!==this.runtime)throw Error('Running service identity, workspace or Chat capability does not match');
  return v;
 }
 async start(){
  if(!Number.isInteger(this.port)||this.port<1024||this.port>65535)throw Error('Invalid workspace port');
  if(!['codex','mock'].includes(this.runtime))throw Error('Invalid runtime');
  this.workspace=await realpath(this.workspace);
  await Promise.all(['tasks.json','workflows.json'].map(n=>access(path.join(this.workspace,n))));
  this.identity=createHash('sha256').update(this.workspace).digest('hex');this.origin='http://127.0.0.1:'+this.port;
  try{await available(this.port)}catch(e){if(e.code!=='EADDRINUSE')throw e;await this.inspect();return this.origin+'/dashboard.html'}
  const settings=path.join(this.workspace,'.desktop-service.json');
  const saved={schema:1,chat:true,runtime:this.runtime};
  try{await writeFile(settings,JSON.stringify(saved),{flag:'wx',mode:0o600})}catch(e){if(e.code!=='EEXIST')throw e;const old=JSON.parse(await readFile(settings,'utf8'));if(old.schema!==1||old.chat!==true||old.runtime!==this.runtime)throw Error('Existing desktop service settings differ')}
  const args=[path.join(this.root,'dashboard','serve.py'),'--independent-workspace','--workspace-runtime',this.runtime,'--port',String(this.port),'--tasks',path.join(this.workspace,'tasks.json'),'--workflows',path.join(this.workspace,'workflows.json'),'--dashboard',path.join(this.workspace,'dashboard.html')];
  try{await access(path.join(this.workspace,'usage-allowlist.json'));args.push('--usage-allowlist',path.join(this.workspace,'usage-allowlist.json'))}catch{}
  const log=await open(path.join(this.workspace,'.desktop-service.log'),'a',0o600);
  try{this.child=spawn(this.python,args,{detached:true,stdio:['ignore',log.fd,log.fd]});this.child.on('error',()=>{});this.child.unref()}finally{await log.close()}
  let last;
  for(let i=0;i<100;i++){
   try{await this.inspect();this.started=this.child.exitCode===null;return this.origin+'/dashboard.html'}catch(e){last=e}
   await new Promise(r=>setTimeout(r,100));
  }
  if(this.child.exitCode===null)this.child.kill('SIGINT');
  throw Error('Shared service could not become ready: '+last.message);
 }
 // The workspace service also serves browser users; closing a window never stops it.
 async stop(){}
}
module.exports={SharedService};
