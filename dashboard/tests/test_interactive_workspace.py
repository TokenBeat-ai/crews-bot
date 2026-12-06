import copy
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
import uuid
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import codex_cli
import interactive_state as live
from workspace_entry import status,submit
from execution_records import active,manifest_version
from sync_state import basis,submit as reply,state
from sync_worker import Worker
import task_review

def wait_for(predicate,seconds=8):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        result=predicate()
        if result:return result
        time.sleep(.04)
    raise AssertionError('Timed out waiting for local protocol event')

class InteractiveWorkspace(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.w=self.root/'board';self.w.mkdir();(self.w/'tasks.json').write_text('{"tasks":[]}');(self.w/'workflows.json').write_text('[]');self.ids=[]
    def tearDown(self):
        for tid in self.ids:
            try:
                s=self.saved(tid)
                if s['status'] not in live.TERMINAL and s['turn_id']:
                    self.control(tid,'cancel');wait_for(lambda:self.saved(tid)['status'] in live.TERMINAL,12)
            except (ValueError,AssertionError,OSError):pass
        self.tmp.cleanup()
    def start(self,message='A fictional text result'):
        route=status(self.w,mock=True)
        body=dict(request_id=str(uuid.uuid4()),title='Mock interactive task',message=message,acceptance='A clear fictional plan',identity=route['identity'],confirmed=True)
        with patch('workspace_runtime.inspect',side_effect=AssertionError('Mock must not inspect real credentials')):
            result=submit(self.w,body,mock=True)
        tid=result['task_id'];self.ids.append(tid);return tid,body
    def task(self,tid):return next(t for t in json.loads((self.w/'tasks.json').read_text())['tasks'] if t['id']==tid)
    def saved(self,tid):return live.load(live.locate(self.w,tid)[2])
    def waiting(self,tid,status):return wait_for(lambda:self.saved(tid) if self.saved(tid)['status']==status else None)
    def control(self,tid,action,approval_id=None,**overrides):
        s=self.saved(tid);body=dict(task_id=tid,attempt_id=s['attempt_id'],turn_id=s['turn_id'],control_id=str(uuid.uuid4()),action=action)
        if approval_id:body['approval_id']=approval_id
        body.update(overrides);return live.control(self.w,body)
    def settle(self,tid):
        s=wait_for(lambda:self.saved(tid) if self.saved(tid)['status'] in live.TERMINAL else None,12);codex_cli.collect(self.w,tid);return s
    def continue_with_reply(self,tid,text):
        a=active(self.task(tid));record=reply(self.w,dict(task_id=tid,reply_id=str(uuid.uuid4()),basis_revision=basis(a),text=text));Worker(self.w).drain();return record
    def test_stream_plan_reply_v2_and_accept_use_shared_registry(self):
        tid,body=self.start();s=self.waiting(tid,'running')
        partial=wait_for(lambda:self.saved(tid) if any(m['role']=='assistant' and m['text'] for m in self.saved(tid)['messages']) else None)
        self.assertEqual(partial['status'],'running');self.assertGreater(len([e for e in partial['events'] if e['type']=='delta']),0)
        done=self.settle(tid);self.assertEqual(done['status'],'completed');a=active(self.task(tid));sid=a['remote_session']['id'];v1=manifest_version(a)
        self.assertEqual(submit(self.w,body,mock=True)['result'],'already_reserved_no_resend')
        self.continue_with_reply(tid,'Revise this fictional plan');self.settle(tid)
        t=self.task(tid);self.assertEqual(len(t['execution']['attempts']),2);self.assertEqual(active(t)['remote_session']['id'],sid);self.assertNotEqual(manifest_version(active(t)),v1)
        task_review.action(self.w,dict(task_id=tid,basis=task_review.basis(t),action='submit',note='Whole task ready'))
        t=self.task(tid)
        task_review.action(self.w,dict(task_id=tid,basis=task_review.basis(t),action='accept',note='Mock content review'))
        self.assertEqual(self.task(tid)['status'],'done');self.assertIsNone(active(self.task(tid))['remote_session']['url'])
    def test_cancelled_reply_receipt_does_not_block_next_reply(self):
        tid,_=self.start();self.settle(tid);self.continue_with_reply(tid,'Revision [slow]');self.waiting(tid,'running');self.control(tid,'cancel');self.settle(tid)
        Worker(self.w).drain()
        with state(self.w) as saved:self.assertEqual(saved['replies'][0]['status'],'cancelled')
        self.continue_with_reply(tid,'Finish the text');self.settle(tid)
        self.assertEqual(len(self.task(tid)['execution']['attempts']),3)
    def test_command_approval_is_exact_once_and_can_be_denied(self):
        tid,_=self.start('[approval]');s=self.waiting(tid,'approval');aid=next(iter(s['approvals']));self.assertIn('printf',s['approvals'][aid]['preview']['command'])
        cid=str(uuid.uuid4());self.control(tid,'decline',aid,control_id=cid);self.control(tid,'decline',aid,control_id=cid)
        with self.assertRaises(ValueError):self.control(tid,'accept',aid,control_id=cid)
        done=self.settle(tid);self.assertIn('Denied',done['messages'][-1]['text']);self.assertEqual(len([e for e in done['events'] if e['type']=='approval_answered']),1)
    def test_file_and_permission_approvals(self):
        for marker,kind in [('[file]','file'),('[permissions]','permissions')]:
            tid,_=self.start(marker);s=self.waiting(tid,'approval');aid=next(iter(s['approvals']));a=s['approvals'][aid]
            self.assertEqual(a['kind'],kind);self.assertTrue(a['can_accept']);self.control(tid,'accept',aid);done=self.settle(tid);self.assertIn('Approved once',done['messages'][-1]['text'])
    def test_cancel_mid_stream_preserves_partial_and_resume_same_session(self):
        tid,_=self.start('[slow]');self.waiting(tid,'running');wait_for(lambda:any(m['role']=='assistant' for m in self.saved(tid)['messages']))
        sid=self.saved(tid)['thread_id'];self.control(tid,'cancel');done=self.settle(tid);self.assertEqual(done['status'],'cancelled');self.assertFalse(active(self.task(tid))['artifacts']);self.assertNotEqual(self.task(tid)['status'],'done')
        self.continue_with_reply(tid,'Continue after cancellation');self.settle(tid);self.assertEqual(active(self.task(tid))['remote_session']['id'],sid);self.assertEqual(len(self.task(tid)['execution']['attempts']),2)
    def test_cancel_during_approval_makes_old_approval_stale(self):
        tid,_=self.start('[approval]');s=self.waiting(tid,'approval');aid=next(iter(s['approvals']));self.control(tid,'cancel');self.settle(tid)
        with self.assertRaises(ValueError):self.control(tid,'accept',aid)
        self.assertEqual(self.saved(tid)['approvals'][aid]['state'],'superseded')
    def test_wrong_task_turn_and_attempt_controls_fail(self):
        one,_=self.start('[approval]');two,_=self.start('[approval]');a=self.waiting(one,'approval');b=self.waiting(two,'approval');aid=next(iter(a['approvals']))
        for tid,overrides in [(two,{}),(one,{'turn_id':b['turn_id']}),(one,{'attempt_id':b['attempt_id']})]:
            with self.assertRaises(ValueError):self.control(tid,'accept',aid,**overrides)
        self.assertEqual(self.saved(one)['status'],'approval');self.assertEqual(self.saved(two)['status'],'approval')
    def test_cancellation_ack_without_interrupted_is_not_success(self):
        tid,_=self.start('[no-cancel]');self.waiting(tid,'running');self.control(tid,'cancel');done=self.settle(tid)
        self.assertEqual(done['status'],'unknown');self.assertFalse(live.resumable(active(self.task(tid))));self.assertFalse(active(self.task(tid))['artifacts'])
    def test_missing_runtime_heartbeat_blocks_permission(self):
        tid,_=self.start('[approval]');s=self.waiting(tid,'approval');aid=next(iter(s['approvals']))
        with patch('interactive_state.time.time',return_value=time.time()+100):
            self.assertEqual(live.public(s)['status'],'disconnected')
            with self.assertRaises(ValueError):self.control(tid,'accept',aid)
    def test_failed_turn_cannot_be_accepted_or_resumed(self):
        tid,_=self.start('[fail]');done=self.settle(tid);self.assertEqual(done['status'],'failed');t=self.task(tid)
        with self.assertRaises(ValueError):task_review.action(self.w,dict(task_id=tid,basis=task_review.basis(t),action='accept'))
        with self.assertRaises(ValueError):self.continue_with_reply(tid,'retry')
    def test_observation_and_journal_replay_never_start_a_new_attempt(self):
        tid,_=self.start('[approval]');self.waiting(tid,'approval')
        with patch('interactive_codex.subprocess.Popen',side_effect=AssertionError('Observation must not spawn')):
            for _ in range(3):codex_cli.collect(self.w,tid);self.assertEqual(live.list_sessions(self.w)['sessions'][0]['status'],'approval')
        self.assertEqual(len(self.task(tid)['execution']['attempts']),1)

class ProtocolBoundaryTests(unittest.TestCase):
    def test_account_change_and_cross_thread_events_fail_closed(self):
        from app_server_session import Session
        from interactive_codex import mock_route
        s=Session({'subscription_route':mock_route()},Path('/unused'))
        s.thread='expected-thread';s.turn='expected-turn'
        with self.assertRaises(ValueError):s.handle({'method':'account/updated','params':{'authMode':'apikey'}})
        with self.assertRaises(ValueError):s.handle({'method':'item/agentMessage/delta','params':{'threadId':'wrong','turnId':'expected-turn','itemId':'a','delta':'wrong output'}})
    def test_permission_grants_are_turn_only_and_no_policy_amendment(self):
        from app_server_session import Session
        from interactive_codex import mock_route
        with tempfile.TemporaryDirectory() as directory:
            live.initial(directory,'t','a',True)
            s=Session({'subscription_route':mock_route()},directory);s.thread='thread';s.turn='turn'
            request={'id':'native','method':'item/permissions/requestApproval','params':{'threadId':'thread','turnId':'turn','itemId':'item','cwd':'/mock','permissions':{'network':{'enabled':True}}}}
            s.handle(request)
            with live.transaction(directory) as journal:
                aid=next(iter(journal['approvals']));journal['controls'].append(dict(id='c',action='accept',approval_id=aid,status='queued',turn_id='turn'))
            with patch.object(s,'send') as send:s.controls()
            send.assert_called_once_with({'id':'native','result':{'permissions':{'network':{'enabled':True}},'scope':'turn'}})
