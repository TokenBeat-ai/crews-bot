import unittest,json
from unittest.mock import patch
import test_usage_refresh_http as fixtures
from execution_records import digest
from test_task_chats import link,B
class ChatHTTP(unittest.TestCase):
 setUp=fixtures.UsageRefreshHTTPTests.setUp
 stop=fixtures.UsageRefreshHTTPTests.stop
 post=fixtures.UsageRefreshHTTPTests.post
 def test_relationship_endpoint_auth_revision_and_no_collection(self):
  p=self.fixture.ws/'tasks.json';body=dict(target_task='TASK-A',operation='link',link=link(B),revision=digest(p.read_bytes()))
  self.assertEqual(self.post(body,route='/chat-link',valid=False)[0],403)
  with patch('serve.refresh_selected',side_effect=AssertionError('Link must not collect')),patch('sync_worker.continue_task',side_effect=AssertionError('Link must not dispatch')):
   self.assertEqual(self.post(body,route='/chat-link')[0],200)
   self.assertEqual(self.post(body,route='/chat-link')[0],409)
  d=json.loads(p.read_text());self.assertEqual(d['tasks'][0]['status'],'running');self.assertEqual(len(d['tasks'][0]['chat_links']),2)
  self.assertNotIn('execution',d['tasks'][0])
