import copy,json,sys,tempfile,unittest
from pathlib import Path
from datetime import datetime,timezone,timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from task_chats import validate,links,key,view,change,codex_ids
from chat_usage import reconcile
from execution_records import mutate,digest
A='11111111-1111-1111-1111-111111111111';B='22222222-2222-2222-2222-222222222222';C='33333333-3333-3333-3333-333333333333'
NOW=datetime.now(timezone.utc)
def link(cid=A,**kw):return dict(provider='codex',host='local',kind='chat',id=cid,purpose='Research',evidence='Explicit fixture association',role='execution',**kw)
def task(tid='T',ls=None):return dict(id=tid,title='Fixture',status='waiting',next='',verified_at='',evidence='',chat_links=ls or [])
def row(n,tids=None,**kw):return dict(task_ids=list(tids) if tids is not None else ['T'],snapshot=dict(captured_at=NOW.isoformat(),warnings=[],usage={'total_tokens':n},**kw),error=None)
def proved(cid):return link(cid,usage=dict(authorized=True,attribution='exclusive',independent=True,evidence='Independent exclusive synthetic source'))
class Relationships(unittest.TestCase):
 def test_v1_01_02_history_counts_and_primary_switch(self):
  t=task(ls=[link(A),link(B,status='interrupted',outputs=['draft.md']),link(C,predecessor='codex|local|chat|'+B)]);d={'tasks':[t]}
  change(d,dict(target_task='T',operation='primary',key=key(validate(link(C)))))
  self.assertEqual(view(t)['confirmed_count'],3);self.assertEqual(t['status'],'waiting');self.assertNotIn('execution',t)
  revision=t['relationship_revision'];change(d,dict(target_task='T',operation='link',link=link(C,predecessor='codex|local|chat|'+B)))
  self.assertEqual(t['relationship_revision'],revision);self.assertEqual(len(links(t)),3)
 def test_v1_03_provenance_does_not_create_business_parent(self):
  t=task();change({'tasks':[t]},dict(target_task='T',operation='link',link=link(context='fresh',origin='planning-chat')))
  self.assertNotIn('parent_task_id',t);self.assertEqual(links(t)[0]['context'],'fresh')
 def test_v1_04_shared_reference_does_not_grant_control(self):
  l=link();l['provider']='claude_code';t=task(ls=[l]);other=task('U');d={'tasks':[t,other]}
  with self.assertRaises(ValueError):change(d,dict(target_task='U',operation='link',link=l))
  ref=dict(l,role='reference');change(d,dict(target_task='U',operation='link',link=ref))
  change(d,dict(target_task='U',operation='primary',key=key(validate(ref))))
  self.assertEqual(links(other)[0]['role'],'reference');self.assertNotIn('execution',other)
 def test_v1_05_unresolved_bot_and_projectless(self):
  l=dict(provider='grok_bot',host='local',kind='bot_locator',id='bot1',evidence='Observed Bot locator');t=task(ls=[l])
  self.assertEqual(view(t)['confirmed_count'],0);self.assertEqual(view(t)['unresolved_count'],1)
 def test_v1_06_legacy_idempotent_migration_rejects_guessed_ids(self):
  t=task();t.update(execution_provider='codex',thread_id=A,thread_a_id=A,thread_b_id=B)
  d={'tasks':[t]};change(d,dict(target_task='T',operation='migrate'));first=copy.deepcopy(t)
  change(d,dict(target_task='T',operation='migrate'));self.assertEqual(t,first);self.assertEqual(len(links(t)),2)
  with self.assertRaises(ValueError):validate(link('Research chat title'))
  self.assertEqual(codex_ids(t,authorized=True),{A})
 def test_v1_07_revision_conflicts_and_unrelated_fields_preserved(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'tasks.json';t=task();t['custom']={'preserved':True};p.write_text(json.dumps({'tasks':[t],'other':9}));old=digest(p.read_bytes())
   mutate(p,old,'relationships',dict(target_task='T',operation='link',link=link()))
   self.assertEqual(json.loads(p.read_text())['tasks'][0]['custom'],{'preserved':True})
   with self.assertRaises(ValueError):mutate(p,old,'relationships',dict(target_task='T',operation='migrate'))
class Accounting(unittest.TestCase):
 def test_v2_02_independent_100_plus_50_and_repeat(self):
  ts=[task(ls=[proved(A),proved(B)])];saved={'chats':{A:row(100),B:row(50)}}
  r=reconcile(ts,saved,{},NOW);self.assertEqual(r['total_tokens'],150);self.assertEqual(r['tasks']['T']['total_tokens'],150)
  self.assertEqual(reconcile(ts,saved,{},NOW),r)
 def test_v2_01_04_missing_stale_unsupported_are_not_zero(self):
  old=row(100);old['snapshot']['captured_at']=(NOW-timedelta(days=2)).isoformat()
  t=task(ls=[proved(A),proved(B),dict(provider='grok_bot',host='local',kind='bot_locator',id='bot',evidence='fixture')]);r=reconcile([t],{'chats':{A:old}},{},NOW)
  self.assertEqual(r['total_tokens'],100);self.assertEqual(r['tasks']['T']['readable_chats'],1);self.assertEqual(r['tasks']['T']['confirmed_chats'],2)
  reasons={x for s in r['sources'] for x in s['reasons']};self.assertTrue({'stale_observation','missing_usage','unsupported_source'}<=reasons)
 def test_v2_03_duplicates_shared_and_source_aliases(self):
  t=task(ls=[proved(A),proved(A),proved(B)]);saved={'chats':{A:row(100,source_id='same'),B:row(100,source_id='same')}}
  r=reconcile([t],saved,{},NOW);self.assertEqual(len(r['sources']),1);self.assertEqual(r['total_tokens'],100)
  saved['chats'][A]['task_ids'].append('U');r=reconcile([t,task('U',[proved(A)])],saved,{},NOW)
  self.assertEqual(r['total_tokens'],100);self.assertEqual(len(r['sources']),1);self.assertIn('shared_across_tasks',r['sources'][0]['reasons'])
 def test_v2_04_unknown_overlap_and_fork_cannot_sum(self):
  for l in [link(A),dict(proved(A),context='fork')]:
   r=reconcile([task(ls=[l,proved(B)])],{'chats':{A:row(100),B:row(50)}},{},NOW)
   expected=50 if l.get('context')=='fork' else 150
   self.assertEqual(r['total_tokens'],expected);self.assertEqual(r['included_tokens'],expected)
 def test_v2_05_exact_source_decisions_reused_for_task_and_global(self):
  r=reconcile([task(ls=[proved(A),link(B)])],{'chats':{A:row(100),B:row(50)}},{},NOW)
  expected=[s['id'] for s in r['sources'] if not s['included']]
  self.assertEqual(r['tasks']['T']['excluded'],expected);self.assertEqual(r['tasks']['T']['included_tokens'],r['included_tokens'])
 def test_namespace_and_failed_refresh_remain_excluded(self):
  remote=dict(proved(A),host='remote');r=reconcile([task(ls=[remote])],{'chats':{A:row(100)}},{},NOW);self.assertIsNone(r['sources'][0]['snapshot'])
  saved=row(0);saved['error']='missing_source';r=reconcile([task(ls=[proved(A)])],{'chats':{A:saved}},{},NOW)
  self.assertEqual(r['total_tokens'],0);self.assertEqual(r['sources'][0]['snapshot']['usage']['total_tokens'],0)
 def test_claude_per_session_is_not_task_aggregate(self):
  l=proved(A);l['provider']='claude_code';r=reconcile([task(ls=[l])],{},dict(chats={A:row(80)},tasks={'T':row(999)}),NOW)
  self.assertEqual(r['total_tokens'],80)

class Collection(unittest.TestCase):
 def test_all_explicitly_authorized_links_collected_without_discovery(self):
  import sqlite3
  import usage_snapshot as u
  from test_usage_snapshot import SnapshotTests,V
  f=SnapshotTests('test_math_missing_zero');f.setUp();self.addCleanup(f.doCleanups)
  conf=json.loads(f.config.read_text());conf.update(selection='dashboard_tasks',rollout_roots=[str(f.host)]);conf.pop('chats');f.config.write_text(json.dumps(conf))
  for cid in [B,C]:
   path=f.host/(cid+'.jsonl');path.write_text(f.log.read_text().replace(A,cid))
   with sqlite3.connect(f.db) as db:db.execute('insert into threads values(?,?,?)',(cid,str(path),V))
  d=json.loads((f.ws/'tasks.json').read_text());d['tasks'][0]['chat_links']=[proved(B),link(C)];(f.ws/'tasks.json').write_text(json.dumps(d))
  r=u.refresh_selected(f.ws,f.config);self.assertEqual(r['updated'],3);self.assertEqual(set(u.load_saved(f.ws)['chats']),{A,B,C})
  with self.assertRaises(u.UsageError):u.refresh(f.ws,f.config,'44444444-4444-4444-4444-444444444444')
 def test_archived_reference_prevents_false_exclusive_total(self):
  r=reconcile([task(ls=[proved(A)])],{'chats':{A:row(100)}},{},NOW,archived=[task('OLD',[link(A)])])
  self.assertEqual(r['total_tokens'],100);self.assertIn('shared_with_archived_task',r['sources'][0]['reasons'])

class MetadataPreservation(unittest.TestCase):
 def test_relink_preserves_existing_evidence_and_outputs(self):
  t=task(ls=[dict(proved(A),outputs=['report.md'],status='inaccessible',reason='Archived by provider')]);d={'tasks':[t]}
  change(d,dict(target_task='T',operation='link',link=dict(provider='codex',host='local',kind='chat',id=A,evidence='Repeated explicit association')))
  l=links(t)[0];self.assertEqual(l['outputs'],['report.md']);self.assertTrue(l['usage']['independent']);self.assertEqual(l['status'],'inaccessible')

class ClaudeMissing(unittest.TestCase):
 def test_missing_session_usage_never_becomes_zero(self):
  import claude_usage,re
  with tempfile.TemporaryDirectory() as tmp:
   w=Path(tmp)/'ws';w.mkdir();root=Path(tmp)/'claude';cwd='/synthetic/task'
   folder=root/'projects'/re.sub(r'[^a-zA-Z0-9]','-',cwd);folder.mkdir(parents=True)
   (folder/(A+'.jsonl')).write_text(json.dumps({'type':'user','sessionId':A,'message':{'content':'fixture'}})+'\n')
   (w/'tasks.json').write_text(json.dumps({'tasks':[{'id':'T','execution':{'attempts':[{'claude':{'session_id':A,'cwd':cwd}}]}}]}))
   claude_usage.refresh(w,'T',root);saved=claude_usage.load(w)
   self.assertIsNone(saved['tasks']['T'].get('snapshot'));self.assertNotIn(A,saved.get('chats',{}))

class ExistingStatisticsUI(unittest.TestCase):
 def test_chart_adapter_preserves_inclusion_and_cost_controls(self):
  import subprocess
  source=(Path(__file__).resolve().parents[1]/'chat_ui.js').read_text()
  fn=source[source.index('function reconciledStatistics'):];script=fn+"""
const assert=require('node:assert/strict');
const data={chat_usage:{tasks:{T:{sources:['A','B'],total_tokens:150},U:{sources:['C'],total_tokens:null}},sources:[{id:'A',task_ids:['T'],included:true,snapshot:{usage:{total_tokens:100}}},{id:'B',task_ids:['T'],included:true,snapshot:{usage:{total_tokens:50}}},{id:'C',task_ids:['U'],included:false,snapshot:{usage:{total_tokens:999}}}]}};
function estimateFor(s){return {parts:{},total:s.usage.total_tokens/100}}
const r=reconciledStatistics([{id:'T',title:'Same title'},{id:'U',title:'Same title'}],'task');
assert.equal(r.tokenTotal,150);assert.equal(r.costTotal,1.5);assert.equal(r.sourceCount,3);assert.equal(r.groups.length,2);assert.equal(r.groups[1].tokens,0);
"""
  result=subprocess.run(['node','-e',script],capture_output=True,text=True);self.assertEqual(result.returncode,0,result.stderr)

class PrimaryAccountingRegression(unittest.TestCase):
 def test_persisted_switch_roundtrip_preserves_records_and_all_source_decisions(self):
  for provider in ['codex','claude_code']:
   for scenario in ['independent','alias','missing','shared','fork','stale']:
    with self.subTest(provider=provider,scenario=scenario),tempfile.TemporaryDirectory() as tmp:
     ls=[dict(proved(A),provider=provider,role='reference',outputs=['research.md'],status='completed'),dict(proved(B),provider=provider,predecessor=A,outputs=['production.md'])]
     saved={'chats':{A:row(100),B:row(50)}}
     if scenario=='alias':
      saved['chats'][A]['snapshot']['source_id']='same';saved['chats'][B]=copy.deepcopy(saved['chats'][A])
     if scenario=='missing':saved['chats'].pop(B)
     if scenario=='shared':saved['chats'][B]['task_ids'].append('OTHER')
     if scenario=='fork':ls[1]['context']='fork'
     if scenario=='stale':saved['chats'][B]['snapshot']['captured_at']=(NOW-timedelta(days=2)).isoformat()
     t=task(ls=ls);t['custom']={'keep':True};d={'tasks':[t]};change(d,dict(target_task='T',operation='primary',key=key(validate(ls[0]))))
     p=Path(tmp)/'tasks.json';p.write_text(json.dumps(d));original=copy.deepcopy(t);observations=copy.deepcopy(saved)
     project=lambda task:reconcile([task],saved if provider=='codex' else {},saved if provider=='claude_code' else {},NOW)
     expected=project(t)
     for cid in [B,A,B,A]:
      before=json.loads(p.read_text())['tasks'][0]
      mutate(p,digest(p.read_bytes()),'relationships',dict(target_task='T',operation='primary',key=provider+'|local|chat|'+cid))
      after=json.loads(p.read_text())['tasks'][0]
      self.assertEqual(after['relationship_revision'],before['relationship_revision']+1)
      self.assertEqual(after['primary_chat'],provider+'|local|chat|'+cid)
      self.assertEqual(sum(l['primary'] for l in view(after)['links']),1)
      self.assertEqual(project(after),expected)
      self.assertEqual(saved,observations)
      self.assertEqual({k:v for k,v in after.items() if k not in {'primary_chat','relationship_revision'}},{k:v for k,v in original.items() if k not in {'primary_chat','relationship_revision'}})
     revision=after['relationship_revision'];change({'tasks':[after]},dict(target_task='T',operation='primary',key=after['primary_chat']))
     self.assertEqual(after['relationship_revision'],revision)

class ConversationNames(unittest.TestCase):
 def test_native_name_and_registered_fallback_readonly(self):
  import sqlite3,os
  from unittest.mock import patch
  from task_chats import conversation_names
  with tempfile.TemporaryDirectory() as tmp:
   db=sqlite3.connect(str(Path(tmp)/'state_5.sqlite'));db.execute('create table threads (id text,name text,title text)');db.execute('insert into threads values(?,?,?)',(A,'Actual planning chat','Message text'));db.commit();db.close()
   t=task(ls=[dict(link(A),role='reference'),dict(link(B),name='Registered chat')]);before=copy.deepcopy(t)
   with patch.dict(os.environ,{'CODEX_HOME':tmp}):v=view(t)
   self.assertEqual(v['links'][0]['display_name'],'Actual planning chat');self.assertEqual(v['links'][1]['display_name'],'Registered chat');self.assertEqual(t,before)
   self.assertEqual(conversation_names(links(t),Path(tmp)/'missing'),{})

class AvailableObservationTotals(unittest.TestCase):
 def test_single_chat_with_warnings_still_counts(self):
  saved=row(123);saved['snapshot']['warnings']=['discontinuity'];saved['error']='refresh_failed'
  r=reconcile([task(ls=[link(A)])],{'chats':{A:saved}},{},NOW)
  self.assertEqual(r['tasks']['T']['total_tokens'],123);self.assertTrue(r['tasks']['T']['partial'])
 def test_missing_chat_does_not_hide_available_sum(self):
  r=reconcile([task(ls=[link(A),link(B)])],{'chats':{A:row(100)}},{},NOW)
  self.assertEqual(r['total_tokens'],100);self.assertEqual(r['tasks']['T']['total_tokens'],100);self.assertTrue(r['tasks']['T']['partial'])
 def test_prior_recorded_task_usage_survives_navigation_change(self):
  r=reconcile([task(ls=[link(B)])],{'chats':{A:row(75)}},{},NOW)
  self.assertEqual(r['tasks']['T']['total_tokens'],75)

class CompletenessLabels(unittest.TestCase):
 def test_metadata_warnings_do_not_make_available_usage_partial(self):
  r=reconcile([task(ls=[link(A)])],{'chats':{A:row(100)}},{},NOW)
  self.assertEqual(r['total_tokens'],100)
  self.assertFalse(r['partial'])
  self.assertFalse(r['tasks']['T']['partial'])
  self.assertIn('ownership_unproven',r['sources'][0]['reasons'])
 def test_missing_chat_still_makes_usage_partial(self):
  r=reconcile([task(ls=[link(A),link(B)])],{'chats':{A:row(100)}},{},NOW)
  self.assertTrue(r['partial'])
  self.assertEqual(r['total_tokens'],100)
