import base64
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from execution_records import active, digest, mutate
from grok_cli import Auth, Client, collect, send

BOT='7ec1e8cd-bb18-4d12-94b3-2b226c40664a'
class Fake:
    def __init__(self):self.calls=[];self.entries=[];self.mid=None;self.fail=False;self.outcome='success'
    def bots(self):return [{'agentId':BOT}]
    def rpc(self,method,body):
        self.calls.append(method)
        if self.fail:raise OSError('offline')
        if method=='ListGrokBotTranscriptEntries':return {'entries':self.entries}
        if method=='SendGrokBotUserMessage':self.text=body['text'];self.mid=body['messageId'];return {'delivery':'GROK_BOT_USER_MESSAGE_DELIVERY_ACCEPTED_TEMPORAL'}
        if method=='ListGrokBotAgentStatuses':return {'statuses':[{'agentId':BOT,'live':{'lastTurnSettlement':{'turnId':'TURN','clientNonce':self.mid,'outcome':self.outcome}}}]}
        if method=='GetGrokBotSendStatus':return {'status':'GROK_BOT_SEND_STATUS_ACCEPTED'}
        raise AssertionError(method)
    def finish(self,text='done',attachment=True,wrong=False):
        bodies=[{'kind':'message','role':'user','clientNonce':self.mid,'requestId':'TURN'}, {'kind':'send-message','requestId':'OTHER' if wrong else 'TURN','message':{'type':'text','content':text}}]
        if attachment:bodies.append({'kind':'send-message','requestId':'OTHER' if wrong else 'TURN','message':{'type':'attachment','url':'file:///home/box/agent-data/agents/'+BOT+'/assets/test.txt','file_name':'test.txt'}})
        self.entries=[{'seq':str(i+1),'body':base64.b64encode(json.dumps(b).encode()).decode()} for i,b in enumerate(bodies)][::-1]
    def download(self,agent,path):return b'1,2,3; sum=6'

class DirectTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.w=Path(self.temp.name);self.path=self.w/'tasks.json'
        self.path.write_text('{"tasks":[]}');(self.w/'workflows.json').write_text('[]')
        spec=json.loads((Path(__file__).resolve().parents[1]/'examples/manual-execution/register.json').read_text())
        mutate(self.path,digest(self.path.read_bytes()),'register',spec);self.client=Fake()
    def tearDown(self):self.temp.cleanup()
    def a(self):return active(json.loads(self.path.read_bytes())['tasks'][0])
    def send(self):return send(self.w,'DEMO-GROK',BOT,digest(self.path.read_bytes()),self.client)
    def test_complete_and_repeat_refresh(self):
        self.send();self.client.finish();result=collect(self.w,'DEMO-GROK',self.client)
        self.assertEqual(result['phase'],'reported_complete');self.assertEqual(self.a()['direct']['turn_id'],'TURN')
        before=self.path.read_bytes();self.assertEqual(collect(self.w,'DEMO-GROK',self.client)['result'],'unchanged');self.assertEqual(before,self.path.read_bytes())
        self.assertEqual((self.w/self.a()['artifacts'][0]['path']).read_bytes(),b'1,2,3; sum=6')
    def test_cross_agent_method_only_in_message(self):
        send(self.w,'DEMO-GROK',BOT,digest(self.path.read_bytes()),self.client,skill_text='\nConfirmed test method')
        self.assertTrue(self.client.text.endswith('Confirmed test method'))
        self.assertNotIn('Confirmed test method',self.path.read_text())
        self.assertEqual(self.a()['direct']['payload_sha256'],digest(self.client.text.encode()))

    def test_no_duplicate_send(self):
        self.send()
        with self.assertRaises(ValueError):self.send()
        self.assertEqual(self.client.calls.count('SendGrokBotUserMessage'),1)
    def test_revision_conflict(self):
        with self.assertRaises(ValueError):send(self.w,'DEMO-GROK',BOT,'stale',self.client)
        self.assertNotIn('SendGrokBotUserMessage',self.client.calls)
    def test_bare_done_not_completion(self):
        self.send();self.client.finish(attachment=False);collect(self.w,'DEMO-GROK',self.client)
        self.assertEqual(self.a()['phase'],'unknown');self.assertEqual(self.a()['artifacts'],[])
    def test_wrong_turn_not_imported(self):
        self.send();self.client.finish(wrong=True);collect(self.w,'DEMO-GROK',self.client)
        self.assertEqual(self.a()['artifacts'],[])
    def test_disconnect_unknown_no_resend(self):
        self.send();self.client.fail=True;collect(self.w,'DEMO-GROK',self.client)
        self.assertEqual(self.a()['phase'],'unknown');self.client.fail=False;self.client.finish();collect(self.w,'DEMO-GROK',self.client)
        self.assertEqual(self.a()['phase'],'reported_complete');self.assertEqual(self.client.calls.count('SendGrokBotUserMessage'),1)
    def test_lock_preserves_records(self):
        self.send();self.client.finish();before=self.path.read_bytes();self.path.with_suffix('.dashboard.lock').touch()
        with self.assertRaises(FileExistsError):collect(self.w,'DEMO-GROK',self.client)
        self.assertEqual(self.path.read_bytes(),before)

    def test_older_response_cannot_replace_new_files(self):
        self.send();self.client.finish();collect(self.w,'DEMO-GROK',self.client)
        before=self.path.read_bytes()
        self.client.entries=self.client.entries[1:]
        self.assertEqual(collect(self.w,'DEMO-GROK',self.client)['result'],'stale_remote_observation')
        self.assertEqual(before,self.path.read_bytes())
    def test_updated_attachment_requires_review_again(self):
        self.send();self.client.finish();collect(self.w,'DEMO-GROK',self.client)
        data=json.loads(self.path.read_bytes());a=active(data['tasks'][0]);a['phase']='accepted';a['accepted_at']='old';a['review']={'version':'old'}
        self.path.write_text(json.dumps(data))
        self.client.entries[0]['updatedSeq']='4'
        self.client.download=lambda agent,path:b'updated result'
        collect(self.w,'DEMO-GROK',self.client)
        self.assertEqual(self.a()['phase'],'reported_complete');self.assertNotIn('accepted_at',self.a())
    def test_unsafe_download_host_rejected(self):
        client=Client(self.w)
        path='/home/box/agent-data/agents/'+BOT+'/assets/test.txt'
        client.rpc=lambda method,body:{'reads':[{'path':path,'url':'https://127.0.0.1/secret','sizeBytes':'1'}]}
        with self.assertRaises(ValueError):client.download(BOT,path)


    def test_concurrent_result_rejected_inside_write_lock(self):
        from grok_results import Receiver
        self.send();self.client.finish()
        task=json.loads(self.path.read_bytes())['tasks'][0];binding=copy.deepcopy(active(task)['direct'])
        collect(self.w,'DEMO-GROK',self.client)
        r=Receiver(self.w,'DEMO-GROK')
        from execution_records import now
        receipt=dict(r.binding,event_id='OLD',phase='started',observed_at=now(),source='executor_report',artifacts=[])
        before=self.path.read_bytes()
        status,result=r.receive(r.token,{'receipt':receipt,'files':[]},expected_direct=binding)
        self.assertEqual(status,409);self.assertEqual(self.a()['phase'],'reported_complete')
    def test_refresh_http_reads_registered_grok_and_downloads(self):
        import threading,urllib.request,re
        from unittest.mock import patch
        from serve import Handler,ThreadingHTTPServer
        self.send();self.client.finish()
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        server.tasks_path=self.path;server.workflows_path=self.w/'workflows.json';server.dashboard_path=self.w/'dashboard.html';server.token='test';server.usage_allowlist=None
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        base='http://127.0.0.1:'+str(server.server_port)
        try:
            with patch('grok_cli.Client',return_value=self.client):
                request=urllib.request.Request(base+'/refresh',data=b'{}',headers={'Origin':base,'X-Dashboard-Token':'test','Content-Type':'application/json'})
                with urllib.request.urlopen(request) as response:result=json.load(response)
            self.assertEqual(result['grok']['results'][0]['phase'],'reported_complete')
            with urllib.request.urlopen(base+'/artifact?id=DEMO-GROK&index=0') as response:self.assertEqual(response.read(),b'1,2,3; sum=6')
        finally:server.shutdown();server.server_close();thread.join()


    def test_expired_live_status_does_not_prove_attachment_is_final(self):
        self.send();self.client.finish()
        original=self.client.rpc
        self.client.rpc=lambda method,body: {'statuses':[{'agentId':BOT}]} if method=='ListGrokBotAgentStatuses' else original(method,body)
        result=collect(self.w,'DEMO-GROK',self.client)
        self.assertEqual(result['phase'],'started')
        self.assertEqual(self.a()['artifacts'],[])
        self.assertFalse(self.a()['direct']['settled'])
        before=self.path.read_bytes()
        self.assertEqual(collect(self.w,'DEMO-GROK',self.client)['result'],'unchanged')
        self.assertEqual(before,self.path.read_bytes())

    def test_explicit_migration_turn_binding(self):
        self.send();self.client.finish(wrong=True)
        data=json.loads(self.path.read_bytes());active(data['tasks'][0])['direct']['related_turn_ids']=['OTHER'];self.path.write_text(json.dumps(data))
        self.assertEqual(collect(self.w,'DEMO-GROK',self.client)['artifact_count'],1)

    def test_auth_permissions_and_symlink(self):
        auth=Auth(self.w);auth.save({'access':'synthetic'})
        self.assertEqual(auth.path.stat().st_mode&0o777,0o600)
        auth.path.chmod(0o644)
        with self.assertRaises(ValueError):auth.read()
    def test_unapproved_attachment_path(self):
        client=Client(self.w)
        for path in ['/etc/passwd','/home/box/agent-data/agents/'+BOT+'/assets/../secret']:
            with self.assertRaises(ValueError):client.download(BOT,path)
    def test_remote_success_never_accepts(self):
        self.send();self.client.finish();collect(self.w,'DEMO-GROK',self.client)
        self.assertNotEqual(self.a()['phase'],'accepted');self.assertNotIn('accepted_at',self.a())

if __name__=='__main__':unittest.main()
