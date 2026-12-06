import json, unittest
from test_review_desktop import ReviewFixture
from test_task_chats import proved, A, B
from task_chats import change, view

class ChatReviewIntegration(ReviewFixture):
 def test_switch_keeps_delivery_and_acceptance_version_checks(self):
  t=self.task();t['chat_links']=[proved(A),proved(B)];self.save(t);self.deliver()
  before=self.task();delivery=before['review_delivery']
  data={'tasks':[before]};change(data,dict(target_task='t1',operation='primary',key='codex|local|chat|'+B));self.save(before)
  self.assertEqual(self.task()['review_delivery'],delivery)
  self.assertEqual(view(self.task())['confirmed_count'],2)
  self.act('accept',note='Synthetic integration check only')
  t=self.task();self.assertEqual(t['status'],'done');self.assertEqual(t['primary_chat'],'codex|local|chat|'+B);self.assertEqual(t['review_delivery'],dict(delivery,phase='accepted'))
  self.act('start',note='Authorized revision')
  self.act('register',note='Second synthetic version')
  self.assertNotEqual(self.task()['status'],'done');self.assertEqual(view(self.task())['confirmed_count'],2)
