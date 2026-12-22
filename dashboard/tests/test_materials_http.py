import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from serve import Handler, ThreadingHTTPServer
from render_dashboard import render

class MaterialsHTTP(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve();self.w=self.root/'workspace';self.w.mkdir();self.p=self.root/'brand';self.p.mkdir();(self.p/'brief.md').write_text('Fictional brief')
        (self.w/'tasks.json').write_text('{"tasks":[]}');(self.w/'workflows.json').write_text('[]');render(self.w/'tasks.json',self.w/'workflows.json',self.w/'dashboard.html')
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler);self.server.token='test-token';self.server.tasks_path=self.w/'tasks.json';self.server.workflows_path=self.w/'workflows.json';self.server.dashboard_path=self.w/'dashboard.html';self.server.worker=None
        self.thread=threading.Thread(target=self.server.serve_forever);self.thread.start();self.addCleanup(self.stop)
    def stop(self):self.server.shutdown();self.server.server_close();self.thread.join()
    def request(self,path,body=None,valid=True):
        conn=http.client.HTTPConnection('127.0.0.1',self.server.server_port);headers={'Origin':'http://127.0.0.1:'+str(self.server.server_port),'X-Dashboard-Token':self.server.token if valid else 'wrong','Content-Type':'application/json'}
        conn.request('POST' if body is not None else 'GET',path,body=json.dumps(body) if body is not None else None,headers=headers);r=conn.getresponse();data=r.read();status=r.status;conn.close();return status,data
    def test_auth_select_prepare_and_confined_open(self):
        body={'action':'select','path':str(self.p),'confirmed':True}
        self.assertEqual(self.request('/materials',body,False)[0],403)
        with patch('subprocess.Popen',side_effect=AssertionError('No model invocation')):
            status,raw=self.request('/materials',body);self.assertEqual(status,200);p=json.loads(raw)
            self.assertEqual(self.request('/materials',{'action':'prepare','project_id':p['id'],'materials':['brief.md'],'mode':'organize'})[0],200)
            status,raw=self.request('/project-material?project='+p['id']+'&file=brief.md');self.assertEqual((status,raw),(200,b'Fictional brief'))
            self.assertEqual(self.request('/project-material?project='+p['id']+'&file=../brief.md')[0],404)
            self.assertEqual(self.request('/project-material?project=unknown&file=brief.md')[0],404)
        self.assertEqual(json.loads((self.w/'tasks.json').read_text())['tasks'],[])
        self.assertFalse((self.p/'CREWS-MATERIALS.md').exists())
    def test_missing_scope_and_unconfirmed_errors(self):
        self.assertEqual(self.request('/materials',{'action':'select','path':str(self.p)})[0],409)
        self.assertEqual(self.request('/materials',{'action':'select','path':str(self.root/'missing'),'confirmed':True})[0],409)
