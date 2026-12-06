const {spawn}=require('node:child_process');
const {mkdir,writeFile}=require('node:fs/promises');
const path=require('node:path');
const net=require('node:net');
async function initialize(workspace){
 await mkdir(workspace,{recursive:true,mode:0o700});
 for(const [name,data] of [['tasks.json',{controller:'Local workspace',tasks:[]}],['workflows.json',[]]]){
  try{await writeFile(path.join(workspace,name),JSON.stringify(data),{flag:'wx',mode:0o600})}catch(e){if(e.code!=='EEXIST')throw e}
 }
}
function available(port){return new Promise((resolve,reject)=>{const s=net.createServer();s.once('error',reject);s.listen(port,'127.0.0.1',()=>s.close(resolve))})}
class Service{
 constructor({root,workspace,port=18788,python='python3',runtime='codex'}){Object.assign(this,{root,workspace,port,python,runtime});this.child=null;this.stopping=false}
 async start(){
  if(!['codex','mock'].includes(this.runtime))throw Error('Invalid runtime mode');
  await available(this.port);await initialize(this.workspace);
  const args=[path.join(this.root,'dashboard','serve.py'),'--independent-workspace','--workspace-runtime',this.runtime,'--port',String(this.port),'--tasks',path.join(this.workspace,'tasks.json'),'--workflows',path.join(this.workspace,'workflows.json'),'--dashboard',path.join(this.workspace,'dashboard.html')];
  this.child=spawn(this.python,args,{stdio:['ignore','pipe','pipe']});
  this.child.on('error',()=>{}); // start promise reports it below
  await new Promise((resolve,reject)=>{let output='';const timer=setTimeout(()=>reject(Error('Local service startup timed out')),20000);const done=(error)=>{clearTimeout(timer);error?reject(error):resolve()};this.child.once('error',done);this.child.once('exit',()=>done(Error('Local service stopped during startup; check Python and workspace ownership')));this.child.stdout.on('data',chunk=>{output+=chunk.toString();if(output.includes(`Open http://127.0.0.1:${this.port}/dashboard.html`))done()});this.child.stderr.on('data',()=>{})});
  return `http://127.0.0.1:${this.port}/dashboard.html`;
 }
 async stop(){if(!this.child||!this.child.pid||this.child.exitCode!==null)return;this.stopping=true;const child=this.child;await new Promise(resolve=>{const timeout=setTimeout(()=>child.kill('SIGKILL'),4000);child.once('exit',()=>{clearTimeout(timeout);resolve()});child.kill('SIGINT')})}
}
function existingDashboard(value){
 const url=new URL(value);
 if(url.protocol!=='http:'||url.hostname!=='127.0.0.1'||!url.port||url.username||url.password||url.pathname!=='/dashboard.html'||url.search)throw Error('Existing Dashboard must be an explicit loopback /dashboard.html URL');
 return url.href;
}
module.exports={Service,initialize,available,existingDashboard};
