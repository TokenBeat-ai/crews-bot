import json,sys,tempfile,time,unittest,uuid
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from workflow_scope import resolve,verify,outputs
from interactive_codex import execute,collect,mock_route
from execution_records import digest,verify_files,active
from interactive_state import load

class WorkflowFiles(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name).resolve();self.w=self.root/'workspace';self.w.mkdir();self.cwd=self.root/'task';self.cwd.mkdir()
  (self.w/'tasks.json').write_text('{"tasks":[]}');self.method=self.root/'method.md';self.method.write_text('Read input, write plan, verify citations.');self.source=self.root/'input.md';self.source.write_text('Real source facts.')
  (self.w/'workflows.json').write_text(json.dumps([{'id':'WF-PROJECT-011','name':'Planning','category':'Planning','purpose':'Write plan','path':str(self.method)}]))
  self.plan={'workflow_id':'WF-PROJECT-011','context_files':[str(self.source)],'output_files':['plan.md']};self.scope=resolve(self.w,self.plan,'Read <'+str(self.source)+'>')
 def test_scope_comes_from_registry_and_explicit_inputs(self):
  self.assertEqual([x['path'] for x in self.scope['context']],[str(self.method),str(self.source)])
  with self.assertRaises(ValueError):resolve(self.w,self.plan,'No file authorized')
  self.source.write_text('changed')
  with self.assertRaises(ValueError):verify(self.scope)
 def test_unsafe_output_and_symlink_rejected(self):
  for names in [['../outside.md'],['/outside.md'],['result.txt'],['plan.md','plan.md']]:
   with self.assertRaises(ValueError):outputs(names)
  link=self.root/'link.md';link.symlink_to(self.source)
  with self.assertRaises(ValueError):resolve(self.w,{**self.plan,'context_files':[str(link)]},'<'+str(link)+'>')
 def run_task(self):
  spec=dict(task_id='file-task',attempt_id='attempt-1',dispatch_id='dispatch-1',title='File workflow',goal='Use workflow and create plan.md',authorization='Only declared files',acceptance='Verified file',cwd=str(self.cwd),subscription_route=mock_route(),file_scope=self.scope)
  execute(self.w,spec,digest((self.w/'tasks.json').read_bytes()))
  directory=self.w/'.codex-runs/dispatch-1'
  for _ in range(100):
   if load(directory)['status']=='completed':return
   time.sleep(.05)
  self.fail('Native test turn did not finish')
 def test_file_delivery_is_verified_and_missing_is_not_complete(self):
  self.run_task();collect(self.w,'file-task');t=json.loads((self.w/'tasks.json').read_text())['tasks'][0];self.assertEqual(active(t)['phase'],'blocked');self.assertEqual(active(t)['artifacts'],[])
  (self.cwd/'plan.md').write_text('# Actual file\nSource-based plan.');collect(self.w,'file-task');t=json.loads((self.w/'tasks.json').read_text())['tasks'][0];a=active(t);self.assertEqual(a['phase'],'reported_complete');self.assertEqual(len(a['artifacts']),2);verify_files(self.w,a)
  request=json.loads((self.w/'.codex-runs/dispatch-1/request.json').read_text());self.assertIn('Real source facts.',request['prompt']);self.assertIn(str(self.method),request['prompt'])
 def test_source_change_blocks_completed_delivery(self):
  self.run_task();(self.cwd/'plan.md').write_text('output');self.source.write_text('changed after dispatch');collect(self.w,'file-task');a=active(json.loads((self.w/'tasks.json').read_text())['tasks'][0]);self.assertEqual(a['phase'],'blocked');self.assertFalse(a['artifacts'])
if __name__=='__main__':unittest.main()
