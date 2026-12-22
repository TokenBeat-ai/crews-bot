import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent_directory import inventory


class DirectoryTests(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.w=Path(directory.name)

    def test_allowlisted_account_summary(self):
        with patch('workspace_runtime.inspect',return_value=dict(account='private',account_label='private',model='gpt-test',plan='pro')):
            rows=inventory(self.w,'codex')
        self.assertNotIn('private',json.dumps(rows))
        self.assertEqual((rows[0]['model'],rows[0]['plan']),('gpt-test','ChatGPT Pro'))

    def test_claude_history_is_labeled(self):
        (self.w/'claude-usage.json').write_text('{"tasks":{"t":{"snapshot":{"models":["sample"]}}}}')
        with patch('shutil.which',return_value='claude'),patch('subprocess.run') as run:
            run.return_value.stdout='{"loggedIn":true,"email":"private"}'
            row=inventory(self.w,'claude')[0]
        self.assertEqual(row['status'],'Connected')
        self.assertEqual(row['source'],'Task history')
        self.assertEqual(row['model'],'sample')
        self.assertIsNone(row['plan'])
        self.assertNotIn('private',str(row))

    @patch.dict('os.environ',{'CREWS_GROK_AUTH_WORKSPACE':''})
    def test_one_grok_agent_without_bot_names(self):
        self.assertEqual(inventory(self.w,'grok')[0]['status'],'Not connected')
        (self.w/'.grok').mkdir()
        (self.w/'.grok/credentials.json').touch()
        with patch('grok_cli.Client') as client:
            client.return_value.bots.return_value=[dict(name='Test',agentId='private',description='private'),dict(name='Other',agentId='private2')]
            result=inventory(self.w,'grok')
            self.assertNotIn('private',str(result))
            self.assertEqual([(x['name'],x['status']) for x in result],[('Grok Bot','Connected')])
            client.return_value.bots.side_effect=OSError('private')
            self.assertEqual(inventory(self.w,'grok')[0]['status'],'Unknown')

    def test_no_local_only_inventory(self):
        for key in ('local','gemini','cursor','arbitrary'):
            with self.assertRaises(ValueError):
                inventory(self.w,key)

    def test_sign_out_and_check_failure_differ(self):
        with patch('shutil.which',return_value='claude'),patch('subprocess.run') as run:
            run.return_value.stdout='{"loggedIn":false}'
            self.assertEqual(inventory(self.w,'claude')[0]['status'],'Not connected')
            run.side_effect=OSError()
            self.assertEqual(inventory(self.w,'claude')[0]['status'],'Unknown')
