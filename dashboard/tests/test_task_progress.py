import copy,json,sqlite3,tempfile,unittest,uuid,sys
from pathlib import Path
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_review_desktop import ReviewFixture,FakeReviewer
import task_review as rev
import coordinator_review as coord
import chat_activity as ca
from task_chats import view,change,key
from execution_records import digest,canonical
from test_task_chats import proved,A,B,row
from chat_usage import reconcile

class ProgressTests(ReviewFixture):
    def test_single_and_multi_chat_explicit_lifecycle_and_usage(self):
        for count in (1,2):
            t=copy.deepcopy(self.t);t.update(status='waiting',has_started=False,chat_links=[proved(A),proved(B)][:count]);self.save(t)
            usage={'chats':{A:row(100,['t1']),B:row(50,['t1'])}}
            before=reconcile([t],usage,{'tasks':{}})
            self.act('start',note='Authorized implementation')
            self.assertEqual(self.task()['status'],'running')
            self.deliver();self.assertEqual(self.task()['status'],'review')
            data={'tasks':[self.task()]};change(data,dict(target_task='t1',operation='primary',key=key(data['tasks'][0]['chat_links'][-1])));self.save(data['tasks'][0])
            self.assertEqual(reconcile([self.task()],usage,{'tasks':{}}),before)
            self.act('accept',note='Checked the whole task');self.assertEqual(self.task()['status'],'done')
            approval=copy.deepcopy(self.task()['acceptance'])
            self.act('start',note='User requested revision');self.assertNotIn('acceptance',self.task());self.assertIn(approval,self.task()['acceptance_history']);self.assertTrue(self.task()['delivery_history'])
    def test_old_agent_review_cannot_accept_resubmitted_same_bytes(self):
        self.deliver();self.policy();fake=FakeReviewer();coord.tick(self.w,fake)
        old=rev.version(self.task());self.act('start',note='Revise task');self.deliver()
        self.assertNotEqual(rev.version(self.task()),old);coord.tick(self.w,fake)
        self.assertEqual(self.task()['status'],'review');self.assertEqual(self.task()['review_requests'][0]['status'],'stale')
    def test_legacy_version_unchanged(self):
        t=self.task();t['review_delivery']={'attempt':'legacy','artifacts':[],'phase':'review'}
        self.assertEqual(rev.version(t),digest(canonical({'attempt':'legacy','artifacts':[]})))
    def test_no_implicit_completion_or_submit_without_evidence(self):
        for action in ('accept','submit'):
            with self.assertRaises(ValueError):self.act(action,note='No result exists')
        self.assertEqual(self.task()['status'],'running')

class ActivityTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.home=self.root/'home';self.home.mkdir();(self.home/'sessions').mkdir()
        self.sid=str(uuid.uuid4());self.turn=str(uuid.uuid4());self.path=self.home/'sessions'/'test.jsonl'
        with sqlite3.connect(self.home/'state_5.sqlite') as db:db.execute('create table threads(id text,rollout_path text)');db.execute('insert into threads values (?,?)',(self.sid,str(self.path)))
        db.close();self.events=[{'type':'session_meta','payload':{'id':self.sid}}]
        self.event('task_started')
    def tearDown(self):self.tmp.cleanup()
    def event(self,typ,turn=None,stamp=None):
        self.events.append({'type':'event_msg','timestamp':stamp or datetime.now(timezone.utc).isoformat(),'payload':{'type':typ,'turn_id':turn or self.turn}});self.path.write_text(''.join(json.dumps(x)+'\n' for x in self.events))
    def test_exact_turn_running_idle_and_wrong_turn(self):
        self.assertEqual(ca.desktop_activity(self.sid,self.home)['activity'],'running')
        self.event('task_complete',str(uuid.uuid4()));self.assertEqual(ca.desktop_activity(self.sid,self.home)['activity'],'running')
        self.event('task_complete');self.assertEqual(ca.desktop_activity(self.sid,self.home)['activity'],'idle')
        self.event('task_started',stamp=(datetime.now(timezone.utc)-timedelta(days=2)).isoformat());self.assertEqual(ca.desktop_activity(self.sid,self.home)['activity'],'unknown')
    def test_long_turn_running_completed_aborted_and_restart(self):
        # The start lies beyond both the former 4 MB tail and a 32 MB log cap.
        self.events.extend([{'type':'response_item','payload':{'text':'x'*1024}} for _ in range(33000)])
        self.event('task_complete',str(uuid.uuid4()))
        self.assertGreater(self.path.stat().st_size,32*1024*1024)
        self.assertEqual(ca.desktop_activity(self.sid,self.home)['activity'],'running')
        self.event('task_complete')
        self.assertEqual(ca.desktop_activity(self.sid,self.home)['activity'],'idle')
        self.turn=str(uuid.uuid4());self.event('task_started')
        self.assertEqual(ca.desktop_activity(self.sid,self.home)['activity'],'running')
        with self.path.open('ab') as f:f.write(b'{"type":"event_msg"')
        self.assertEqual(ca.desktop_activity(self.sid,self.home)['activity'],'running')
        self.event('turn_aborted')
        self.assertEqual(ca.desktop_activity(self.sid,self.home)['activity'],'idle')
    def test_cache_preserves_every_task_stage_and_missing_unknown(self):
        tasks=[]
        for i,status in enumerate(('waiting','running','review','done')):
            tasks.append(dict(id=str(i),title='Fixture',status=status,chat_links=[proved(self.sid),proved(B)],next='',evidence='',verified_at=''))
        path=self.root/'tasks.json';path.write_text(json.dumps({'tasks':tasks}));before=path.read_bytes()
        with patch('subprocess.Popen',side_effect=AssertionError('No dispatch')):result=ca.collect(self.root,self.home)
        self.assertEqual(before,path.read_bytes());self.assertEqual(result[key(proved(self.sid))]['activity'],'running');self.assertEqual(result[key(proved(B))]['activity'],'unknown')
        for t in tasks:self.assertEqual(view(t,result)['links'][0]['activity'],'running')
        self.event('task_complete');ca.collect(self.root,self.home);self.assertEqual(before,path.read_bytes());self.assertEqual(ca.load(self.root)[key(proved(self.sid))]['activity'],'idle')
        cache=json.loads((self.root/'.chat-activity.json').read_text());cache['observed_at']=(datetime.now(timezone.utc)-timedelta(minutes=3)).isoformat();(self.root/'.chat-activity.json').write_text(json.dumps(cache));self.assertEqual(ca.load(self.root),{})
    def test_identity_mismatch_and_aborted_turn(self):
        self.event('turn_aborted');self.assertEqual(ca.desktop_activity(self.sid,self.home)['activity'],'idle')
        self.events[0]['payload']['id']=B;self.event('task_complete')
        with self.assertRaises(ValueError):ca.desktop_activity(self.sid,self.home)

class HistoryHTTPTests(ReviewFixture):
    def test_previous_submission_download_after_start(self):
        import threading,urllib.request
        from serve import Handler,ThreadingHTTPServer
        from render_dashboard import render
        self.deliver();old=self.task()['review_delivery'];self.act('start',note='Authorized revision')
        wf=self.w/'workflows.json';wf.write_text('[]');page=self.w/'dashboard.html';render(self.w/'tasks.json',wf,page)
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);server.token='test';server.tasks_path=self.w/'tasks.json';server.workflows_path=wf;server.dashboard_path=page;server.worker=None
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            url='http://127.0.0.1:'+str(server.server_port)+'/artifact?delivery=submitted&id=t1&attempt='+old['attempt']+'&index=0'
            with urllib.request.urlopen(url) as response:self.assertIn(b'Actual delivery',response.read())
        finally:server.shutdown();server.server_close();thread.join()

class NativeSubmissionTests(unittest.TestCase):
    def test_native_output_needs_explicit_submission_and_survives_observation(self):
        import test_execution_records as fixture
        from execution_records import active,project
        f=fixture.ExecutionTests('test_lifecycle');f.setUp();self.addCleanup(f.tearDown)
        def act(operation,**kw):return rev.action(f.root,dict(task_id='GROK',basis=rev.basis(f.task()),action=operation,**kw))
        act('start',note='Authorized work');f.complete();self.assertEqual(f.task()['status'],'running')
        with self.assertRaises(ValueError):act('accept',note='No whole-task submission yet')
        act('submit',note='Entire requested task delivered');self.assertEqual(f.task()['status'],'review')
        act('accept',note='Verified result');self.assertEqual(f.task()['status'],'done')
        t=f.task();approval=copy.deepcopy(t['acceptance']);v=rev.version(t)
        for phase in ('started','reported_complete','unknown'):
            active(t)['phase']=phase;project(t);self.assertEqual(t['status'],'done');self.assertEqual(t['acceptance'],approval);self.assertEqual(rev.version(t),v)
        act('start',note='Revision requested');act('register',note='Whole-task summary from several chats');act('accept',note='Verified combined summary')
        self.assertEqual(f.task()['status'],'done');self.assertEqual(rev.delivery(f.task())['source'],'explicit task submission')
