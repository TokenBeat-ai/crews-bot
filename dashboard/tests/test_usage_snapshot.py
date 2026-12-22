import sys,unittest,tempfile,json,sqlite3,os,fcntl
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import usage_snapshot as u
from render_dashboard import render
C='11111111-1111-1111-1111-111111111111'; V='0.171.0-alpha.13.2'
class SnapshotTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name).resolve();self.host=self.root/'host';self.host.mkdir();self.ws=self.root/'ws';self.ws.mkdir();self.log=self.host/'source.jsonl';self.db=self.host/'state.sqlite';self.config=self.root/'allow.json'
  with sqlite3.connect(self.db) as db:db.execute('create table threads(id, rollout_path, cli_version)');db.execute('insert into threads values(?,?,?)',(C,str(self.log),V))
  self.tasks={'tasks':[{'id':'TASK-A','thread_id':C,'execution_provider':'codex','title':'<img src=x onerror=alert(1)>','status':'running','next':'test','verified_at':'2026-11-30T00:00:00Z','evidence':'fixture'},{'id':'TASK-B','thread_id':C,'execution_provider':'codex','title':'shared','status':'done','next':'test','verified_at':'2026-11-30T00:00:00Z','evidence':'fixture'}]}
  (self.ws/'tasks.json').write_text(json.dumps(self.tasks));(self.ws/'workflows.json').write_text('[]')
  self.config.write_text(json.dumps({'workspace_id':u.workspace_id(self.ws),'source_root':str(self.host),'database':str(self.db),'chats':{C:{'task_ids':['TASK-A','TASK-B'],'source_path':str(self.log)}}}));self.source(100)
 def source(self,total,cache=80,ts='2026-11-30T00:00:00Z',tail=''):
  inp=total-20 if total>=20 else total
  obj={'input_tokens':inp,'cached_input_tokens':min(cache,inp) if cache is not None else None,'output_tokens':total-inp,'total_tokens':total,'reasoning_output_tokens':0}
  rows=[{'type':'session_meta','payload':{'id':C,'cli_version':V,'private':'SECRET_SENTINEL'}},{'type':'message','payload':{'text':'SECRET_SENTINEL'}},{'timestamp':ts,'type':'event_msg','payload':{'type':'token_count','info':{'total_token_usage':obj,'last_token_usage':obj}}}]
  self.log.write_text(''.join(json.dumps(x)+'\n' for x in rows)+tail)
 def refresh(self):return u.refresh(self.ws,self.config,C)
 def test_pending_after_hundred_rows_and_refresh(self):
  self.refresh()
  path=self.ws/'usage.snapshot.json'
  data=json.loads(path.read_text())
  row=data['chats'].pop(C)
  data['chats']={f'{n:08x}-0000-0000-0000-000000000000':row for n in range(100)}
  path.write_text(json.dumps(data))
  marker=self.ws/'usage.pending.json'
  marker.write_text(json.dumps(dict(chat=C,task_ids=row['task_ids'],at=u.now())))
  self.assertEqual(len(u.load_saved(self.ws)['chats']),101)
  with patch.object(u,'MAX_CHATS',100):
   self.assertEqual(len(u.load_saved(self.ws)['chats']),100)
   with self.assertRaisesRegex(u.UsageError,'too_large'):self.refresh()
  cfg=json.loads(self.config.read_text())
  cfg['chats'].update(dict.fromkeys(data['chats'],{}))
  self.config.write_text(json.dumps(cfg))
  self.assertEqual(u.refresh_selected(self.ws,self.config)['updated'],1)
  self.assertFalse(marker.exists())
  self.assertEqual(len(u.load_saved(self.ws)['chats']),101)
  saved=path.read_bytes()
  with patch.object(u,'MAX_SNAPSHOT_BYTES',len(saved)):
   with self.assertRaisesRegex(u.UsageError,'too_large'):u.atomic(path,dict(data,chats={**data['chats'],C:row,'99999999-0000-0000-0000-000000000000':row}))
  self.assertEqual(path.read_bytes(),saved)
 def test_new_versions_and_dynamic_link_selection(self):
  for version in ['0.173.0-alpha.4.1','0.174.0']:
   self.source(100)
   self.log.write_text(self.log.read_text().replace(V,version))
   with sqlite3.connect(self.db) as db:db.execute('update threads set cli_version=?',(version,))
   self.tasks['tasks']=[dict(id='TASK-A',chat_links=[dict(provider='codex',host='local',kind='chat',id=C,evidence='Explicit task association',purpose='Related')])]
   (self.ws/'tasks.json').write_text(json.dumps(self.tasks))
   config=json.loads(self.config.read_text());config.update(selection='dashboard_tasks',rollout_roots=[str(self.host)]);self.config.write_text(json.dumps(config))
   result=u.refresh_selected(self.ws,self.config)
   self.assertEqual(result['updated'],1)
   self.assertEqual(u.load_saved(self.ws)['chats'][C]['snapshot']['usage']['total_tokens'],100)
 def test_large_log_streams_without_old_32mb_cap(self):
  original=self.log.read_bytes()
  with self.log.open('wb') as f:
   f.write(original)
   row=json.dumps({'type':'message','payload':{'text':'x'*1024}}).encode()+b'\n'
   for _ in range(33000):f.write(row)
  self.assertGreater(self.log.stat().st_size,32*1024*1024)
  self.assertEqual(self.refresh()['snapshot']['usage']['total_tokens'],100)
 def test_replacement_shared_restart_decrease(self):
  for n in [100,100,130]:self.source(n);self.refresh()
  data=u.load_saved(self.ws);self.assertEqual(len(data['chats']),1);r=data['chats'][C];self.assertEqual(r['snapshot']['usage']['total_tokens'],130);self.assertEqual(len(r['task_ids']),2)
  self.source(5);self.assertIn('discontinuity',self.refresh()['snapshot']['warnings'])
 def test_math_missing_zero(self):
  self.source(120);s=self.refresh()['snapshot'];self.assertEqual(u.normalize(s['usage'])['uncached'],20)
  self.source(120,None);s=self.refresh()['snapshot'];self.assertIsNone(s['usage']['cached_input_tokens']);self.assertIn('missing_components',s['warnings'])
  self.source(0);self.assertEqual(self.refresh()['snapshot']['usage']['total_tokens'],0)
 def test_tail_and_malformed_preserve(self):
  self.source(100,tail='{"unfinished":');r=self.refresh();self.assertIn('incomplete_tail',r['snapshot']['warnings'])
  old=r['snapshot'];self.log.write_text('{bad}\n');r=self.refresh();self.assertEqual(r['error'],'malformed');self.assertEqual(r['snapshot'],old)
 def test_unsupported_identity_missing(self):
  for version,expected in [('unrecognized','unsupported'),(V,'identity')]:
   with sqlite3.connect(self.db) as db:db.execute('update threads set cli_version=?',(version,))
   if version==V:self.log.write_text(self.log.read_text().replace(C,'22222222-2222-2222-2222-222222222222'))
   self.assertEqual(self.refresh()['error'],expected)
 def test_allowlist_links(self):
  with self.assertRaises(u.UsageError):u.refresh(self.ws,self.config,'22222222-2222-2222-2222-222222222222')
  self.tasks['tasks'][0]['thread_id']='other';(self.ws/'tasks.json').write_text(json.dumps(self.tasks))
  with self.assertRaises(u.UsageError):self.refresh()
 def test_escape_and_symlink(self):
  outside=self.root/'outside';outside.write_text(self.log.read_text());self.log.unlink();self.log.symlink_to(outside);self.assertEqual(self.refresh()['error'],'path_denied')
  with self.assertRaises(u.UsageError):u.confined(self.host/'..'/'outside',self.host)
  with self.assertRaises(u.UsageError):u.confined(outside,self.host)
 def test_numeric_privacy(self):
  r=self.refresh();self.assertNotIn('SECRET_SENTINEL',json.dumps(r));self.assertNotIn(str(self.host),json.dumps(r))
  for invalid in [-1,True,'SECRET_SENTINEL']:
   self.source(100);raw=self.log.read_text().replace('"input_tokens": 80','"input_tokens": '+json.dumps(invalid));self.log.write_text(raw);self.assertEqual(self.refresh()['error'],'malformed')
 def test_permission_and_size(self):
  self.refresh()
  with patch.object(u,'capture',side_effect=PermissionError('SECRET_SENTINEL')):r=self.refresh()
  self.assertEqual(r['error'],'permission');self.assertIsNotNone(r['snapshot']);self.assertNotIn('SECRET_SENTINEL',json.dumps(r))
  with patch.object(u,'MAX_BYTES',10):self.assertEqual(self.refresh()['error'],'too_large')
 def test_atomic_fault(self):
  old=self.refresh()['snapshot'];self.source(130)
  replace=u.os.replace;count=[0]
  def fail_once(*a):
   count[0]+=1
   if count[0]==1:raise OSError('synthetic')
   return replace(*a)
  with patch.object(u.os,'replace',side_effect=fail_once):
   with self.assertRaises(u.UsageError):self.refresh()
  r=u.load_saved(self.ws)['chats'][C];self.assertEqual(r['snapshot'],old);self.assertEqual(r['error'],'publication_failed')
 def test_lock_and_older(self):
  self.source(130,ts='2026-11-30T01:00:00Z');self.refresh()
  with (self.ws/'usage.snapshot.lock').open('w') as f:
   fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
   with self.assertRaisesRegex(u.UsageError,'busy'):self.refresh()
  self.source(100);r=self.refresh();self.assertEqual(r['error'],'older_source');self.assertEqual(r['snapshot']['usage']['total_tokens'],130)
 def test_renderer_legacy_broken_escape(self):
  out=self.ws/'page.html';render(self.ws/'tasks.json',self.ws/'workflows.json',out);self.assertIn('"state": "empty"',out.read_text())
  self.refresh();render(self.ws/'tasks.json',self.ws/'workflows.json',out);html=out.read_text();self.assertIn('"total_tokens": 100',html);self.assertNotIn('<img src=x',html);self.assertNotIn('SECRET_SENTINEL',html)
  (self.ws/'usage.snapshot.json').write_text('{broken');render(self.ws/'tasks.json',self.ws/'workflows.json',out);self.assertIn('"state": "invalid"',out.read_text())
 def test_persistent_publish_failure_and_crash(self):
  old=self.refresh()['snapshot'];self.source(130)
  with patch.object(u.os,'replace',side_effect=OSError('disk failure')):
   with self.assertRaises(u.UsageError):self.refresh()
  r=u.load_saved(self.ws)['chats'][C];self.assertEqual(r['snapshot'],old);self.assertEqual(r['error'],'publication_failed')
  self.refresh();self.assertFalse((self.ws/'usage.pending.json').exists())
  (self.ws/'usage.pending.json').write_text(json.dumps({'chat':C,'task_ids':['TASK-A','TASK-B'],'at':u.now()}))
  self.assertEqual(u.load_saved(self.ws)['chats'][C]['error'],'publication_failed')
 def test_exact_path_pin_and_output_symlink(self):
  other=self.host/'other.jsonl';other.write_text(self.log.read_text())
  with sqlite3.connect(self.db) as db:db.execute('update threads set rollout_path=?',(str(other),))
  self.assertEqual(self.refresh()['error'],'path_denied')
  target=self.root/'unrelated';target.write_text('DO_NOT_TOUCH');(self.ws/'usage.snapshot.json').unlink();(self.ws/'usage.snapshot.json').symlink_to(target)
  with self.assertRaises(u.UsageError):self.refresh()
  self.assertEqual(target.read_text(),'DO_NOT_TOUCH')
 def test_no_usage_and_invalid_encoding(self):
  self.log.write_text(json.dumps({'type':'session_meta','payload':{'id':C,'cli_version':V}})+'\n')
  self.assertEqual(self.refresh()['error'],'missing_usage');self.assertIsNone(self.refresh()['snapshot'])
  self.log.write_bytes(b'\xff\n');self.assertEqual(self.refresh()['error'],'malformed')
 def test_changed_source_unsupported_keys_and_read_only_render(self):
  self.refresh();self.source(130)
  raw=self.log.read_text().replace('"total_tokens": 130','"total_tokens": 130, "SECRET_SENTINEL": 12');self.log.write_text(raw)
  self.assertEqual(self.refresh()['error'],'unsupported')
  before=(self.ws/'usage.snapshot.json').read_bytes()
  with patch.object(u,'capture',side_effect=AssertionError('render must never collect')):
   render(self.ws/'tasks.json',self.ws/'workflows.json',self.ws/'page.html')
  self.assertEqual((self.ws/'usage.snapshot.json').read_bytes(),before);self.assertNotIn('SECRET_SENTINEL',(self.ws/'page.html').read_text())
 def test_contract_strict(self):
  self.refresh();p=self.ws/'usage.snapshot.json';d=json.loads(p.read_text());d['chats'][C]['snapshot']['private']='SECRET_SENTINEL';p.write_text(json.dumps(d));self.assertEqual(u.load_saved(self.ws)['state'],'invalid')
if __name__=='__main__':unittest.main()
