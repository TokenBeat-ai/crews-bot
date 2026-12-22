import unittest
from unittest.mock import patch
import test_usage_refresh_http as fixtures

class SkillsHTTP(unittest.TestCase):
    setUp=fixtures.UsageRefreshHTTPTests.setUp
    stop=fixtures.UsageRefreshHTTPTests.stop
    post=fixtures.UsageRefreshHTTPTests.post

    def test_origin_token_and_no_model_on_preparation(self):
        body={'action':'prepare','requirements':'Fictional campaign SOP; list unknowns'}
        path=self.fixture.ws/'tasks.json';before=path.read_bytes()
        self.assertEqual(self.post(body,route='/skills',valid=False)[0],403)
        with patch('master_chat.submit',side_effect=AssertionError('No model dispatch')):
            code,result=self.post(body,route='/skills')
            self.assertEqual(code,200,result)
            self.assertIn('workflow-authoring',result['prompt'])
            self.assertEqual(path.read_bytes(),before)
        self.assertEqual(self.post({'action':'save'},route='/skills')[0],409)

    def test_served_page_loads_restart_guard_with_implicit_head(self):
        import urllib.request
        url='http://127.0.0.1:'+str(self.server.server_port)+'/dashboard.html'
        with urllib.request.urlopen(url) as response: page=response.read().decode()
        self.assertIn("const original=window.fetch.bind(window)",page)
