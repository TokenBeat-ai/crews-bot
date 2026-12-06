import json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import task_review as r
class ManualCompletionTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.w=Path(self.tmp.name);self.t=dict(id='T',title='T',status='review',next='',evidence='',verified_at='')
  self.save()
 def tearDown(self):self.tmp.cleanup()
 def save(self):(self.w/'tasks.json').write_text(json.dumps({'tasks':[self.t]}))
 def test_no_artifacts_can_be_confirmed_and_stays_done(self):
  with patch('chat_activity.collect',return_value={}):r.accept(self.w,self.t,'User','Checked','human')
  self.save();shown=[dict(self.t)];r.decorate(shown,self.w)
  self.assertEqual(shown[0]['status'],'done');self.assertEqual(self.t['acceptance']['scope'],'task_confirmation');self.assertEqual(len(self.t['acceptance_history']),1)
 def test_missing_artifact_does_not_block_manual_but_blocks_agent(self):
  self.t['review_delivery']={'attempt':'A','phase':'review','artifacts':[{'path':'missing.txt','sha256':'x','size':1,'version':'A'}]}
  r.human_ready(self.w,self.t)
  with self.assertRaises((ValueError,OSError,KeyError)):r.ready(self.w,self.t)
 def test_running_rejected_even_from_old_page(self):
  with patch('chat_activity.running_links',return_value=[{}]):
   with self.assertRaisesRegex(ValueError,'Running'):r.accept(self.w,self.t,'User','Checked','human')
  self.assertNotIn('acceptance',self.t)
 def test_not_started_and_in_progress_rejected(self):
  for status in ['waiting','running']:
   self.t['status']=status
   with self.assertRaises(ValueError):r.human_ready(self.w,self.t)
 def test_view_enables_manual_without_delivery(self):
  shown=[dict(self.t)];r.decorate(shown,self.w);self.assertTrue(shown[0]['review_view']['human_ready']);self.assertFalse(shown[0]['review_view']['ready'])
