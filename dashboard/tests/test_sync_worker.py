import copy
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
import uuid
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import claude_cli
import codex_cli
import grok_cli
from test_claude_cli import FakeNative
from test_grok_cli import Fake, BOT
from execution_records import active,digest,mutate,manifest_version
from sync_state import submit,state,basis,decorate
from sync_worker import Worker,continue_task

class SyncTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.w=self.root/'board';self.w.mkdir();self.path=self.w/'tasks.json'
        self.path.write_text('{"tasks":[]}');(self.w/'workflows.json').write_text('[]');self.native=FakeNative();self.time=1000
    def tearDown(self):self.temp.cleanup()
    def task(self,tid='a'):return next(t for t in json.loads(self.path.read_text())['tasks'] if t['id']==tid)
    def start(self,tid='a'):
        cwd=self.root/tid;cwd.mkdir()
        spec=dict(task_id=tid,attempt_id='A1',dispatch_id=tid+'-A1',cwd=str(cwd),title='Trial',goal='Return three lines',authorization='Text only',acceptance='Three lines',text_only=True,visible_terminal=False)
        claude_cli.execute(self.w,spec,digest(self.path.read_bytes()),self.native)
    def finish(self,tid='a'):
        b=active(self.task(tid))['claude'];next(r for r in self.native.sessions if r['name']==b['name'])['state']='done';claude_cli.collect(self.w,tid,self.native)
    def body(self,tid='a',rid='r1'):
        return dict(task_id=tid,reply_id=rid,basis_revision=basis(active(self.task(tid))),text='Shorten the first line')
    def worker(self,dispatch=None):return Worker(self.w,publish=lambda:None,clock=lambda:self.time,**({'dispatch':dispatch} if dispatch else {}))
    def test_usage_collection_is_periodic_and_opt_in(self):
        calls=[]
        worker=Worker(self.w,publish=lambda:calls.append('published'),clock=lambda:self.time,usage_allowlist=self.w/'usage-allowlist.json')
        with patch('usage_snapshot.refresh_selected') as refresh:
            worker.tick(dispatch=False)
            self.assertEqual(refresh.call_count,1)
            self.time+=10;worker.tick(dispatch=False)
            self.assertEqual(refresh.call_count,1)
            self.time+=60;worker.tick(dispatch=False)
            self.assertEqual(refresh.call_count,2)
            self.worker().tick(dispatch=False)
            self.assertEqual(refresh.call_count,2)
        self.assertGreaterEqual(len(calls),2)
    def test_queue_duplicate_changed_duplicate_and_private_projection(self):
        self.start();self.finish();b=self.body();first=submit(self.w,b);self.assertEqual(submit(self.w,b),first)
        with self.assertRaises(ValueError):submit(self.w,dict(b,text='Changed duplicate'))
        views=[{'id':'a'}];decorate(views,self.w);self.assertEqual(views[0]['reply_view']['replies'][0]['status'],'queued')
        self.assertNotIn('cwd',json.dumps(views));self.assertNotIn('authorization',json.dumps(views))
    def test_two_concurrent_identical_submissions_reserve_once(self):
        self.start();self.finish();b=self.body();threads=[threading.Thread(target=submit,args=(self.w,b)) for _ in range(2)]
        for t in threads:t.start()
        for t in threads:t.join()
        with state(self.w) as s:self.assertEqual(len(s['replies']),1)
    def test_unknown_keys_paths_or_missing_binding_rejected(self):
        self.start();self.finish();b=self.body()
        for extra in [dict(command='echo bad'),dict(text='token=secret'),dict(basis_revision='stale')]:
            with self.assertRaises(ValueError):submit(self.w,dict(b,**extra))
    def test_unaccepted_version_can_continue_without_accepting_v1(self):
        self.start();self.finish();b=self.body();submit(self.w,b)
        with patch('sync_worker.claude_cli.Native',return_value=self.native):self.worker().drain()
        attempts=self.task()['execution']['attempts'];self.assertEqual(len(attempts),2);self.assertEqual(attempts[0]['phase'],'reported_complete');self.assertNotIn('accepted_at',attempts[0]);self.assertEqual(self.native.calls,2)
        self.worker().drain();self.assertEqual(self.native.calls,2)
    def test_stale_second_reply_never_sends(self):
        self.start();self.finish();submit(self.w,self.body());submit(self.w,self.body(rid='r2'))
        with patch('sync_worker.claude_cli.Native',return_value=self.native):
            self.worker().drain();self.finish();self.worker().drain()
        with state(self.w) as s:self.assertEqual(s['replies'][1]['status'],'stale')
        self.assertEqual(self.native.calls,2)
    def test_queue_does_not_regress_running_task_and_becomes_stale_on_delivery(self):
        self.start();submit(self.w,self.body());self.worker().drain();self.assertEqual(self.task()['status'],'running')
        self.finish();self.worker().drain()
        with state(self.w) as s:self.assertEqual(s['replies'][0]['status'],'stale')
        self.assertEqual(self.native.calls,1)
    def test_archive_pauses_dispatch(self):
        self.start();self.finish();submit(self.w,self.body());d=json.loads(self.path.read_text());d['archived_tasks']=d['tasks'];d['tasks']=[];self.path.write_text(json.dumps(d));self.worker().drain()
        with state(self.w) as s:self.assertEqual(s['replies'][0]['status'],'cancelled')
        self.assertEqual(self.native.calls,1)
    def test_native_busy_and_scope_changes_do_not_dispatch(self):
        self.start();self.finish();submit(self.w,self.body());self.native.sessions[0]['state']='working'
        with patch('sync_worker.claude_cli.Native',return_value=self.native):self.worker().drain()
        self.assertEqual(self.native.calls,1)
        with state(self.w) as s:self.assertEqual(s['replies'][0]['status'],'not_sent')
    def test_permission_wait_reply_rejected_and_observed_at_sixty_seconds(self):
        self.start();self.native.sessions[0].update(state='blocked',waitingFor='permission prompt');claude_cli.collect(self.w,'a',self.native)
        with self.assertRaises(ValueError):submit(self.w,self.body())
        worker=self.worker()
        with patch('sync_worker.claude_cli.collect',return_value={'result':'observed'}) as collect:
            worker.tick();self.time+=30;worker.tick();self.assertEqual(collect.call_count,1);self.time+=30;worker.tick();self.assertEqual(collect.call_count,2)
    def test_manual_observation_never_dispatches_and_coalesces(self):
        self.start();self.finish();submit(self.w,self.body());dispatch=lambda *a:self.fail('Refresh dispatched work')
        worker=self.worker(dispatch)
        with patch('sync_worker.claude_cli.collect',return_value={'result':'observed'}) as collect:
            worker.tick(force=True,dispatch=False);worker.tick(force=True,dispatch=False);self.assertEqual(collect.call_count,1)
        self.assertEqual(self.native.calls,1)
    def test_terminal_stops_periodic_collection(self):
        self.start();self.finish()
        with patch('sync_worker.claude_cli.collect') as collect:self.worker().tick();collect.assert_not_called()
    def test_backoff_three_failures_pause_and_manual_repair(self):
        self.start();worker=self.worker()
        with patch('sync_worker.claude_cli.collect',return_value={'result':'unavailable'}) as collect:
            for delay in [0,60,120]:self.time+=delay;worker.tick()
            self.time+=600;worker.tick();self.assertEqual(collect.call_count,3)
        with state(self.w) as s:self.assertTrue(s['observations']['a']['paused'])
        with patch('sync_worker.claude_cli.collect',return_value={'result':'observed'}):worker.tick(force=True,dispatch=False)
        with state(self.w) as s:self.assertFalse(s['observations']['a']['paused'])
    def test_crash_reservation_reconciles_without_dispatch(self):
        self.start();self.finish();submit(self.w,self.body())
        with state(self.w) as s:s['replies'][0]['status']='dispatching'
        worker=self.worker(lambda *a:self.fail('Unsafe replay'))
        with patch.object(worker,'run',return_value=None):worker.start();worker.thread.join();worker.close()
        worker.drain()
        with state(self.w) as s:self.assertEqual(s['replies'][0]['status'],'unknown')
        self.assertEqual(self.native.calls,1)
    def test_claude_observer_is_network_and_process_isolated(self):
        fake=type('Result',(),{'returncode':0,'stdout':'[]'})()
        with patch('claude_cli.subprocess.run',return_value=fake) as run:
            claude_cli.Native('/fixture/claude').rows(str(self.root))
        args=run.call_args.args[0];self.assertEqual(args[0],'/usr/bin/sandbox-exec');self.assertIn('(deny network*)',args[2]);self.assertIn('(deny process-fork)',args[2]);self.assertIn('agents',args)
    def test_artifact_tamper_prevents_revision(self):
        self.start();self.finish();submit(self.w,self.body());a=active(self.task());(self.w/a['artifacts'][0]['path']).write_text('tampered')
        with patch('sync_worker.claude_cli.Native',return_value=self.native):self.worker().drain()
        self.assertEqual(self.native.calls,1)

class CodexNative:
    executable='/fixture/codex'
    def __init__(self):self.calls=0;self.sid=str(uuid.uuid4());self.signature='stamp'
    def version(self,cwd):return codex_cli.VERSION
    def stamp(self,sid):return self.signature
    def launch(self,b,prompt):
        self.calls+=1;self.binding=b
        path=Path(b['request']).parent/'events.jsonl';path.write_text(json.dumps({'type':'thread.started','thread_id':self.sid})+'\n'+json.dumps({'type':'turn.started'})+'\n')
    def finish(self,text='A short result for review'):
        root=Path(self.binding['request']).parent
        with (root/'events.jsonl').open('a') as f:
            for e in [{'type':'item.completed','item':{'type':'agent_message','text':text}},{'type':'turn.completed'}]:f.write(json.dumps(e)+'\n')
        (root/'exit.json').write_text('{"exit_code":0}')

class CodexTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.w=self.root/'board';self.w.mkdir();self.cwd=self.root/'task';self.cwd.mkdir();self.path=self.w/'tasks.json';self.path.write_text('{"tasks":[]}');(self.w/'workflows.json').write_text('[]');self.native=CodexNative()
        self.spec=dict(task_id='c',attempt_id='A1',dispatch_id='c-A1',title='Trial',cwd=str(self.cwd),goal='Three lines',authorization='Text only',acceptance='Three lines')
    def tearDown(self):self.temp.cleanup()
    def a(self):return active(json.loads(self.path.read_text())['tasks'][0])
    def run_task(self,spec=None):return codex_cli.execute(self.w,spec or self.spec,digest(self.path.read_bytes()),self.native)
    def test_execution_results_continuation_and_version_history(self):
        self.run_task();self.assertEqual(self.a()['phase'],'sending');codex_cli.collect(self.w,'c',self.native);self.assertEqual(self.a()['phase'],'started');self.native.finish();codex_cli.collect(self.w,'c',self.native);self.assertEqual(self.a()['phase'],'reported_complete')
        spec=dict(self.spec,attempt_id='A2',dispatch_id='c-A2',basis_artifact_version=manifest_version(self.a()),goal='Revise first line');self.run_task(spec);self.assertEqual(self.a()['codex']['predecessor'],self.native.sid);self.native.finish('Second result');codex_cli.collect(self.w,'c',self.native)
        self.assertEqual(self.a()['phase'],'reported_complete');self.assertEqual(len(json.loads(self.path.read_text())['tasks'][0]['execution']['attempts']),2);self.assertEqual(self.native.calls,2)
    def test_duplicate_and_readonly_collect_never_launch(self):
        self.run_task();self.run_task();self.native.finish()
        for _ in range(3):codex_cli.collect(self.w,'c',self.native)
        self.assertEqual(self.native.calls,1)
    def test_external_native_edit_blocks_resume(self):
        self.run_task();self.native.finish();codex_cli.collect(self.w,'c',self.native);self.native.signature='externally-changed'
        with self.assertRaises(ValueError):self.run_task(dict(self.spec,attempt_id='A2',dispatch_id='c-A2',basis_artifact_version=manifest_version(self.a())))
        self.assertEqual(self.native.calls,1)
    def test_exit_without_complete_or_output_is_not_delivery(self):
        self.run_task();root=Path(self.native.binding['request']).parent;(root/'exit.json').write_text('{"exit_code":0}');codex_cli.collect(self.w,'c',self.native);self.assertEqual(self.a()['phase'],'blocked');self.assertFalse(self.a()['artifacts'])
    def test_wrong_session_and_partial_line_are_not_completion(self):
        self.run_task();root=Path(self.native.binding['request']).parent
        with (root/'events.jsonl').open('a') as f:f.write('{"type":')
        codex_cli.collect(self.w,'c',self.native);self.assertEqual(self.a()['phase'],'started')
        (root/'events.jsonl').write_text(json.dumps({'type':'thread.started','thread_id':str(uuid.uuid4())})+'\n');codex_cli.collect(self.w,'c',self.native);self.assertEqual(self.a()['phase'],'unknown')

class GrokObservationTests(unittest.TestCase):
    def test_observer_disallows_all_send_and_model_methods(self):
        c=Fake();o=grok_cli.ObserverClient(c)
        for name in ['SendGrokBotUserMessage','StartTask','Summarize','ChatCompletion','ListGrokBotAgents']:
            with self.assertRaises(ValueError):o.rpc(name,{})
        self.assertEqual(c.calls,[])
    def test_echo_only_and_intermediate_attachment_not_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=Path(tmp);p=w/'tasks.json';p.write_text('{"tasks":[]}');(w/'workflows.json').write_text('[]')
            spec=json.loads((Path(__file__).resolve().parents[1]/'examples/manual-execution/register.json').read_text());mutate(p,digest(p.read_bytes()),'register',spec);c=Fake();grok_cli.send(w,'DEMO-GROK',BOT,digest(p.read_bytes()),c);c.finish()
            statuses=[{'agentId':BOT,'live':{'isRunning':True}}]
            c.entries=c.entries[-1:];result=grok_cli.collect(w,'DEMO-GROK',c,statuses=statuses,max_pages=2);self.assertEqual(result['phase'],'sent')
            c.finish();result=grok_cli.collect(w,'DEMO-GROK',c,statuses=statuses,max_pages=2);self.assertEqual(result['phase'],'started');self.assertEqual(active(json.loads(p.read_text())['tasks'][0])['artifacts'],[])
    def test_failed_settlement_never_imports_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            w=Path(tmp);p=w/'tasks.json';p.write_text('{"tasks":[]}');(w/'workflows.json').write_text('[]');spec=json.loads((Path(__file__).resolve().parents[1]/'examples/manual-execution/register.json').read_text());mutate(p,digest(p.read_bytes()),'register',spec);c=Fake();grok_cli.send(w,'DEMO-GROK',BOT,digest(p.read_bytes()),c);c.finish();c.outcome='error';r=grok_cli.collect(w,'DEMO-GROK',c);self.assertEqual(r['phase'],'blocked');self.assertEqual(r['artifact_count'],0)

class HTTPReplyTests(SyncTests):
    # Reuse the fixture, without rerunning inherited cases in this class.
    def test_authenticated_reply_roundtrip_without_refresh(self):
        import urllib.request,urllib.error
        from serve import Handler,ThreadingHTTPServer
        from render_dashboard import render
        self.start();self.finish();render(self.path,self.w/'workflows.json',self.w/'dashboard.html')
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);server.tasks_path=self.path;server.workflows_path=self.w/'workflows.json';server.dashboard_path=self.w/'dashboard.html';server.token='fixture';server.usage_allowlist=None
        server.worker=Worker(self.w,publish=lambda:render(self.path,self.w/'workflows.json',self.w/'dashboard.html'),clock=lambda:self.time)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();base='http://127.0.0.1:'+str(server.server_port)
        def post(body,token='fixture'):
            req=urllib.request.Request(base+'/reply',data=json.dumps(body).encode(),headers={'Origin':base,'X-Dashboard-Token':token,'Content-Type':'application/json'})
            with urllib.request.urlopen(req) as response:return json.load(response)
        try:
            with self.assertRaises(urllib.error.HTTPError) as error:post(self.body(),token='wrong')
            self.assertEqual(error.exception.code,403)
            body=self.body();self.assertEqual(post(body)['status'],'queued');self.assertEqual(post(body)['status'],'queued')
            with patch('sync_worker.claude_cli.Native',return_value=self.native):server.worker.tick()
            self.finish();self.time+=31;server.worker.tick()
            with urllib.request.urlopen(base+'/snapshot') as response:snap=json.load(response)
            t=snap['tasks'][0];self.assertEqual(t['main_status'],'review');self.assertEqual(t['reply_view']['replies'][0]['status'],'result_ready');self.assertEqual(len(t['execution_view']['artifact_history']),1)
            with urllib.request.urlopen(base+'/artifact?id=a&attempt=A1&index=0') as response:self.assertEqual(response.read(),b'Tiny verified answer')
            current=t['execution_view']['attempts'][-1]['id']
            with urllib.request.urlopen(base+'/artifact?id=a&attempt='+current+'&index=0') as response:self.assertEqual(response.read(),b'Tiny verified answer')
            with self.assertRaises(urllib.error.HTTPError):urllib.request.urlopen(base+'/artifact?id=a&attempt=nonexistent&index=0')
            self.assertEqual(self.native.calls,2)
            with self.assertRaises(urllib.error.HTTPError):post(dict(body,reply_id='new-id'))
        finally:server.shutdown();server.server_close();thread.join()
    def test_grok_batch_visits_more_than_twenty_targets(self):
        self.start();template=self.task();data={'tasks':[]}
        for i in range(25):
            t=copy.deepcopy(template);t['id']='g'+str(i);a=active(t);a.pop('claude');a.update(provider='grok_bot',phase='sent',direct={'bot':str(uuid.uuid4()),'message_id':str(uuid.uuid4())});data['tasks'].append(t)
        self.path.write_text(json.dumps(data));calls=[]
        class Batch:
            def rpc(self,method,body):
                calls.append((method,body));return {'statuses':[{'agentId':b,'live':{}} for b in body['agentIds']]}
        with patch('sync_worker.grok_cli.Client',return_value=Batch()),patch('sync_worker.grok_cli.collect',return_value={'result':'observed'}) as collect:
            self.worker().tick();self.assertEqual(collect.call_count,25)
        self.assertEqual(len(calls),2);self.assertEqual([len(c[1]['agentIds']) for c in calls],[20,5])

# unittest inheritance would duplicate the shared safety cases. Keep only these two added cases here.
for _name in [n for n in SyncTests.__dict__ if n.startswith('test_')]:
    setattr(HTTPReplyTests,_name,None)
