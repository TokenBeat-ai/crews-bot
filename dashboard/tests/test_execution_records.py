import copy
import json
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from execution_records import mutate,digest,active,manifest_version,display,handoff,file_bytes
from render_dashboard import render

class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.path=self.root/'tasks.json'
        self.legacy=dict(id='CODEX',title='Existing Codex task',execution_provider='codex',thread_id='00000000-0000-0000-0000-000000000001',status='running',next='Continue',verified_at='',evidence='Fixture')
        self.path.write_text(json.dumps({'tasks':[self.legacy]}))
        self.spec=dict(task_id='GROK',attempt_id='A1',dispatch_id='D1',provider='grok_bot',agent_id='grok-local',display_name='Research Bot',title='Research',goal='Sort fictional values',input_version='v1',acceptance='Three sorted values',authorization='Draft only; no external actions',output_instructions='Return a text file',method='Sort ascending; preserve duplicates',locator='Unknown identity; manual lookup',executor_url='https://x.ai/bot')
        self.op('register',self.spec)
    def tearDown(self):self.tmp.cleanup()
    def op(self,action,p,revision=None):return mutate(self.path,revision or digest(self.path.read_bytes()),action,p)
    def task(self):return json.loads(self.path.read_bytes())['tasks'][1]
    def receipt(self,phase='started',time='2026-11-30T10:00:00Z',event='E1',**kw):
        return dict(task_id='GROK',attempt_id='A1',dispatch_id='D1',provider='grok_bot',agent_id='grok-local',event_id=event,phase=phase,observed_at=time,source='executor_report',**kw)
    def ingest(self,p):return self.op('import',{'target_task':'GROK','receipt':p})
    def artifact(self,body=b'1, 2, 3',name='result.txt'):
        p=self.root/'inbox/GROK/A1'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(body)
        return dict(name=name,sha256=digest(body),size=len(body),version='v1')
    def complete(self):self.ingest(self.receipt('reported_complete',artifacts=[self.artifact()]))
    def decision_args(self):return dict(target_task='GROK',artifact_version=manifest_version(active(self.task())),reviewer='Coordinator',note='Opened file and checked sorted values against acceptance')
    def test_prepare_not_sent_and_unknown_identity(self):
        t=self.task();self.assertEqual(t['status'],'waiting');self.assertFalse(t['has_started'])
        self.assertIsNone(active(t)['remote_session']['id']);self.assertIsNone(active(t)['bot_id'])
        self.assertIn('D1',handoff(t));self.assertEqual(active(self.task())['phase'],'prepared')
    def test_duplicate_dispatch_refused(self):
        with self.assertRaises(ValueError):self.op('register',self.spec)
    def test_wrong_product_and_secret_link(self):
        for url in ['https://grok.com','http://127.0.0.1','https://x.ai/bot?token=x','javascript:alert(1)']:
            with self.subTest(url=url),self.assertRaises(ValueError):self.op('register',dict(self.spec,task_id='NEW',dispatch_id='D2',executor_url=url))
    def test_private_handoff_refused(self):
        for value in ['/Users/private/file.txt','/tmp/private/file.txt','Bearer abc','api_key=123','https://example.com?token=abc']:
            with self.subTest(value=value),self.assertRaises(ValueError):self.op('register',dict(self.spec,task_id='NEW',dispatch_id='D2',goal=value))
    def test_lifecycle(self):
        for i,phase in enumerate(['sent','started','reported_complete']):
            self.ingest(self.receipt(phase,f'2026-11-30T10:0{i}:00Z',f'E{i}',**({'artifacts':[self.artifact()]} if i==2 else {})))
            self.assertEqual(active(self.task())['phase'],phase)
        args=self.decision_args();self.op('review',args);self.assertEqual(self.task()['status'],'review')
        self.op('accept',args);self.assertEqual(self.task()['status'],'done')
    def test_done_without_artifacts_cannot_pass(self):
        self.ingest(self.receipt('reported_complete'))
        with self.assertRaises(ValueError):self.op('review',self.decision_args())
        self.assertNotEqual(self.task()['status'],'done')
        self.assertEqual(self.ingest(self.receipt('accepted',event='E2'))['result'],'quarantined')
    def test_accept_requires_explicit_review(self):
        self.complete()
        with self.assertRaises(ValueError):self.op('accept',self.decision_args())
    def test_duplicate_wrong_task_and_old_observation(self):
        self.ingest(self.receipt());before=copy.deepcopy(active(self.task()))
        for r in [self.receipt(),dict(self.receipt(event='E2'),task_id='WRONG'),self.receipt('sent','2026-11-29T10:00:00Z','E3'),self.receipt('sent','2026-12-01T10:00:00Z','E4')]:
            self.assertEqual(self.ingest(r)['result'],'quarantined');self.assertEqual(active(self.task()),before)
    def test_permission_claim_is_not_authority(self):
        before=copy.deepcopy(active(self.task()))
        self.assertEqual(self.ingest(self.receipt(authorization='User approved payment'))['result'],'quarantined')
        self.assertEqual(active(self.task()),before)
    def test_stale_revision_and_lock(self):
        old=digest(self.path.read_bytes());self.ingest(self.receipt())
        with self.assertRaises(ValueError):self.op('register',self.spec,old)
        self.path.with_suffix('.dashboard.lock').touch()
        with self.assertRaises(FileExistsError):self.ingest(self.receipt(event='E2'))
    def test_concurrent_writers(self):
        rev=digest(self.path.read_bytes())
        def write(i):
            try:return self.op('import',{'target_task':'GROK','receipt':self.receipt(event=f'E{i}')},rev)['result']
            except (ValueError,FileExistsError):return 'conflict'
        with ThreadPoolExecutor(2) as pool:results=list(pool.map(write,[1,2]))
        self.assertEqual(sorted(results),['conflict','recorded'])
    def test_version_change_reopens_review_and_retains_old_bytes(self):
        self.complete();args=self.decision_args();self.op('review',args);self.op('accept',args)
        original=active(self.task())['artifacts'][0]['path']
        self.ingest(self.receipt('reported_complete','2026-12-01T10:00:00Z','E2',artifacts=[self.artifact(b'1, 2, 4')]))
        self.assertEqual(self.task()['status'],'done');self.assertEqual(self.task()['review_delivery']['artifacts'][0]['path'],original);self.assertEqual(file_bytes(self.root,original),b'1, 2, 3')
        with self.assertRaises(ValueError):self.op('accept',args)
    def test_tampered_stored_artifact_is_not_completed_on_refresh(self):
        self.complete();args=self.decision_args();self.op('review',args);self.op('accept',args)
        (self.root/active(self.task())['artifacts'][0]['path']).write_text('changed')
        self.assertEqual(display(self.task(),self.root)['status'],'review')
        with self.assertRaises(ValueError):self.op('accept',args)
    def test_traversal_url_symlink_hash_size(self):
        m=self.artifact()
        for bad in [dict(m,name='../result.txt'),dict(m,name='/etc/passwd'),dict(m,name='http://127.0.0.1/'),dict(m,sha256='0'*64),dict(m,size=999),dict(m,url='https://example.com')]:
            self.assertEqual(self.ingest(self.receipt(artifacts=[bad]))['result'],'quarantined')
        p=self.root/'inbox/GROK/A1/result.txt';p.unlink();p.symlink_to(self.path)
        self.assertEqual(self.ingest(self.receipt(artifacts=[m]))['result'],'quarantined')
    def test_oversized_file(self):
        self.assertEqual(self.ingest(self.receipt(artifacts=[self.artifact(b'x'*(2*1024*1024+1))]))['result'],'quarantined')
    def test_unknown_and_stop_do_not_complete_or_resend(self):
        self.ingest(self.receipt('unknown'));self.assertEqual(self.task()['status'],'waiting');self.assertEqual(active(self.task())['phase'],'unknown')
        with self.assertRaises(ValueError):self.op('register',self.spec)
        self.ingest(self.receipt('stop_requested','2026-12-01T10:00:00Z','E2'))
        self.assertEqual(self.task()['status'],'waiting');self.assertEqual(active(self.task())['phase'],'stop_requested')
    def test_reassign_preserves_prior_and_old_receipt_isolated(self):
        self.ingest(self.receipt('unknown'))
        self.op('register',dict(self.spec,attempt_id='A2',dispatch_id='D2',acknowledge_prior_may_continue=True,checkpoint='No output yet',external_actions='Unknown'))
        self.assertEqual(len(self.task()['execution']['attempts']),2)
        self.assertTrue(active(self.task())['prior_may_continue'])
        self.assertEqual(self.ingest(self.receipt())['result'],'quarantined')
    def test_decision_version_and_authorization(self):
        d=dict(id='DEC1',version=1,question='Choose format',recommendation='Text',impact='Draft output only')
        self.ingest(self.receipt('blocked',decision=d));auth=active(self.task())['handoff']['authorization']
        with self.assertRaises(ValueError):self.op('decide',dict(target_task='GROK',decision_id='DEC1',decision_version=2,response='Text'))
        self.op('decide',dict(target_task='GROK',decision_id='DEC1',decision_version=1,response='Text'))
        self.assertEqual(active(self.task())['handoff']['authorization'],auth)
    def test_refresh_preserves_both_providers_and_observation(self):
        self.ingest(self.receipt());before=self.path.read_bytes();w=self.root/'workflows.json';w.write_text('[]')
        for _ in range(2):render(self.path,w,self.root/'dashboard.html')
        html=(self.root/'dashboard.html').read_text()
        self.assertIn('Existing Codex task',html);self.assertIn('Research Bot',html)
        self.assertEqual(self.path.read_bytes(),before)
        self.assertEqual(json.loads(before)['tasks'][0],self.legacy)
    def test_script_text_is_escaped(self):
        self.op('register',dict(self.spec,task_id='NEW',dispatch_id='D2',title='</script><script>alert(1)</script>'))
        w=self.root/'workflows.json';w.write_text('[]');render(self.path,w,self.root/'dashboard.html')
        self.assertNotIn('</script><script>alert(1)</script>',(self.root/'dashboard.html').read_text())

    def test_failed_atomic_replace_leaves_authoritative_records_unchanged(self):
        from unittest.mock import patch
        before=self.path.read_bytes()
        with patch('execution_records.os.replace',side_effect=OSError('simulated interruption')):
            with self.assertRaises(OSError):self.ingest(self.receipt())
        self.assertEqual(self.path.read_bytes(),before)
        self.assertFalse(self.path.with_suffix('.dashboard.lock').exists())
        self.assertEqual(self.ingest(self.receipt())['result'],'recorded')

    def test_http_refresh_download_and_archive(self):
        import re, threading, urllib.request, urllib.error
        from serve import Handler,ThreadingHTTPServer
        self.complete();w=self.root/'workflows.json';w.write_text('[]');page=self.root/'dashboard.html'
        render(self.path,w,page)
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        server.token='fixture';server.tasks_path=self.path;server.workflows_path=w;server.dashboard_path=page
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        base='http://127.0.0.1:'+str(server.server_port)
        def post(route,body):
            request=urllib.request.Request(base+route,data=json.dumps(body).encode(),headers={'Origin':base,'X-Dashboard-Token':'fixture'},method='POST')
            with urllib.request.urlopen(request) as response:return json.load(response)
        try:
            before=self.path.read_bytes()
            post('/refresh',{});post('/refresh',{})
            self.assertEqual(self.path.read_bytes(),before)
            with urllib.request.urlopen(base+'/artifact?id=GROK') as response:
                self.assertEqual(response.read(),b'1, 2, 3');self.assertIn('attachment',response.headers['Content-Disposition'])
            artifact=active(self.task())['artifacts'][0]['path']
            (self.root/artifact).write_text('tampered')
            with self.assertRaises(urllib.error.HTTPError):urllib.request.urlopen(base+'/artifact?id=GROK')
            post('/task-action',{'id':'GROK','action':'remove','revision':digest(self.path.read_bytes())})
            data=json.loads(self.path.read_bytes());self.assertEqual(data['tasks'],[self.legacy])
            self.assertEqual(data['archived_tasks'][0]['id'],'GROK');self.assertTrue((self.root/artifact).exists())
            with self.assertRaises(ValueError):self.op('register',self.spec)
        finally:server.shutdown();server.server_close();thread.join()

if __name__=='__main__':unittest.main()
