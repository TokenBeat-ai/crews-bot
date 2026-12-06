import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import deliver_task
import task_review

class DeliveryCommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.w=Path(self.tmp.name)
        self.task={'id':'T','title':'Fixture','status':'running','next':'Work','evidence':'Fixture','verified_at':''}
        (self.w/'tasks.json').write_text(json.dumps({'tasks':[self.task]}));(self.w/'workflows.json').write_text('[]')
        self.result=self.w/'report.md';self.result.write_text('Actual report, limits and evidence')
    def tearDown(self):self.tmp.cleanup()
    def saved(self):return json.loads((self.w/'tasks.json').read_text())['tasks'][0]
    def submit(self):return deliver_task.deliver(self.w,'T',[self.result],'Current scope delivered; user acceptance pending')
    def test_submit_repairs_bare_review_and_exposes_accept_without_accepting(self):
        self.task['status']='review';(self.w/'tasks.json').write_text(json.dumps({'tasks':[self.task]}))
        result=self.submit();self.assertTrue(result['ready_for_human_acceptance']);self.assertFalse(result['accepted'])
        t=self.saved();self.assertEqual(t['status'],'review');self.assertFalse(t.get('acceptance'));task_review.ready(self.w,t)
        self.assertIn('report.md',(self.w/'dashboard.html').read_text());self.assertEqual(len(t['review_delivery']['artifacts']),1)
    def test_retry_after_publish_failure_is_idempotent(self):
        with patch('deliver_task.publish',side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError):self.submit()
        original=self.saved();self.submit();after=self.saved()
        self.assertEqual(original,after);self.assertEqual(len(after['task_events']),1)
    def test_invalid_file_does_not_leave_review_status(self):
        bad=self.w/'unsafe.exe';bad.write_text('not a supported artifact');before=(self.w/'tasks.json').read_bytes()
        with self.assertRaises(ValueError):deliver_task.deliver(self.w,'T',[self.result,bad],'Ready')
        self.assertEqual(before,(self.w/'tasks.json').read_bytes())
    def test_changed_file_is_new_version_and_old_acceptance_cannot_apply(self):
        self.submit();before=task_review.basis(self.saved());self.result.write_text('New delivery');self.submit()
        with self.assertRaises(ValueError):task_review.action(self.w,dict(task_id='T',basis=before,action='accept',note='old'))
        self.assertEqual(self.saved()['status'],'review');self.assertEqual(len(self.saved()['delivery_history']),1)
    def test_duplicate_filenames_rejected_and_no_model_calls(self):
        sub=self.w/'other';sub.mkdir();second=sub/'report.md';second.write_text('other')
        with self.assertRaises(ValueError):deliver_task.deliver(self.w,'T',[self.result,second],'Ready')
        with patch('subprocess.Popen',side_effect=AssertionError('No model')):self.submit()
