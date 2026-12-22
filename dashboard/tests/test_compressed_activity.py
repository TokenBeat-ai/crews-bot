import json,sqlite3,subprocess,shutil,tempfile,unittest,uuid,sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from chat_activity import desktop_activity,collect
from desktop_observer import read_session
from execution_records import now
from task_resumption import reconcile,activity_note
from task_chats import key

class CompressedActivityTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.home=Path(self.tmp.name);self.sid=str(uuid.uuid4());self.turn=str(uuid.uuid4())
  (self.home/'sessions').mkdir();self.path=self.home/'sessions'/'registered.jsonl'
  with sqlite3.connect(self.home/'state_5.sqlite') as db:
   db.execute('create table threads(id text, rollout_path text)');db.execute('insert into threads values(?,?)',(self.sid,str(self.path)))
  db.close()
  self.rows=[dict(type='session_meta',payload={'id':self.sid})];self.event('task_started')
 def tearDown(self):self.tmp.cleanup()
 def event(self,kind,turn=None):
  self.rows.append(dict(type='event_msg',timestamp=now(),payload={'type':kind,'turn_id':turn or self.turn,'last_agent_message':'ok'}));self.path.write_text(''.join(json.dumps(x)+'\n' for x in self.rows))
 def compress(self):
  if not shutil.which('zstd'):self.skipTest('zstd not installed')
  subprocess.run(['zstd','-q','-f',str(self.path)],check=True);self.path.unlink()
 def test_compressed_complete_and_aborted(self):
  for terminal in ['task_complete','turn_aborted']:
   with self.subTest(terminal=terminal):
    self.event(terminal);self.compress();self.assertEqual(desktop_activity(self.sid,self.home)['activity'],'idle')
    self.assertIn(read_session(self.sid,self.home)['activity'],['idle','stopped'])
 def test_new_live_file_preferred_over_compressed_history(self):
  self.event('task_complete');self.compress();self.turn=str(uuid.uuid4());self.event('task_started')
  self.assertEqual(desktop_activity(self.sid,self.home)['activity'],'running')
 def test_wrong_turn_end_does_not_end_running(self):
  self.event('task_complete',str(uuid.uuid4()));self.compress();self.assertEqual(desktop_activity(self.sid,self.home)['activity'],'running')
 def test_identity_mismatch_and_corruption_are_unknown(self):
  self.rows[0]['payload']['id']=str(uuid.uuid4());self.event('task_complete');self.compress()
  with self.assertRaises(ValueError):desktop_activity(self.sid,self.home)
  Path(str(self.path)+'.zst').write_bytes(b'bad compressed file')
  with self.assertRaises(ValueError):desktop_activity(self.sid,self.home)
 def test_missing_decoder_is_not_idle(self):
  self.event('task_complete');self.compress()
  with patch('desktop_log.shutil.which',return_value=None),self.assertRaises(ValueError):desktop_activity(self.sid,self.home)
 def test_missing_log_and_unknown_do_not_keep_running_claim(self):
  self.path.unlink();link=dict(provider='codex',host='local',kind='chat',id=self.sid,evidence='registered',status='running')
  task=dict(id='T',title='T',status='running',next='A linked Chat is Running.',verified_at='',evidence='',chat_links=[link])
  (self.home/'tasks.json').write_text(json.dumps({'tasks':[task]}));obs=collect(self.home,self.home)
  self.assertEqual(obs[key(link)]['activity'],'unknown');reconcile(self.home,obs)
  saved=json.loads((self.home/'tasks.json').read_text())['tasks'][0]
  self.assertEqual(saved['status'],'running');self.assertIn('cannot be confirmed',saved['next']);self.assertNotIn('is Running',saved['next'])
 def test_old_relationship_status_does_not_override_idle(self):
  self.event('task_complete');self.compress();link=dict(provider='codex',host='local',kind='chat',id=self.sid,status='running',evidence='registered')
  task=dict(id='T',title='T',status='running',next='A linked Chat is Running.',has_started=True,verified_at='',evidence='',chat_links=[link])
  (self.home/'tasks.json').write_text(json.dumps({'tasks':[task]}));obs=collect(self.home,self.home);reconcile(self.home,obs)
  self.assertEqual(json.loads((self.home/'tasks.json').read_text())['tasks'][0]['status'],'review')

 def test_manual_execution_registration_does_not_mask_desktop(self):
  link=dict(provider='codex',host='local',kind='chat',id=self.sid,evidence='registered')
  task=dict(id='T',title='T',status='running',next='',verified_at='',evidence='',chat_links=[link],execution={'attempts':[dict(id='A1',provider='codex',phase='prepared',remote_session={'id':self.sid},observation=None)]})
  (self.home/'tasks.json').write_text(json.dumps({'tasks':[task]}))
  self.assertEqual(collect(self.home,self.home)[key(link)]['activity'],'running')
  self.event('task_complete')
  self.assertEqual(collect(self.home,self.home)[key(link)]['activity'],'idle')
  task['execution']['attempts'][0]['phase']='started'
  (self.home/'tasks.json').write_text(json.dumps({'tasks':[task]}))
  self.assertEqual(collect(self.home,self.home)[key(link)]['activity'],'idle')
  self.path.unlink()
  self.assertEqual(collect(self.home,self.home)[key(link)]['activity'],'unknown')
 def test_actual_cli_binding_preserves_adapter_observation(self):
  self.event('task_complete')
  link=dict(provider='codex',host='local',kind='chat',id=self.sid,evidence='registered')
  attempt=dict(id='A1',provider='codex',phase='started',codex={'transport':'app-server'},remote_session={'id':self.sid},observation={'observed_at':now()})
  (self.home/'tasks.json').write_text(json.dumps({'tasks':[dict(id='T',chat_links=[link],execution={'attempts':[attempt]})]}))
  self.assertEqual(collect(self.home,self.home)[key(link)]['activity'],'running')

class SyncRecoveryTests(unittest.TestCase):
 def test_successful_tick_clears_saved_global_error(self):
  from sync_worker import Worker
  with tempfile.TemporaryDirectory() as d:
   w=Path(d);(w/'tasks.json').write_text(json.dumps({'tasks':[]}));(w/'.dashboard-sync.json').write_text(json.dumps({'replies':[],'observations':{},'error':'old failure'}))
   worker=Worker(w,publish=lambda:None)
   with patch('coordinator_review.tick'):
    worker.tick(dispatch=False)
   self.assertNotIn('error',json.loads((w/'.dashboard-sync.json').read_text()))
