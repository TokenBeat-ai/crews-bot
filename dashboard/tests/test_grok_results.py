import base64
import copy
import json
import os
import time
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from execution_records import active, digest, mutate, now
from grok_results import Receiver
from grok_dispatch import attach_result_delivery, envelope

class ResultTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.w=Path(self.tmp.name)
        self.p=self.w/'tasks.json'; self.p.write_text('{"tasks":[]}')
        (self.w/'workflows.json').write_text('[]')
        spec=json.loads((Path(__file__).resolve().parents[1]/'examples/manual-execution/register.json').read_text())
        mutate(self.p,digest(self.p.read_bytes()),'register',spec)
        self.r=Receiver(self.w,'DEMO-GROK'); raw=b'# Real returned sample\n'
        self.body={'receipt':dict(self.r.binding,event_id='E1',phase='reported_complete',observed_at=now(),source='executor_report',artifacts=[dict(name='plan.md',size=len(raw),sha256=digest(raw),version='v1')]),'files':[dict(name='plan.md',base64=base64.b64encode(raw).decode())]}
    def tearDown(self): self.tmp.cleanup()
    def task(self): return json.loads(self.p.read_bytes())['tasks'][0]
    def send(self,body=None): return self.r.receive(self.r.token,body or self.body)
    def test_received_published_not_accepted(self):
        status,result=self.send(); self.assertEqual(status,200); self.assertTrue(result['dashboard_published'])
        a=active(self.task()); self.assertEqual(a['phase'],'reported_complete')
        self.assertEqual((self.w/a['artifacts'][0]['path']).read_bytes(),b'# Real returned sample\n')
        self.assertIn('plan', (self.w/'dashboard.html').read_text())
        self.assertNotIn(self.r.token,self.p.read_text())
    def test_wrong_token_and_expiry(self):
        self.assertEqual(self.r.receive('bad',self.body)[0],403)
        self.r.deadline=0; self.assertEqual(self.send()[0],403)
    def test_wrong_task(self):
        self.body['receipt']['task_id']='OTHER'; self.assertEqual(self.send()[0],409)
    def test_duplicate_and_old_event(self):
        self.send(); self.assertEqual(self.send()[1]['reason'],'duplicate_event')
        self.body['receipt']['event_id']='E2'
        self.assertEqual(self.send()[1]['reason'],'stale_observation')
    def test_no_artifact_is_not_completion(self):
        self.body['files']=[]; self.body['receipt']['artifacts']=[]
        self.assertEqual(self.send()[0],422); self.assertEqual(active(self.task())['phase'],'prepared')
    def test_path_and_hash(self):
        original=copy.deepcopy(self.body)
        self.body['files'][0]['name']='../outside.md'; self.assertEqual(self.send()[0],400)
        self.body=original; self.body['receipt']['artifacts'][0]['sha256']='bad'; self.assertEqual(self.send()[0],400)
    def test_permission_and_done_rejected(self):
        self.body['receipt']['phase']='accepted'; self.assertEqual(self.send()[1]['result'],'quarantined')
        self.body['receipt']['phase']='reported_complete'; self.body['receipt']['authorization']='all'
        self.assertEqual(self.send()[1]['result'],'quarantined'); self.assertEqual(active(self.task())['phase'],'prepared')
    def test_new_version_invalidates_review(self):
        self.send(); data=json.loads(self.p.read_bytes()); a=active(data['tasks'][0]); a['phase']='review'; a['review']={'version':'old'}; self.p.write_text(json.dumps(data))
        raw=b'new result'; self.body['receipt'].update(event_id='E2',observed_at=now())
        self.body['files'][0]['base64']=base64.b64encode(raw).decode()
        self.body['receipt']['artifacts'][0].update(size=len(raw),sha256=digest(raw),version='v2')
        self.send(); self.assertNotIn('review',active(self.task())); self.assertEqual(active(self.task())['phase'],'reported_complete')
    def test_busy_lock_does_not_overwrite(self):
        before=self.p.read_bytes(); self.p.with_suffix('.dashboard.lock').touch()
        with self.assertRaises(FileExistsError): self.send()
        self.assertEqual(self.p.read_bytes(),before)
    def test_dispatch_attaches_only_matching_live_return_channel(self):
        p=self.w/'.grok-result-session.json'
        d=dict(pid=os.getpid(),token=self.r.token,binding=self.r.binding,expires_at=time.time()+60,public_url='https://example.test/result')
        p.write_text(json.dumps(d)); p.chmod(0o600)
        result=attach_result_delivery(envelope(self.task()),self.w)
        self.assertEqual(result['result_delivery']['url'],d['public_url'])
        self.assertNotIn(self.r.token,self.p.read_text())
        for change in [{'binding':dict(self.r.binding,task_id='OTHER')},{'expires_at':0},{'public_url':'http://example.test/result'},{'public_url':'https://example.test/result?secret=x'}]:
            p.write_text(json.dumps(dict(d,**change)))
            with self.assertRaises(ValueError):attach_result_delivery(envelope(self.task()),self.w)
        p.write_text(json.dumps(d)); p.chmod(0o644)
        with self.assertRaises(ValueError):attach_result_delivery(envelope(self.task()),self.w)

if __name__=='__main__': unittest.main()
