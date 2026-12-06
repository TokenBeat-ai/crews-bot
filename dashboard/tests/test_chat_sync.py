import unittest
import test_sync_worker as fixtures
from task_chats import key,validate
from execution_records import mutate,digest
from sync_state import submit,state
import json
class ChatReplySafety(unittest.TestCase):
 setUp=fixtures.SyncTests.setUp
 tearDown=fixtures.SyncTests.tearDown
 task=fixtures.SyncTests.task
 start=fixtures.SyncTests.start
 finish=fixtures.SyncTests.finish
 body=fixtures.SyncTests.body
 worker=fixtures.SyncTests.worker
 def test_primary_reference_switch_keeps_queued_execution_target(self):
  self.start();self.finish();submit(self.w,self.body())
  current=self.task()['execution']['attempts'][-1]['claude']['session_id']
  other='22222222-2222-2222-2222-222222222222'
  def change(**p):mutate(self.path,digest(self.path.read_bytes()),'relationships',dict(target_task='a',**p))
  l=dict(provider='claude_code',host='local',kind='chat',id=other,evidence='Fixture handoff',role='reference')
  change(operation='link',link=l);change(operation='primary',key=key(validate(l)))
  submit(self.w,self.body(rid='second'))
  change(operation='primary',key='claude_code|local|chat|'+current)
  calls=[];self.worker(dispatch=lambda *a:calls.append(a)).drain()
  self.assertTrue(calls)
  self.assertEqual(calls[0][1]['target'],'claude_code:'+current)
  with state(self.w) as s:self.assertEqual(s['replies'][0]['status'],'dispatched')
 def test_late_receipt_cannot_replace_relationship_pointer(self):
  from execution_records import active,import_receipt
  self.start();self.finish();t=self.task();a=active(t)
  t['primary_chat']='claude_code|local|chat|22222222-2222-2222-2222-222222222222'
  before=t['primary_chat'];r=import_receipt({'tasks':[t]},t,dict(task_id='a',attempt_id='OLD',dispatch_id='OLD',provider='claude_code',agent_id=a['agent_id'],event_id='old-event'),self.w)
  self.assertEqual(r['result'],'quarantined');self.assertEqual(t['primary_chat'],before);self.assertNotIn('accepted_at',a)

 def test_execution_binding_change_still_invalidates_queue(self):
  self.start();self.finish();submit(self.w,self.body())
  data=json.loads(self.path.read_text());data['tasks'][0]['execution']['attempts'][-1]['claude']['session_id']='33333333-3333-3333-3333-333333333333';self.path.write_text(json.dumps(data))
  calls=[];self.worker(dispatch=lambda *a:calls.append(a)).drain();self.assertFalse(calls)
  with state(self.w) as s:self.assertEqual(s['replies'][0]['status'],'stale')
