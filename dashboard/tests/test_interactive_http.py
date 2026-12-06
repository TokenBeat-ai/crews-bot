import json
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
import urllib.error
from test_interactive_workspace import wait_for

class InteractiveHTTP(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.w=Path(self.tmp.name)/'board';self.w.mkdir();(self.w/'tasks.json').write_text('{"tasks":[]}');(self.w/'workflows.json').write_text('[]')
        with socket.socket() as s:s.bind(('127.0.0.1',0));self.port=s.getsockname()[1]
        self.url='http://127.0.0.1:'+str(self.port);self.process=None;self.start_server()
    def start_server(self):
        self.process=subprocess.Popen([sys.executable,str(Path(__file__).resolve().parents[1]/'serve.py'),'--port',str(self.port),'--tasks',str(self.w/'tasks.json'),'--workflows',str(self.w/'workflows.json'),'--dashboard',str(self.w/'dashboard.html'),'--independent-workspace','--workspace-runtime','mock'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        def ready():
            try:
                with urllib.request.urlopen(self.url,timeout=.3) as r:return r.read().decode()
            except OSError:return None
        html=wait_for(ready);self.token=re.search("'X-Dashboard-Token':'([^']+)'",html).group(1)
    def stop_server(self):
        self.process.send_signal(__import__('signal').SIGINT);self.process.wait(timeout=5)
    def tearDown(self):
        try:
            for s in self.api('/workspace-sessions',{})['sessions']:
                if s['status'] in {'running','approval'}:self.api('/workspace-control',dict(task_id=s['task_id'],attempt_id=s['attempt_id'],turn_id=s['turn_id'],control_id='teardown',action='cancel'))
            time.sleep(.4)
        finally:
            if self.process.poll() is None:self.stop_server()
            self.tmp.cleanup()
    def request(self,path,body,token=None):return urllib.request.Request(self.url+path,data=json.dumps(body).encode(),headers={'Origin':self.url,'Content-Type':'application/json','X-Dashboard-Token':token or self.token})
    def api(self,path,body):
        with urllib.request.urlopen(self.request(path,body),timeout=12) as r:return json.load(r)
    def start_task(self):
        import uuid
        route=self.api('/workspace-status',{});self.assertEqual(route['mode'],'mock')
        return self.api('/workspace-submit',dict(request_id=str(uuid.uuid4()),title='HTTP mock',message='[approval] [slow]',acceptance='Fictional output',identity=route['identity'],confirmed=True))['task_id']
    def session(self):return self.api('/workspace-sessions',{})['sessions'][0]
    def event(self,response):
        while True:
            line=response.readline()
            if not line:raise AssertionError('Stream ended before event')
            if line.startswith(b'data: '):return json.loads(line[6:])
    def test_stream_reconnect_restart_approval_cancel_and_shared_reply(self):
        # Batch 7 ownership must permit explicit Dashboard interactions while guarding coordinator CLI writers.
        (self.w/'coordinator-entry.json').write_text(json.dumps(dict(schema_version=1,workspace=str(self.w.resolve()),revision=1,active={'identity':{'provider':'codex','host':'local','chat_id':'00000000-0000-0000-0000-000000000001'},'pin':{'state':'unknown'}},pending=None,retired=[])))
        tid=self.start_task();s=wait_for(lambda:self.session() if self.session()['status']=='approval' else None)
        with urllib.request.urlopen(self.request('/workspace-stream',dict(task_id=tid,attempt_id=s['attempt_id'],after=0)),timeout=12) as stream:
            first=self.event(stream);self.assertEqual(first['type'],'snapshot');self.assertIn('decision',first['snapshot']['messages'][-1]['text'])
        # HTTP service restart does not restart the detached runtime or lose its pending request.
        old_turn=s['turn_id'];self.stop_server();self.start_server();s=self.session();self.assertEqual(s['turn_id'],old_turn);self.assertEqual(len(s['approvals']),1)
        approval=s['approvals'][0]
        with urllib.request.urlopen(self.request('/workspace-stream',dict(task_id=tid,attempt_id=s['attempt_id'],after=999999)),timeout=12) as stream:
            snap=self.event(stream);self.assertEqual(snap['type'],'snapshot')
            self.api('/workspace-control',dict(task_id=tid,attempt_id=s['attempt_id'],turn_id=s['turn_id'],control_id='approve-once',action='accept',approval_id=approval['id']))
            delta=wait_for(lambda:(e if (e:=self.event(stream))['type']=='delta' else None));self.assertTrue(delta['text'])
        self.api('/workspace-control',dict(task_id=tid,attempt_id=s['attempt_id'],turn_id=s['turn_id'],control_id='cancel-once',action='cancel'))
        cancelled=wait_for(lambda:self.session() if self.session()['status']=='cancelled' and self.session()['can_reply'] else None)
        self.api('/reply',dict(task_id=tid,reply_id='after-cancel',basis_revision=cancelled['basis_revision'],text='Continue with a short plan'))
        final=wait_for(lambda:self.session() if self.session()['status']=='completed' and self.session()['can_reply'] else None,12)
        self.assertEqual(final['thread_id'],s['thread_id']);self.assertNotEqual(final['attempt_id'],s['attempt_id']);self.assertTrue(final['history'])
    def test_stream_controls_and_mock_selection_cannot_bypass_http_boundary(self):
        for path in ('/workspace-stream','/workspace-control','/workspace-sessions'):
            with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(self.request(path,{},token='wrong'))
            self.assertEqual(e.exception.code,403);e.exception.close()
        with self.assertRaises(urllib.error.HTTPError) as e:self.api('/review',{'action':'request_review'})
        self.assertEqual(e.exception.code,409);e.exception.close()
        tid=self.start_task();s=wait_for(lambda:self.session() if self.session()['status']=='approval' else None)
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.api('/workspace-control',dict(task_id=tid,attempt_id=s['attempt_id'],turn_id='wrong',control_id='bad',action='cancel'))
        self.assertEqual(e.exception.code,409);e.exception.close()
