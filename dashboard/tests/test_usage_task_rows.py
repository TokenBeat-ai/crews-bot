"""Task coverage and shared-source presentation, using the actual browser row selector."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

class UsageTaskRowsTests(unittest.TestCase):
 def test_all_tasks_remain_visible_with_reasons_and_shared_usage_once(self):
  node=shutil.which('node')
  if not node:self.skipTest('Node is needed for browser row-selection checks')
  source=(Path(__file__).resolve().parents[1]/'template.html').read_text()
  fn='function usageTaskRows'+source.split('function usageTaskRows',1)[1].split('const usageMissing',1)[0]
  script=fn+'''
const assert=require('node:assert/strict');
const cid='11111111-1111-1111-1111-111111111111';
const other='22222222-2222-2222-2222-222222222222';
const tasks=[{id:'A',execution_provider:'codex',thread_id:cid},{id:'B',execution_provider:'codex',thread_id:cid},{id:'C'},{id:'D',execution_provider:'other',thread_id:other},{id:'E',execution_provider:'codex',thread_id:other},{id:'F',execution_provider:'codex',thread_id:'javascript:alert(1)'}];
const saved={state:'saved',chats:{[cid]:{task_ids:['A','B'],snapshot:{usage:{total_tokens:0}},error:null}}};
const rows=usageTaskRows(tasks,saved);
assert.equal(rows.length,6);assert.deepEqual(rows.map(r=>r.task.id),['A','B','C','D','E','F']);
assert.deepEqual(rows.map(r=>r.reason),[null,'shared','source_missing','unsupported_provider','not_collected','source_missing']);
assert.equal(rows.filter(r=>r.snapshot).length,1);assert.equal(rows[0].snapshot.usage.total_tokens,0);assert.equal(rows[1].sharedWith,'A');
const invalid=usageTaskRows(tasks,{state:'invalid',chats:{}});assert.equal(invalid[0].reason,'invalid_data');
const mismatch=usageTaskRows([{id:'NEW',execution_provider:'codex',thread_id:cid}],saved);assert.equal(mismatch[0].reason,'association_missing');assert.equal(mismatch[0].snapshot,null);
const failed=usageTaskRows([tasks[0]],{state:'saved',chats:{[cid]:{task_ids:['A'],snapshot:null,error:'missing_usage'}}});assert.equal(failed[0].row.error,'missing_usage');assert.equal(failed[0].snapshot,null);
assert.equal(usageTaskRows([],{state:'empty',chats:{}}).length,0);
console.log('All-task visibility, specific reasons, missing data, zero and shared source passed.');
'''
  result=subprocess.run([node,'-e',script],capture_output=True,text=True)
  self.assertEqual(result.returncode,0,result.stderr)
