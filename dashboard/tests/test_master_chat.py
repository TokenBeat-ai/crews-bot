import json,sys,tempfile,unittest,uuid,time
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import master_chat as master
from execution_records import canonical,digest
from interactive_codex import mock_route
class MasterTest(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.w=Path(self.temp.name)/'workspace';self.w.mkdir();(self.w/'tasks.json').write_text('{"tasks":[]}');(self.w/'workflows.json').write_text('[]')
 def message(self,text):return dict(request_id=str(uuid.uuid4()),text=text,identity=digest(canonical(mock_route())),confirmed=True)
 def propose(self,text='[dispatch] text task'):
  master.submit(self.w,self.message(text),mock=True,background=False);return list(master.read(self.w)['proposals'].values())[-1]
 def test_fixed_master_not_business_task_and_same_thread(self):
  b=self.message('Hello');master.submit(self.w,b,True,False);sid=master.read(self.w)['thread_id'];master.submit(self.w,self.message('Progress?'),True,False)
  self.assertEqual(sid,master.read(self.w)['thread_id']);self.assertEqual(json.loads((self.w/'tasks.json').read_text())['tasks'],[])
  master.submit(self.w,b,True,False);self.assertEqual(len(master.read(self.w)['messages']),4)
  with self.assertRaises(ValueError):master.submit(self.w,{**b,'text':'changed'},True,False)
 def test_dispatch_three_routes_once_and_billing_gate(self):
  for marker,provider in [('', 'codex'),('[grok]','grok_bot'),('[claude]','claude_code')]:
   p=self.propose('[dispatch] '+marker);calls=[]
   def adapter(w,plan,route,**kw):calls.append(plan['provider']);return {'task_id':plan['task_id'],'result':'reserved'}
   b={'proposal_id':p['id'],'confirmed':True}
   if marker:
    with self.assertRaises(ValueError):master.confirm(self.w,b,True,adapter)
    b['billing_confirmed']=True
   master.confirm(self.w,b,True,adapter);master.confirm(self.w,b,True,adapter);self.assertEqual(calls,[provider])
 def test_failure_not_retried_or_substituted(self):
  p=self.propose('[dispatch] [grok]');calls=[]
  def adapter(*a,**k):calls.append(1);raise ValueError('offline')
  b={'proposal_id':p['id'],'confirmed':True,'billing_confirmed':True};r=master.confirm(self.w,b,True,adapter);self.assertEqual(r['state'],'unknown');master.confirm(self.w,b,True,adapter);self.assertEqual(len(calls),1)
 def test_account_change_blocks_dispatch(self):
  p=self.propose()
  with patch('master_chat.runtime',return_value={**mock_route(),'account':'changed'}):
   with self.assertRaises(ValueError):master.confirm(self.w,{'proposal_id':p['id'],'confirmed':True},True)
 def test_mock_executor_result_returns_to_master_once(self):
  p=self.propose();r=master.confirm(self.w,{'proposal_id':p['id'],'confirmed':True},True);self.assertEqual(r['state'],'dispatched')
  import codex_cli
  for _ in range(100):
   codex_cli.collect(self.w,p['task_id']);v=master.view(self.w)
   if v['tasks'][0]['phase']=='reported_complete':break
   time.sleep(.1)
  self.assertEqual(v['tasks'][0]['phase'],'reported_complete');self.assertTrue(any('Mock plan' in m['text'] for m in v['messages']));n=len(v['messages']);self.assertEqual(len(master.view(self.w)['messages']),n)
  self.assertEqual(len(json.loads((self.w/'tasks.json').read_text())['tasks']),1)
 def test_claude_bridge_uses_existing_adapter(self):
  p=self.propose('[dispatch] [claude]')
  with patch('claude_cli.execute',return_value={'result':'reserved'}) as execute:
   master.dispatch_adapter(self.w,p,mock_route())
   args=execute.call_args.args;self.assertEqual(args[0],self.w);self.assertTrue(args[1]['text_only']);self.assertEqual(args[1]['task_id'],p['task_id'])
 def test_grok_bridge_registers_and_uses_existing_send(self):
  p=self.propose('[dispatch] [grok]');bot=str(uuid.uuid4())
  with patch('grok_cli.Client') as Client,patch('grok_cli.send',return_value={'result':'sent'}) as send,patch('grok_cli.publish'):
   Client.return_value.bots.return_value=[{'agentId':bot}]
   master.dispatch_adapter(self.w,p,mock_route(),bot=bot)
   self.assertEqual(send.call_args.args[1:3],(p['task_id'],bot));t=json.loads((self.w/'tasks.json').read_text())['tasks'][0];self.assertEqual(t['execution']['attempts'][0]['provider'],'grok_bot')
 def test_claude_file_scope_reuses_native_file_permissions(self):
  p=self.propose('[dispatch] [claude]');source=Path(self.temp.name).resolve()/'source.md';source.write_text('Business facts')
  from workflow_scope import read_input
  p['file_scope']={'workflow':None,'context':[read_input(str(source))],'output_files':['plan.md']}
  with patch('claude_cli.execute',return_value={'result':'reserved'}) as execute:
   master.dispatch_adapter(self.w,p,mock_route());spec=execute.call_args.args[1]
   self.assertFalse(spec['text_only']);self.assertEqual(spec['context_files'],[str(source)]);self.assertEqual(spec['authorized_write_files'],[str(Path(spec['cwd'])/'plan.md')])
 def test_changed_input_blocks_before_dispatch_reservation(self):
  p=self.propose();source=Path(self.temp.name).resolve()/'source.md';source.write_text('v1')
  from workflow_scope import read_input
  s=master.read(self.w);s['proposals'][p['id']]['file_scope']={'workflow':None,'context':[read_input(str(source))],'output_files':['plan.md']};master.save(self.w,s);source.write_text('v2')
  with self.assertRaises(ValueError):master.confirm(self.w,{'proposal_id':p['id'],'confirmed':True},True)
  self.assertEqual(master.read(self.w)['proposals'][p['id']]['state'],'proposed')
 def test_no_provider_billing_without_confirmation(self):
  with self.assertRaises(ValueError):master.submit(self.w,{**self.message('test'),'confirmed':False},True,False)
if __name__=='__main__':unittest.main()
