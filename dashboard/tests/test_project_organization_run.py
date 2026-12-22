import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import uuid
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import project_materials as pm
import project_organization_run as run
import test_project_organization as fixtures
from execution_records import active, digest, canonical, register
from grok_dispatch import records

class AutomaticOrganizationTest(unittest.TestCase):
    def setUp(self):fixtures.OrganizationTest.setUp(self)
    def body(self):return {'request_id':str(uuid.uuid4()),'path':str(self.p),'recursive':True,'workflow_id':'WF-TEST-099','read_text':True,'confirmed':True}
    def test_start_idempotent_and_same_folder_cannot_dispatch_twice(self):
        b=self.body()
        with patch.object(run.threading.Thread,'start') as start:
            first=run.start(self.w,b);second=run.start(self.w,b)
            self.assertEqual(first['ticket_id'],second['ticket_id']);self.assertEqual(start.call_count,1)
            with self.assertRaisesRegex(ValueError,'still running'):run.start(self.w,self.body())
        self.assertTrue((self.p/'brief.md').exists())
        with pm.records(self.w) as data:t=data['tickets'][first['ticket_id']]
        self.assertEqual(t['file_scope']['output_files'],[])
        self.assertEqual(t['automatic']['context_count'],2)
    def test_no_implicit_start_and_preflight_failure_is_visible(self):
        b=self.body();b['confirmed']=False
        with self.assertRaises(ValueError):run.start(self.w,b)
        b['confirmed']=True
        with patch('workspace_entry.runtime',side_effect=ValueError('Unavailable subscription')):
            r=run.start(self.w,b,background=False)
        s=run.status(self.w,{'ticket_id':r['ticket_id']});self.assertEqual(s['state'],'failed')
        self.assertIn('Unavailable',s['message']);self.assertEqual(len(json.loads((self.w/'tasks.json').read_text())['tasks']),1)
    def test_interrupted_unregistered_start_is_not_replayed(self):
        with patch.object(run.threading.Thread,'start') as launch:
            r=run.start(self.w,self.body())
        with pm.records(self.w) as data:data['tickets'][r['ticket_id']]['automatic']['started_at']=0
        observed=run.status(self.w,{'ticket_id':r['ticket_id']})
        self.assertEqual(observed['state'],'unknown')
        self.assertIn('interrupted',observed['message'])
        self.assertEqual(launch.call_count,1)
        with self.assertRaises(ValueError):run.start(self.w,self.body())

    def fake_execute(self,w,spec,revision):
        self.spec=spec
        with records(w/'tasks.json',revision) as data:
            register(data,dict(task_id=spec['task_id'],attempt_id=spec['attempt_id'],dispatch_id=spec['dispatch_id'],provider='codex',agent_id='codex-cli',display_name='Codex',title=spec['title'],goal=spec['goal'],acceptance=spec['acceptance'],authorization=spec['authorization'],input_version='test',output_instructions='Return JSON',method='Unit fixture'))
            task=next(t for t in data['tasks'] if t['id']==spec['task_id']);a=active(task)
            with pm.records(w) as state:ticket=next(t for t in state['tickets'].values() if t.get('automatic',{}).get('task_id')==spec['task_id'])
            proposal={'ticket_id':ticket['id'],'kind':'file-organization','operations':[{'source':x['relative_path'],'destination':'Sorted/'+x['relative_path'],'reason':'Test fixture only'} for x in ticket['materials']]}
            payload=canonical(proposal);dest=w/'inbox'/spec['task_id']/(digest(payload)+'.txt');dest.parent.mkdir(parents=True);dest.write_bytes(payload)
            a['phase']='reported_complete';a['artifacts']=[{'path':str(dest.relative_to(w)),'sha256':digest(payload),'size':len(payload),'version':'test'}]
        return {'task_id':spec['task_id'],'result':'reserved'}
    def launched(self):
        with patch('workspace_entry.runtime',return_value={'billing':'ChatGPT subscription','executable':'test'}),patch('codex_cli.execute',side_effect=self.fake_execute):
            return run.start(self.w,self.body(),background=False)
    def test_verified_native_result_automatically_becomes_editable_plan(self):
        r=self.launched()
        with patch('codex_cli.collect'):
            result=run.status(self.w,{'ticket_id':r['ticket_id']})
            again=run.status(self.w,{'ticket_id':r['ticket_id']})
        self.assertEqual(result['state'],'ready');self.assertEqual(result['preview_id'],again['preview_id'])
        self.assertTrue((self.p/'brief.md').exists());self.assertFalse((self.p/'Sorted').exists())
        with pm.records(self.w) as data:self.assertEqual(len(data['previews']),1)
        task=next(t for t in json.loads((self.w/'tasks.json').read_text())['tasks'] if t['id']==result['task_id'])
        self.assertTrue(task['material_refs']);self.assertTrue(task['review_delivery']['artifacts'])
    def test_tampered_native_result_is_not_imported(self):
        r=self.launched();next((self.w/'inbox'/r['task_id']).glob('*.txt')).write_text('{}')
        with patch('codex_cli.collect'):result=run.status(self.w,{'ticket_id':r['ticket_id']})
        self.assertEqual(result['state'],'failed');self.assertIn('changed',result['message'])
        with pm.records(self.w) as data:self.assertEqual(data['previews'],{})
    def test_uncertain_dispatch_is_not_automatically_repeated(self):
        with patch('workspace_entry.runtime',return_value={'billing':'ChatGPT subscription','executable':'test'}),patch('codex_cli.execute',side_effect=OSError('lost dispatch response')) as execute:
            r=run.start(self.w,self.body(),background=False)
        self.assertEqual(run.status(self.w,{'ticket_id':r['ticket_id']})['state'],'unknown')
        with self.assertRaises(ValueError):run.start(self.w,self.body())
        self.assertEqual(execute.call_count,1)

if __name__=='__main__':unittest.main()
