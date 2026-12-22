import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from serve import Handler,ThreadingHTTPServer
from render_dashboard import render

class WorkspaceHTTP(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();w=Path(self.tmp.name);self.w=w;(w/'tasks.json').write_text('{"tasks":[]}');(w/'workflows.json').write_text('[]');render(w/'tasks.json',w/'workflows.json',w/'dashboard.html')
  self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler);self.server.tasks_path=w/'tasks.json';self.server.workflows_path=w/'workflows.json';self.server.dashboard_path=w/'dashboard.html';self.server.token='fixture';self.server.independent_workspace=True;self.server.worker=None
  self.url='http://127.0.0.1:'+str(self.server.server_port);self.thread=threading.Thread(target=self.server.serve_forever);self.thread.start()
 def tearDown(self):self.server.shutdown();self.server.server_close();self.thread.join();self.tmp.cleanup()
 def post(self,path,headers=None):
  return urlopen(Request(self.url+path,data=b'{}',headers=headers or {'Origin':self.url,'X-Dashboard-Token':'fixture','Content-Type':'application/json'}))
 def test_requires_same_origin_and_token(self):
  with patch('workspace_entry.status') as status:
   with self.assertRaises(HTTPError) as error:self.post('/workspace-status',{'Origin':'https://example.test','X-Dashboard-Token':'fixture'})
   self.assertEqual(error.exception.code,403);status.assert_not_called()
 def test_off_by_default_and_shared_ui(self):
  self.server.independent_workspace=False
  with self.assertRaises(HTTPError):self.post('/workspace-submit')
  with urlopen(self.url) as r:self.assertNotIn('workspace-form',r.read().decode())
  self.server.independent_workspace=True
  with urlopen(self.url) as r: served=r.read()
  guard=b'<script>'+(Path(__file__).resolve().parents[1]/'action_session.js').read_bytes()+b'</script>'
  self.assertEqual(served.count(guard),1)
  self.assertEqual(served.replace(guard,b'',1),(self.w/'dashboard.html').read_bytes().replace(b'__ACTION_TOKEN__',b'fixture'))
  with urlopen(self.url+'/conversation') as r:
   html=r.read().decode();self.assertIn('workspace-form',html);self.assertNotIn('__ACTION_TOKEN__',html)
 def test_status_is_explicit_readonly_operation(self):
  with patch('workspace_entry.status',return_value={'ready':False,'detail':'login required'}) as status:
   with self.post('/workspace-status') as r:self.assertFalse(json.load(r)['ready'])
   status.assert_called_once_with(self.w,mock=False)

 def test_master_auth_and_fixed_message_does_not_create_task(self):
  self.server.workspace_runtime='mock'
  with self.assertRaises(HTTPError) as error:self.post('/master-message',{'Origin':'https://example.test','X-Dashboard-Token':'fixture'})
  self.assertEqual(error.exception.code,403)
  from interactive_codex import mock_route
  from execution_records import digest,canonical
  import uuid,time
  body={'request_id':str(uuid.uuid4()),'text':'[dispatch] text fixture','confirmed':True,'identity':digest(canonical(mock_route()))}
  req=Request(self.url+'/master-message',data=json.dumps(body).encode(),headers={'Origin':self.url,'X-Dashboard-Token':'fixture','Content-Type':'application/json'})
  with urlopen(req) as r:self.assertEqual(json.load(r)['status'],'reserved')
  for _ in range(30):
   with self.post('/master-state') as r:state=json.load(r)
   if state['status']=='idle':break
   time.sleep(.1)
  self.assertEqual(state['status'],'idle');self.assertEqual(len(state['proposals']),1);self.assertEqual(json.loads((self.w/'tasks.json').read_text())['tasks'],[])

 def test_stale_token_rejected_before_any_action_and_refresh_is_same_origin(self):
  before=(self.w/'tasks.json').read_bytes()
  self.server.token='new-session'
  for route in ['/review','/task-action']:
   with self.assertRaises(HTTPError) as error:self.post(route)
   body=json.load(error.exception);self.assertEqual(body['code'],'stale_action_token');self.assertFalse(body['action_applied'])
  self.assertEqual((self.w/'tasks.json').read_bytes(),before)
  with urlopen(Request(self.url+'/action-session',headers={'X-Crews-Session':'refresh'})) as r:
   self.assertEqual(json.load(r)['token'],'new-session');self.assertEqual(r.headers['Cache-Control'],'no-store')
  for headers in [{},{'X-Crews-Session':'refresh','Origin':'https://evil.test'},{'X-Crews-Session':'refresh','Sec-Fetch-Site':'cross-site'}]:
   with self.assertRaises(HTTPError):urlopen(Request(self.url+'/action-session',headers=headers))
