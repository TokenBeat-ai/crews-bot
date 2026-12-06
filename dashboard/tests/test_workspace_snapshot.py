import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import tempfile
import unittest
from unittest.mock import patch
from workspace_snapshot import require_local
from sync_worker import Worker,continue_task
from sync_state import submit

class SnapshotIsolation(unittest.TestCase):
 def test_imported_tasks_never_dispatch_or_observe(self):
  with tempfile.TemporaryDirectory() as tmp:
   w=Path(tmp);(w/'tasks.json').write_text(json.dumps({'tasks':[{'id':'original','execution':{'invalid':'must never inspect'}}]}))
   (w/'.source-snapshot.json').write_text('{"task_ids":["original"]}')
   (w/'.workspace-runtime.json').write_text('{"runtime":"codex"}')
   for fn in (lambda:require_local(w,'original'),lambda:submit(w,{'task_id':'original'}),lambda:continue_task(w,{'task_id':'original'})):
    with self.assertRaisesRegex(ValueError,'copied'):fn()
   with patch('chat_activity.collect'),patch('coordinator_review.tick',side_effect=AssertionError('No implicit reviewer')),patch.object(Worker,'observe',side_effect=AssertionError('Do not observe copied native work')):
    Worker(w,publish=lambda:None).tick()
   self.assertEqual(json.loads((w/'tasks.json').read_text())['tasks'][0]['id'],'original')
