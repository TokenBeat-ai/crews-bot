import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import uuid
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workspace_entry as entry
import workspace_runtime as runtime
import codex_cli
from execution_records import canonical,digest,active,manifest_version
from test_sync_worker import CodexNative

class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.w=self.root/'board';self.w.mkdir();(self.w/'tasks.json').write_text('{"tasks":[]}');(self.w/'workflows.json').write_text('[]')
        self.route=dict(executable='/fixture/codex',version=runtime.VERSION,account='account-hash',account_label='f***@example.test',plan='pro',model='fixture-model',provider='OpenAI',billing='ChatGPT subscription',inference_verified=False)
        self.body=dict(request_id=str(uuid.uuid4()),title='Fictional plan',message='Give a short plan',acceptance='Three clear steps',identity=digest(canonical(self.route)),confirmed=True)
        self.native=CodexNative()
        self.patches=[patch('workspace_entry.runtime',return_value=self.route),patch('workspace_runtime.inspect',return_value=self.route),patch('codex_cli.Native',return_value=self.native)]
        for p in self.patches:p.start()
    def tearDown(self):
        for p in reversed(self.patches):p.stop()
        self.tmp.cleanup()
    def test_shared_registry_duplicate_and_changed_duplicate(self):
        r=entry.submit(self.w,self.body);self.assertEqual(r['result'],'reserved');entry.submit(self.w,self.body);self.assertEqual(self.native.calls,1)
        with self.assertRaises(ValueError):entry.submit(self.w,dict(self.body,message='changed'))
        self.assertEqual(len(json.loads((self.w/'tasks.json').read_text())['tasks']),1)
    def test_identity_and_scope_fail_before_launch(self):
        for change in ({'identity':'stale'},{'confirmed':False},{'cwd':'/tmp/elsewhere'},{'title':''}):
            with self.assertRaises(ValueError):entry.submit(self.w,dict(self.body,**change))
        self.assertEqual(self.native.calls,0)
    def test_status_does_not_expose_private_identity_or_launch(self):
        status=entry.status(self.w);self.assertTrue(status['ready']);self.assertNotIn('account',status);self.assertNotIn('executable',status);self.assertFalse(status['inference_verified']);self.assertEqual(self.native.calls,0)
    def test_reply_preserves_subscription_identity(self):
        from sync_worker import continue_task
        from sync_state import basis
        r=entry.submit(self.w,self.body);tid=r['task_id'];self.native.finish();codex_cli.collect(self.w,tid,self.native)
        a=active(json.loads((self.w/'tasks.json').read_text())['tasks'][0])
        continue_task(self.w,dict(task_id=tid,basis_revision=basis(a),dispatch_id='revision-2',text='Revise step one'))
        a=active(json.loads((self.w/'tasks.json').read_text())['tasks'][0]);self.assertEqual(a['codex']['subscription_route'],self.route);self.assertEqual(self.native.calls,2)
    def test_changed_account_blocks_continuation(self):
        entry.submit(self.w,self.body)
        with self.assertRaises(ValueError):runtime.same_identity(self.route,dict(self.route,account='other'))
    def test_environment_excludes_api_credentials(self):
        with patch.dict('os.environ',{'OPENAI_API_KEY':'private','OPENAI_BASE_URL':'https://example.test','CODEX_ACCESS_TOKEN':'private'}):
            env=runtime.environment();self.assertNotIn('OPENAI_API_KEY',env);self.assertNotIn('OPENAI_BASE_URL',env);self.assertNotIn('CODEX_ACCESS_TOKEN',env)

class RuntimePolicyTests(unittest.TestCase):
    def probe(self,account=None,config=None):
        from unittest.mock import MagicMock
        p=MagicMock();p.call.side_effect=[{}, {'account':account or {'type':'chatgpt','email':'fiction@example.test','planType':'pro'}}, {'config':config or {'model':'fixture'}}, {'data':[{'model':'fixture','isDefault':True}]}]
        return p
    def test_api_login_rejected_without_turn(self):
        from types import SimpleNamespace
        p=self.probe(account={'type':'apiKey'})
        with patch('workspace_runtime.Probe',return_value=p),patch('workspace_runtime.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout=runtime.VERSION)):
            with self.assertRaises(ValueError):runtime.inspect('/fixture/codex','/tmp')
        self.assertNotIn('turn/start',[x.args[0] for x in p.call.call_args_list]);p.close.assert_called_once()
    def test_custom_provider_rejected(self):
        from types import SimpleNamespace
        p=self.probe(config={'model':'fixture','model_provider':'gateway'})
        with patch('workspace_runtime.Probe',return_value=p),patch('workspace_runtime.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout=runtime.VERSION)):
            with self.assertRaises(ValueError):runtime.inspect('/fixture/codex','/tmp')
    def test_official_trailing_slash_and_disabled_connectors(self):
        from types import SimpleNamespace
        p=self.probe(config={'model':'fixture','chatgpt_base_url':'https://chatgpt.com/backend-api/','mcp_servers':{'fixture':{}}})
        with patch('workspace_runtime.Probe',return_value=p),patch('workspace_runtime.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout=runtime.VERSION)):
            route=runtime.inspect('/fixture/codex','/tmp')
        self.assertEqual(route['account_label'],'f***@example.test');self.assertIn('mcp_servers.fixture.enabled=false',runtime.flags(route));self.assertIn('forced_login_method="chatgpt"',runtime.flags(route))
