import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from execution_records import mutate,digest,active,now
from grok_dispatch import Dispatcher,endpoint_check,public_address,records,post_once

class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.w=Path(self.tmp.name);self.p=self.w/'tasks.json'
        self.p.write_text('{"tasks":[]}');(self.w/'workflows.json').write_text('[]')
        spec=json.loads((Path(__file__).resolve().parents[1]/'examples/manual-execution/register.json').read_text())
        mutate(self.p,self.rev(),'register',spec)
        self.d=Dispatcher(self.p,self.w/'workflows.json',self.w/'dashboard.html','C1','grok-manual',['DEMO-GROK'],'api2.cursor.sh','session-fixture')
        self.d.load('https://api2.cursor.sh/fixture','fixture-key');self.calls=0
    def tearDown(self):self.tmp.cleanup()
    def rev(self):return digest(self.p.read_bytes())
    def a(self):return active(json.loads(self.p.read_bytes())['tasks'][0])
    def response(self,*args):
        self.calls+=1
        self.assertEqual(self.a()['phase'],'sending')
        self.assertEqual(self.a()['transport']['outcome'],'delivery_unknown')
        return {'outcome':'submitted','http_status':200,'observed_at':now()}
    def send(self,transport=None):return self.d.send('DEMO-GROK',self.rev(),transport or self.response)
    def test_success_persists_before_send_and_publishes(self):
        result=self.send();self.assertTrue(result['dashboard_published']);self.assertEqual(self.a()['phase'],'sent')
        self.assertEqual(self.a()['remote_session']['id'],'session-fixture');self.assertIsNone(self.a()['remote_session']['run_id'])
        self.assertIn('routine_webhook_response',(self.w/'dashboard.html').read_text())
        self.assertNotIn('fixture-key',self.p.read_text());self.assertNotIn('/fixture',self.p.read_text())
    def test_repeat_does_not_send_again(self):
        self.send();result=self.send();self.assertEqual(self.calls,1);self.assertFalse(result['network_attempted'])
    def test_timeout_unknown_no_retry(self):
        def timeout(*args):self.calls+=1;raise TimeoutError('secret must not be recorded')
        self.send(timeout);self.assertEqual(self.a()['phase'],'unknown');self.send();self.assertEqual(self.calls,1)
        self.assertNotIn('secret must',self.p.read_text())
    def test_crash_reservation_survives_restart(self):
        def crash(*args):raise SystemExit(73)
        with self.assertRaises(SystemExit):self.send(crash)
        self.assertEqual(self.a()['phase'],'sending')
        d=Dispatcher(self.p,self.w/'workflows.json',self.w/'dashboard.html','C1','grok-manual',['DEMO-GROK'],'api2.cursor.sh')
        d.load('https://api2.cursor.sh/fixture','fixture-key')
        self.assertFalse(d.send('DEMO-GROK',self.rev(),self.response)['network_attempted']);self.assertEqual(self.calls,0)
    def test_stale_revision_no_network(self):
        with self.assertRaises(ValueError):self.d.send('DEMO-GROK','stale',self.response)
        self.assertEqual(self.calls,0);self.assertNotIn('transport',self.a())
    def test_wrong_task_and_agent_no_network(self):
        with self.assertRaises(ValueError):self.d.send('OTHER',self.rev(),self.response)
        self.d.agent_id='OTHER'
        with self.assertRaises(ValueError):self.send()
        self.assertEqual(self.calls,0)
    def test_secret_session_cleared_or_expired(self):
        self.d.started-=7201
        with self.assertRaises(ValueError):self.send()
        self.d.clear();self.assertIsNone(self.d.key)
    def test_concurrent_dispatch_only_one_call(self):
        revision=self.rev()
        def call(_):
            try:return self.d.send('DEMO-GROK',revision,self.response)
            except (ValueError,FileExistsError):return 'conflict'
        with ThreadPoolExecutor(2) as pool:results=list(pool.map(call,[1,2]))
        self.assertEqual(self.calls,1);self.assertIn('conflict',results)
    def test_changed_payload_refused_after_send(self):
        self.send()
        with records(self.p) as data:active(data['tasks'][0])['handoff']['goal']='Different goal'
        with self.assertRaises(ValueError):self.send()
        self.assertEqual(self.calls,1)
    def test_rejected_is_not_completed_or_retried(self):
        result=self.send(lambda *args:{'outcome':'rejected','http_status':401,'observed_at':now()})
        self.assertEqual(self.a()['phase'],'blocked');self.assertEqual(result['http_status'],401)
        self.assertFalse(self.send()['network_attempted'])
    def test_newer_receipt_not_overwritten_by_http(self):
        def receipt(*args):
            with records(self.p) as data:active(data['tasks'][0])['phase']='started'
            return {'outcome':'submitted','http_status':200,'observed_at':now()}
        self.send(receipt);self.assertEqual(self.a()['phase'],'started')
    def test_endpoint_and_dns_guards(self):
        for url in ['http://api2.cursor.sh/x','https://evil.com/x','https://api2.cursor.sh@evil.com/x','https://api2.cursor.sh:444/x','https://api2.cursor.sh/x#secret']:
            with self.subTest(url=url),self.assertRaises(ValueError):endpoint_check(url,'api2.cursor.sh')
        with patch('grok_dispatch.socket.getaddrinfo',return_value=[(0,0,0,'',('127.0.0.1',443))]):
            with self.assertRaises(ValueError):public_address('api2.cursor.sh')
    def test_failed_publish_does_not_resend(self):
        with patch.object(self.d,'publish',side_effect=OSError('fixture')):result=self.send()
        self.assertFalse(result['dashboard_published']);self.assertEqual(self.a()['phase'],'sent');self.send();self.assertEqual(self.calls,1)

    def test_local_credential_setup_and_auth_boundary(self):
        import subprocess,urllib.request,urllib.error,signal
        script=Path(__file__).resolve().parents[1]/'grok_dispatch.py'
        process=subprocess.Popen([sys.executable,str(script),'--workspace',str(self.w),'serve','--connection','C1','--agent','grok-manual','--allow-task','DEMO-GROK','--approved-host','api2.cursor.sh'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            url=process.stdout.readline().strip().split('=',1)[1]
            from urllib.parse import urlsplit,urlencode
            base='http://'+urlsplit(url).netloc
            with urllib.request.urlopen(url) as response:self.assertEqual(response.headers['Referrer-Policy'],'same-origin')
            payload=urlencode({'endpoint':'https://api2.cursor.sh/fixture','key':'fake-only-existing-key'}).encode()
            request=urllib.request.Request(url,data=payload,headers={'Origin':'http://wrong.example'})
            with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(request)
            self.assertEqual(error.exception.code,403)
            request=urllib.request.Request(url,data=payload,headers={'Origin':base})
            with urllib.request.urlopen(request) as response:self.assertIn(b'Connection ready',response.read())
            descriptor=self.w/'.grok-dispatch-session.json'
            self.assertEqual(descriptor.stat().st_mode&0o077,0)
            self.assertNotIn('fake-only-existing-key',descriptor.read_text()+self.p.read_text())
            request=urllib.request.Request(base+'/send',data=b'{}')
            with self.assertRaises(urllib.error.HTTPError) as error:urllib.request.urlopen(request)
            self.assertEqual(error.exception.code,403)
            self.assertNotIn('transport',self.a())
        finally:
            process.send_signal(signal.SIGINT);process.communicate(timeout=10)
        self.assertFalse((self.w/'.grok-dispatch-session.json').exists())

if __name__=='__main__':unittest.main()

class NoOpRecordTests(unittest.TestCase):
    def test_no_change_preserves_bytes_mtime_and_backup(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'tasks.json';p.write_bytes(b'{ "tasks": [], "updated_at": "original" }')
            backup=p.with_suffix('.dashboard-backup.json');backup.write_bytes(b'previous real change')
            before=p.read_bytes();stamp=p.stat().st_mtime_ns
            with records(p) as data:
                data['tasks'].append({'id':'temporary'})
                data['tasks'].pop()
            self.assertEqual(p.read_bytes(),before)
            self.assertEqual(p.stat().st_mtime_ns,stamp)
            self.assertEqual(backup.read_bytes(),b'previous real change')
            self.assertFalse(p.with_suffix('.dashboard.lock').exists())
    def test_real_change_still_saves_and_backs_up(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'tasks.json';p.write_bytes(b'{"tasks":[]}');before=p.read_bytes()
            with records(p) as data:data['tasks'].append({'id':'new'})
            self.assertEqual(json.loads(p.read_bytes())['tasks'],[{'id':'new'}])
            self.assertIn('updated_at',json.loads(p.read_bytes()))
            self.assertEqual(p.with_suffix('.dashboard-backup.json').read_bytes(),before)
    def test_concurrent_write_is_not_hidden_by_no_change(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'tasks.json';p.write_bytes(b'{"tasks":[]}')
            with self.assertRaisesRegex(ValueError,'concurrent_writer'):
                with records(p):p.write_bytes(b'{"tasks":[],"external":true}')
            self.assertTrue(json.loads(p.read_bytes())['external'])
