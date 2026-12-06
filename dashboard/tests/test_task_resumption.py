import copy,json
from unittest.mock import patch
import test_delivery_command
from execution_records import now
from task_chats import key
from task_resumption import renewed,reconcile
import task_review

class ResumptionTests(test_delivery_command.DeliveryCommandTests):
    def setup_delivery(self):
        self.submit();t=self.saved()
        self.link=dict(provider='codex',host='local',kind='chat',id='22222222-2222-4222-8222-222222222222',evidence='Linked secondary Chat')
        t['chat_links']=[self.link];t['review_delivery']['activity_baseline']={key(self.link):'old-turn'}
        (self.w/'tasks.json').write_text(json.dumps({'tasks':[t]}));return t
    def observation(self,state='running',turn='new-turn'):
        return {key(self.link):dict(activity=state,turn_id=turn,event_at=now(),observed_at=now())}
    def test_resumed_then_idle_returns_to_review_preserving_delivery(self):
        before=self.setup_delivery();obs=self.observation();reconcile(self.w,obs)
        after=self.saved();self.assertEqual(after['status'],'running');self.assertEqual(after['review_delivery'],before['review_delivery'])
        reconcile(self.w,self.observation('idle'));idle=self.saved();self.assertEqual(idle['status'],'review');self.assertEqual(idle['review_delivery'],before['review_delivery'])
        reconcile(self.w,self.observation('idle'));self.assertEqual(self.saved(),idle)
        task_review.ready(self.w,idle)
    def test_short_turn_completed_between_polls_is_detected(self):
        self.setup_delivery();reconcile(self.w,self.observation('idle'));self.assertEqual(self.saved()['status'],'review')
    def test_submission_turn_ending_does_not_invalidate_new_delivery(self):
        t=self.setup_delivery();self.assertFalse(renewed(t,self.observation('idle','old-turn')))
    def test_redeposit_creates_new_version_and_idle_preserves_it(self):
        self.setup_delivery();reconcile(self.w,self.observation());obs=self.observation('idle')
        with patch('chat_activity.collect',return_value=obs):self.submit()
        before=self.saved();reconcile(self.w,obs);self.assertEqual(self.saved(),before);self.assertEqual(before['status'],'review')
    def test_completed_history_is_preserved_on_resume(self):
        t=self.setup_delivery();t.update(status='done',acceptance={'version':'accepted'},acceptance_history=[{'version':'accepted'}])
        (self.w/'tasks.json').write_text(json.dumps({'tasks':[t]}));reconcile(self.w,self.observation())
        after=self.saved();self.assertEqual(after['acceptance_history'],t['acceptance_history']);self.assertNotIn('acceptance',after)
