import json, re, subprocess, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import usage_snapshot as u
from usage_pricing import PRICING

C='11111111-1111-1111-1111-111111111111'
V='0.171.0-alpha.13.2'
class ModelTests(unittest.TestCase):
 def test_partial_group_keeps_available_percentage(self):
  source=(Path(__file__).resolve().parents[1]/'template.html').read_text()
  fn=source[source.index('function usagePercent'):source.index('function renderStatistics')]
  script=fn+'''
const assert=require('node:assert/strict');
assert.equal(usagePercent({tasks:2,missingCost:1,cost:15},'cost',60),'25.0%');
assert.equal(usagePercent({tasks:1,missingCost:1,cost:0},'cost',60),'—');
assert.equal(usagePercent({tasks:1,missingCost:0,cost:0},'cost',60),'0.0%');
assert.equal(usagePercent({tasks:2,missingTokens:1,tokens:20},'tokens',100),'20.0%');
'''
  result=subprocess.run(['node','-e',script],capture_output=True,text=True)
  self.assertEqual(result.returncode,0,result.stderr)
 def capture(self,models):
  with tempfile.TemporaryDirectory() as tmp:
   tmp=str(Path(tmp).resolve());path=Path(tmp)/'log.jsonl'
   rows=[{'type':'session_meta','payload':{'id':C,'cli_version':V}}]
   for i,model in enumerate(models):
    if model is not None:rows.append({'type':'turn_context','payload':{'model':model,'summary':'PRIVATE_SENTINEL'}})
    rows.append({'timestamp':'2026-11-30T00:00:00Z','type':'event_msg','payload':{'type':'token_count','info':{'total_token_usage':{'input_tokens':100*(i+1),'cached_input_tokens':80*(i+1),'output_tokens':20*(i+1),'total_tokens':120*(i+1),'reasoning_output_tokens':0}}}})
   path.write_text(''.join(json.dumps(r)+'\n' for r in rows))
   return u.capture(path,tmp,C,V)
 def test_models_whitelist_and_missing(self):
  s=self.capture(['gpt-6-astra','gpt-6-astra'])
  self.assertEqual(s['models'],['gpt-6-astra']);self.assertTrue(s['model_complete']);self.assertNotIn('PRIVATE_SENTINEL',json.dumps(s))
  self.assertFalse(self.capture([None])['model_complete'])
  self.assertEqual(self.capture(['<script>private</script>'])['models'],[])
 def test_model_switch_not_final_model_only(self):
  s=self.capture(['gpt-6-astra','gpt-6.2-sol'])
  self.assertEqual(s['models'],['gpt-6-astra','gpt-6.2-sol'])
 def test_browser_pricing_and_statistics(self):
  source=(Path(__file__).resolve().parents[1]/'template.html').read_text()
  estimate='function estimateFor'+source.split('function estimateFor',1)[1].split('function decorateModels',1)[0]
  stats='function usageStats'+source.split('function usageStats',1)[1].split('const page=',1)[0]
  js='const priceCatalog='+json.dumps(PRICING)+';\n'+estimate+stats+'''
const assert=require('node:assert/strict');
const snapshot={models:['gpt-6-astra'],model_complete:true,warnings:[],usage:{input_tokens:1000000,cached_input_tokens:900000,output_tokens:50000,total_tokens:1050000}};
assert.equal(estimateFor(snapshot).total,4.4);
assert.equal(estimateFor({...snapshot,models:['gpt-6.2-sol']}).total,.79);
assert.ok(estimateFor({...snapshot,models:['gpt-6-astra','gpt-6.2-sol']}).reason);
assert.ok(estimateFor({...snapshot,models:['unknown-model']}).reason);
assert.ok(estimateFor({...snapshot,model_complete:false}).reason);
assert.ok(estimateFor({...snapshot,warnings:['discontinuity']}).reason);
assert.equal(estimateFor({...snapshot,warnings:['discontinuity'],cost_basis:'current_cumulative'}).total,4.4);
assert.ok(estimateFor({...snapshot,warnings:['discontinuity'],cost_basis:'current_cumulative',model_complete:false}).reason);
assert.ok(estimateFor({...snapshot,usage:{}}).reason);
const data={claude_usage:{tasks:{CL:{snapshot:{provider:'claude_code',models:['deepseek-flash'],model_complete:true,warnings:[],usage:{total_tokens:123}}}}}};
const cr=usageStats([{id:'CL',execution_provider:'claude_code'}],{chats:{}},'task');
assert.equal(cr.tokenTotal,123);assert.equal(cr.missingTasks,0);assert.equal(cr.groups[0].missingCost,1);assert.equal(cr.costSources,0);
const tasks=[{id:'A',title:'Same name',thread_id:'c',execution_provider:'codex',work_type:'Research'},{id:'B',title:'Same name',thread_id:'d',execution_provider:'codex',work_type:'Build'}];
let saved={chats:{c:{task_ids:['A'],snapshot},d:{task_ids:['B'],snapshot}}};
let r=usageStats(tasks,saved,'task');assert.equal(r.groups.length,2);assert.equal(r.tokenTotal,2100000);
tasks[1].thread_id='c';saved.chats.c.task_ids.push('B');r=usageStats(tasks,saved,'type');assert.equal(r.tokenTotal,1050000);assert.equal(r.groups[0].name,'Shared across task types');
tasks.push({id:'C',title:'No source'});r=usageStats(tasks,saved,'task');assert.equal(r.missingTasks,1);assert.equal(r.costTotal,4.4);
tasks[0].execution_provider='other';r=usageStats(tasks,saved,'task');assert.equal(r.missingTasks,2);
assert.equal(usageStats([],{},'task').groups.length,0);
console.log('Pricing, model fallback, shared grouping, same-name tasks and missing data passed');
'''
  result=subprocess.run(['node','-e',js],capture_output=True,text=True)
  self.assertEqual(result.returncode,0,result.stderr)
 def test_reset_cannot_claim_verified_cost_basis(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp).resolve(); path=root/'log.jsonl'
   rows=[{'type':'session_meta','payload':{'id':C,'cli_version':V}}, {'type':'turn_context','payload':{'model':'gpt-6-astra'}}]
   for total in [120,60]:
    rows.append({'timestamp':'2026-11-30T00:00:00Z','type':'event_msg','payload':{'type':'token_count','info':{'total_token_usage':{'input_tokens':total-20,'cached_input_tokens':0,'output_tokens':20,'total_tokens':total,'reasoning_output_tokens':0}}}})
   path.write_text(''.join(json.dumps(r)+'\n' for r in rows))
   s=u.capture(path,root,C,V)
   self.assertNotIn('cost_basis',s);self.assertFalse(s['model_complete'])
 def test_verified_current_basis_and_invalid_claim(self):
  s=self.capture(['gpt-6-astra'])
  self.assertEqual(s['cost_basis'],'current_cumulative')
  data={'schema_version':1,'workspace_id':'a'*20,'chats':{C:{'provider':'codex','task_ids':['A'],'snapshot':s,'last_attempt_at':u.now(),'error':None}}}
  s['warnings'].append('discontinuity');u.validate(data)
  s['model_complete']=False
  with self.assertRaises(u.UsageError):u.validate(data)
 def test_legacy_and_model_schema_validation(self):
  s=self.capture(['gpt-6-astra']);data={'schema_version':1,'workspace_id':'a'*20,'chats':{C:{'provider':'codex','task_ids':['A'],'snapshot':s,'last_attempt_at':u.now(),'error':None}}}
  u.validate(data);s.pop('models');s.pop('model_complete');s.pop('cost_basis',None);u.validate(data)
  s['models']=['<script>'];s['model_complete']=True
  with self.assertRaises(u.UsageError):u.validate(data)
if __name__=='__main__':unittest.main()
