import json,subprocess,threading
from pathlib import Path
from test_review_desktop import ReviewFixture
from render_dashboard import render
from serve import Handler,ThreadingHTTPServer
from execution_records import digest
import task_review

class RestartActions(ReviewFixture):
 def test_stale_page_complete_and_remove_on_isolated_records(self):
  self.deliver();wf=self.w/'workflows.json';wf.write_text('[]');page=self.w/'dashboard.html';render(self.w/'tasks.json',wf,page)
  server=ThreadingHTTPServer(('127.0.0.1',0),Handler);server.token='after-restart';server.tasks_path=self.w/'tasks.json';server.workflows_path=wf;server.dashboard_path=page;server.worker=None
  thread=threading.Thread(target=server.serve_forever);thread.start()
  code='''const vm=require('node:vm'),fs=require('node:fs');const [base,source,route,body]=process.argv.slice(1);const window={fetch:(url,opts)=>fetch(new URL(url,base),{...opts,headers:{...Object.fromEntries(new Headers(opts?.headers)),Origin:base}})};vm.runInNewContext(fs.readFileSync(source,'utf8'),{window,location:{href:base+'/dashboard.html',origin:base},URL,Headers,Error});window.fetch(route,{method:'POST',headers:{'X-Dashboard-Token':'before-restart'},body}).then(async r=>{if(!r.ok)throw Error(await r.text());console.log(await r.text())}).catch(e=>{console.error(e);process.exit(1)});'''
  def act(route,body):
   return subprocess.run(['node','-e',code,'http://127.0.0.1:'+str(server.server_port),str(Path(__file__).resolve().parents[1]/'action_session.js'),route,json.dumps(body)],capture_output=True,text=True,timeout=15)
  try:
   result=act('/review',{'task_id':'t1','basis':task_review.basis(self.task()),'action':'accept','note':'Test fixture accepted'})
   self.assertEqual(result.returncode,0,result.stderr);self.assertEqual(self.task()['status'],'done')
   result=act('/task-action',{'id':'t1','action':'remove','revision':digest((self.w/'tasks.json').read_bytes())})
   self.assertEqual(result.returncode,0,result.stderr);self.assertEqual(json.loads((self.w/'tasks.json').read_text())['tasks'],[])
  finally:server.shutdown();server.server_close();thread.join()
