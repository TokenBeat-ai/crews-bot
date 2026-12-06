import copy,json,sqlite3,sys,tempfile,unittest,uuid,threading,urllib.request,urllib.error
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import task_review as rev
import desktop_observer as desk
import coordinator_review as coord
from render_dashboard import main_status,render
from serve import Handler,ThreadingHTTPServer

class FakeReviewer:
    def __init__(self,decision='pass'):self.calls=0;self.decision=decision
    def launch(self,*args):self.calls+=1
    def result(self,*args):return {'decision':self.decision,'note':'Checked all stated criteria against this delivery.'}

class ReviewFixture(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.w=Path(self.tmp.name)
        self.t={'id':'t1','title':'Deliver analysis','status':'running','next':'','verified_at':'','evidence':'','has_started':True}
        self.save(self.t)
    def tearDown(self):self.tmp.cleanup()
    def save(self,t): (self.w/'tasks.json').write_text(json.dumps({'tasks':[t]}))
    def task(self):return json.loads((self.w/'tasks.json').read_text())['tasks'][0]
    def act(self,action,**kw):return rev.action(self.w,dict(task_id='t1',basis=rev.basis(self.task()),action=action,**kw))
    def deliver(self):self.act('register',note='Actual delivery with a useful explanation.')
    def policy(self,human=False):self.act('policy',mode='coordinator',note='Contains a useful explanation.',human_required=human)
class ReviewTests(ReviewFixture):
    def test_human_accept_without_inference(self):
        self.deliver()
        with patch('codex_cli.Native.launch',side_effect=AssertionError('model call')):self.act('accept',note='I read the explanation and approve this version.')
        t=self.task();self.assertEqual(t['status'],'done');self.assertEqual(t['acceptance']['kind'],'human');self.assertTrue(t['verified_at'])
    def test_stale_accept_rejected(self):
        self.deliver();b=rev.basis(self.task());self.act('register',note='New delivery version')
        with self.assertRaises(ValueError):rev.action(self.w,dict(task_id='t1',basis=b,action='accept',note='old'))
    def test_changed_artifact_blocks_agent_but_user_can_confirm_task(self):
        self.deliver();m=self.task()['review_delivery']['artifacts'][0];(self.w/m['path']).write_text('tampered')
        with self.assertRaises(ValueError):rev.ready(self.w,self.task())
        self.act('accept',note='I confirm the Task despite unavailable file verification')
        self.assertEqual(self.task()['status'],'done')
    def test_manual_click_requires_no_note_but_empty_delivery_rejected(self):
        with self.assertRaises(ValueError):self.act('register',note=' ')
        self.deliver()
        self.act('accept',note='');self.assertEqual(self.task()['status'],'done')
    def test_model_review_once_and_accept(self):
        self.deliver();self.policy();fake=FakeReviewer();coord.tick(self.w,fake);coord.tick(self.w,fake);coord.tick(self.w,fake)
        self.assertEqual(fake.calls,1);self.assertEqual(self.task()['status'],'done');self.assertEqual(self.task()['acceptance']['kind'],'coordinator')
    def test_required_human_cannot_be_bypassed(self):
        self.deliver();self.policy(human=True);fake=FakeReviewer();coord.tick(self.w,fake);coord.tick(self.w,fake)
        self.assertEqual(self.task()['status'],'review');self.assertNotIn('acceptance',self.task());self.act('accept',note='Human approval after checking.');self.assertEqual(self.task()['status'],'done')
    def test_rejection_not_retried_or_dispatched(self):
        self.deliver();self.policy();fake=FakeReviewer('changes')
        for _ in range(5):coord.tick(self.w,fake)
        self.assertEqual(fake.calls,1);self.assertEqual(self.task()['status'],'review');self.assertIn('changes',self.task()['next'])
    def test_refresh_does_not_launch_review(self):
        self.deliver();self.policy();fake=FakeReviewer();coord.tick(self.w,fake,dispatch=False)
        self.assertEqual(fake.calls,0);self.assertFalse(self.task().get('review_requests'))
    def test_explicit_review_deduplicated(self):
        self.deliver();self.policy();self.act('request_review');self.act('request_review');self.assertEqual(len(self.task()['review_requests']),1)
    def test_old_review_cannot_accept_new_delivery(self):
        self.deliver();self.policy();fake=FakeReviewer();coord.tick(self.w,fake);self.act('register',note='New result');coord.tick(self.w,fake)
        self.assertNotEqual(self.task()['status'],'done');self.assertEqual(self.task()['review_requests'][0]['status'],'stale')
    def test_criteria_change_invalidates_acceptance(self):
        self.deliver();self.act('accept',note='approved');self.act('policy',mode='human',note='Additional requirement',human_required=True)
        self.assertEqual(self.task()['status'],'review');self.assertNotIn('acceptance',self.task())
    def test_changes_are_not_permission_or_execution(self):
        self.deliver();self.act('changes',note='Add a concrete example');self.assertEqual(self.task()['status'],'review');self.assertNotIn('execution',self.task())
    def test_bad_file_path_rejected(self):
        import base64
        with self.assertRaises(ValueError):self.act('register',content_base64=base64.b64encode(b'output').decode(),name='../secret.txt')
    def test_exception_stage_not_review(self):
        for status in ['unknown','blocked','cancelled']:
            self.assertEqual(main_status({'status':status,'has_started':True}),'running');self.assertEqual(main_status({'status':status,'has_started':False}),'not_started')

class DirectReviewTests(ReviewFixture):
    def test_one_off_instructions_without_policy_complete_on_pass(self):
        self.deliver();self.act('request_review',note='Check that the explanation is useful.')
        r=self.task()['review_requests'][0];self.assertEqual(r['criteria'],'Check that the explanation is useful.');self.assertNotIn('review_policy',self.task())
        fake=FakeReviewer();coord.tick(self.w,fake);coord.tick(self.w,fake);self.assertEqual(self.task()['status'],'done')
    def test_instructions_add_to_saved_criteria_without_changing_policy(self):
        self.deliver();self.policy(human=True);old=copy.deepcopy(self.task()['review_policy']);self.act('request_review',note='Also check readability.')
        r=self.task()['review_requests'][0];self.assertIn('Contains a useful explanation.',r['criteria']);self.assertIn('Also check readability.',r['criteria']);self.assertEqual(old,self.task()['review_policy'])
        fake=FakeReviewer();coord.tick(self.w,fake);coord.tick(self.w,fake);self.assertEqual(fake.calls,1);self.assertEqual(self.task()['status'],'review')
    def test_empty_request_without_criteria_rejected(self):
        self.deliver()
        with self.assertRaises(ValueError):self.act('request_review',note=' ')
    def test_duplicate_prompt_and_concurrent_new_prompt(self):
        self.deliver();self.act('request_review',note='Check clarity.');self.act('request_review',note='Check clarity.');self.assertEqual(len(self.task()['review_requests']),1)
        with self.assertRaises(ValueError):self.act('request_review',note='Check something different.')
    def test_custom_request_invalidated_when_saved_criteria_change(self):
        self.deliver();self.act('request_review',note='Check clarity.');fake=FakeReviewer();coord.tick(self.w,fake)
        self.act('policy',mode='human',note='New mandatory standard',human_required=True);coord.tick(self.w,fake)
        self.assertEqual(self.task()['review_requests'][0]['status'],'stale');self.assertNotEqual(self.task()['status'],'done')
    def test_exact_instructions_reach_native_review_prompt(self):
        from types import SimpleNamespace
        self.deliver();self.act('request_review',note='Check these exact three requirements.')
        t=self.task();r=t['review_requests'][0]
        with patch('coordinator_review.subprocess.run',return_value=SimpleNamespace(returncode=0,stdout='codex-cli 0.173.0-alpha.4.1')),patch('coordinator_review.codex_cli.Native.launch') as launch:
            coord.Reviewer().launch(self.w,t,r)
        self.assertIn('Check these exact three requirements.',launch.call_args.args[1])

class DesktopTests(ReviewFixture):
    def setUp(self):
        super().setUp();self.home=self.w/'codex';self.home.mkdir();(self.home/'sessions').mkdir();self.sid=str(uuid.uuid4());self.turn=str(uuid.uuid4());self.log=self.home/'sessions/log.jsonl'
        db=sqlite3.connect(self.home/'state_5.sqlite');db.execute('create table threads(id text,rollout_path text)');db.execute('insert into threads values (?,?)',(self.sid,str(self.log)));db.commit();db.close()
        self.t.update(execution_provider='codex',thread_id=self.sid,host_id='local');self.save(self.t);self.events=[{'type':'session_meta','payload':{'id':self.sid}}];self.event('task_started',self.turn)
    def event(self,typ,turn,**kw):
        self.events.append({'type':'event_msg','payload':{'type':typ,'turn_id':turn,**kw}});self.log.write_text(''.join(json.dumps(x)+'\n' for x in self.events))
    def collect(self):return desk.collect(self.w,'t1',self.home)
    def test_desktop_running_then_delivery_without_model(self):
        with patch('subprocess.Popen',side_effect=AssertionError('dispatch')):
            self.collect();self.assertEqual(self.task()['status'],'running');self.event('task_complete',self.turn,last_agent_message='Final useful result.');self.collect()
        self.assertEqual(self.task()['status'],'running');self.assertEqual(len(self.task()['collected_delivery']['artifacts']),1)
        self.act('submit',note='Whole task delivered');self.assertEqual(self.task()['status'],'review')
    def test_idle_without_final_or_missing_output_not_review(self):
        self.event('task_complete',self.turn);self.collect();self.assertNotEqual(self.task()['status'],'review')
        t=self.task();t['artifact']=str(self.w/'missing.md');self.save(t);self.event('task_complete',self.turn,last_agent_message='Done');self.collect();self.assertNotEqual(self.task()['status'],'review')
    def test_wrong_turn_completion_ignored(self):
        self.event('task_complete',str(uuid.uuid4()),last_agent_message='Other result');self.collect();self.assertEqual(self.task()['status'],'running')
    def test_repeated_observation_preserves_acceptance(self):
        self.event('task_complete',self.turn,last_agent_message='Final result');self.collect();self.act('submit',note='Whole task delivered');self.act('accept',note='Reviewed');self.collect();self.assertEqual(self.task()['status'],'done')
    def test_new_turn_preserves_acceptance_until_explicit_start(self):
        self.event('task_complete',self.turn,last_agent_message='Final result');self.collect();self.act('submit',note='Whole task delivered');self.act('accept',note='Reviewed');self.event('task_started',str(uuid.uuid4()));self.collect();self.assertEqual(self.task()['status'],'done');self.assertIn('acceptance',self.task())
        self.act('start',note='Authorized revision');self.assertEqual(self.task()['status'],'running');self.assertNotIn('acceptance',self.task())
    def test_changed_collected_file_preserves_submitted_version(self):
        artifact=self.w/'plan.md';artifact.write_text('Version one');t=self.task();t['artifact']=str(artifact);self.save(t)
        self.event('task_complete',self.turn,last_agent_message='Read the plan');self.collect();self.act('submit',note='Whole task delivered');self.act('accept',note='Reviewed v1');old=rev.version(self.task())
        artifact.write_text('Version two');self.collect();self.assertEqual(self.task()['status'],'done');self.assertEqual(old,rev.version(self.task()));self.assertIn('acceptance',self.task())
        self.act('start',note='Revise output');self.act('submit',note='Updated whole task');self.assertEqual(self.task()['status'],'review');self.assertNotEqual(old,rev.version(self.task()))
    def test_identity_mismatch_cannot_collect(self):
        self.events[0]['payload']['id']=str(uuid.uuid4());self.event('task_complete',self.turn,last_agent_message='Wrong');self.collect();self.assertNotIn('review_delivery',self.task());self.assertIn('error',self.task()['desktop_observation'])
    def test_unbound_task_not_discovered(self):
        t=self.task();t.pop('thread_id');self.save(t);self.assertEqual(self.collect()['result'],'unsupported')
    def test_manual_fallback_when_native_unknown(self):
        t=self.task();t['desktop_observation']={'activity':'unknown'};self.save(t);self.deliver();self.act('accept',note='I verified this delivery manually.');self.assertEqual(self.task()['status'],'done')

class ReviewHTTPTests(ReviewFixture):
    def test_http_auth_stale_and_human_roundtrip(self):
        self.deliver();wf=self.w/'workflows.json';wf.write_text('[]');page=self.w/'dashboard.html';render(self.w/'tasks.json',wf,page)
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);server.token='test';server.tasks_path=self.w/'tasks.json';server.workflows_path=wf;server.dashboard_path=page;server.worker=None
        th=threading.Thread(target=server.serve_forever,daemon=True);th.start();url='http://127.0.0.1:'+str(server.server_port)
        body={'task_id':'t1','basis':rev.basis(self.task()),'action':'accept','note':'Verified through the page'}
        try:
            req=urllib.request.Request(url+'/review',data=json.dumps(body).encode(),headers={'Origin':url,'X-Dashboard-Token':'wrong'})
            with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(req)
            self.assertEqual(e.exception.code,403)
            req.add_header('X-Dashboard-Token','test');self.assertEqual(urllib.request.urlopen(req).status,200);self.assertEqual(self.task()['status'],'done')
            with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(req)
            self.assertEqual(e.exception.code,409)
        finally:server.shutdown();server.server_close();th.join()
