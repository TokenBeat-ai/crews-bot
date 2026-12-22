import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import business_skills as skills
from execution_records import digest
from workflow_scope import resolve


class BusinessSkills(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.w = Path(self.tmp.name).resolve()
        (self.w/'workflows.json').write_text('[]')
        (self.w/'tasks.json').write_text('{"tasks": []}')

    def draft(self, name='Fictional Agency Brief'):
        req = skills.prepare(self.w, {'requirements': 'Turn a fictional agency brief into an evidence-based outline'})['request']
        proposal = dict(request_id=req['id'], name=name, purpose='Write an outline', inputs='Brief; product facts', steps='Read; cite; verify', outputs='Outline with citations', unresolved='TBD: audience', markdown='# Agency outline\n\n## Purpose\nWrite an outline\n\n## Inputs\nBrief\n\n## Steps\nRead, cite, verify\n\n## Outputs\nOutline\n')
        raw = json.dumps(proposal).encode(); (self.w/'skill-draft.json').write_bytes(raw)
        (self.w/'tasks.json').write_text(json.dumps({'tasks':[{'id':'authoring','review_delivery':{'artifacts':[{'name':'skill-draft.json','path':'skill-draft.json','sha256':digest(raw)}]}}]}))
        d = skills.import_delivery(self.w, {'request_id':req['id'],'task_id':'authoring'})
        return skills.review(self.w, {'draft_id':d['id'],'proposal':d['proposal']})

    def save(self, d):
        return skills.save(self.w, {'draft_id':d['id'],'review_sha256':d['review_sha256'],'confirmed':True})

    def test_direct_generation_is_idempotent_and_verified(self):
        import uuid
        body={'operation_id':str(uuid.uuid4()),'requirements':'Fictional agency: turn prior briefs into a repeatable workflow'}
        with patch('workspace_entry.runtime',return_value={'mode':'test'}), patch('master_chat.dispatch_adapter') as dispatch:
            result=skills.generate(self.w,body)
            self.assertEqual(skills.generate(self.w,body),result)
            self.assertEqual(dispatch.call_count,1)
            scope=dispatch.call_args.args[1]['file_scope']
            self.assertEqual(scope['output_files'],[])
            self.assertIn('workflow-authoring',Path(scope['context'][-1]['path']).read_text())
        rid=result['request_id'];proposal=dict(request_id=rid,name='Draft',purpose='Outline',inputs='Brief',steps='Read and outline',outputs='Outline',unresolved='None',markdown='# Draft\nRead and outline.')
        raw=json.dumps(proposal).encode();(self.w/'result.txt').write_bytes(raw)
        manifest={'path':'result.txt','sha256':digest(raw),'source':'executor_report'}
        (self.w/'tasks.json').write_text(json.dumps({'tasks':[{'id':'local-'+body['operation_id'],'execution':{'attempts':[{'phase':'reported_complete','artifacts':[manifest]}]}}]}))
        with patch('codex_cli.collect'):
            d=skills.generation_status(self.w,{'request_id':rid})
            self.assertEqual(d['state'],'draft')
            self.assertEqual(skills.generation_status(self.w,{'request_id':rid})['draft']['id'],d['draft']['id'])
        self.assertEqual((self.w/'workflows.json').read_text(),'[]')

    def test_unknown_generation_keeps_observing_same_attempt(self):
        import uuid
        body={'operation_id':str(uuid.uuid4()),'requirements':'Draft a concise meeting workflow'}
        with patch('workspace_entry.runtime',return_value={'mode':'test'}), patch('master_chat.dispatch_adapter'):
            result=skills.generate(self.w,body)
        (self.w/'tasks.json').write_text(json.dumps({'tasks':[{'id':'local-'+body['operation_id'],'execution':{'attempts':[{'phase':'unknown','artifacts':[]}]}}]}))
        with patch('codex_cli.collect'), patch('master_chat.dispatch_adapter') as dispatch:
            state=skills.generation_status(self.w,result)
            self.assertEqual(state['state'],'working')
            self.assertIn('same Agent run',state['message'])
            dispatch.assert_not_called()

    def test_import_file_requires_review_and_preserves_source(self):
        source=self.w/'existing.md';source.write_text('# Existing workflow\n\nRead inputs, write summary.\n')
        before=source.read_bytes();d=skills.import_method(self.w,{'path':str(source)})
        self.assertEqual((self.w/'workflows.json').read_text(),'[]')
        d=skills.review(self.w,{'draft_id':d['id'],'proposal':{**d['proposal'],'purpose':'Summarize inputs'}})
        saved=self.save(d)
        self.assertEqual(source.read_bytes(),before)
        self.assertTrue(Path(saved['path']).read_bytes().endswith(before))
        self.assertEqual(json.loads((self.w/'workflows.json').read_text())[0]['source'],'imported')

    def test_available_drafts_are_verified_and_exclude_saved(self):
        d=self.draft()
        self.assertEqual(len(skills.view(self.w)['deliveries']),1)
        self.save(d)
        self.assertEqual(skills.view(self.w)['deliveries'],[])

    def test_save_idempotent_and_not_ready_or_dispatched(self):
        d=self.draft(); tasks=(self.w/'tasks.json').read_bytes(); a=self.save(d); self.assertEqual(self.save(d),a)
        rows=json.loads((self.w/'workflows.json').read_text()); self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['availability'],'not_checked');self.assertNotIn('tested_at',rows[0]);self.assertEqual((self.w/'tasks.json').read_bytes(),tasks)
        self.assertEqual(a['method_sha256'],digest(Path(a['path']).read_bytes()))

    def test_cancel_leaves_registry_unchanged(self):
        d=self.draft(); before=(self.w/'workflows.json').read_bytes();skills.cancel(self.w,{'draft_id':d['id']})
        with self.assertRaises(ValueError):self.save(d)
        self.assertEqual((self.w/'workflows.json').read_bytes(),before);self.assertFalse(Path(d['path']).exists())

    def test_requires_verified_agent_delivery(self):
        req=skills.prepare(self.w,{'requirements':'Draft a method'})['request']
        (self.w/'tasks.json').write_text('{"tasks":[{"id":"a"}]}')
        with self.assertRaisesRegex(ValueError,'No verified'):skills.import_delivery(self.w,{'request_id':req['id'],'task_id':'a'})
        d=self.draft();(self.w/'skill-draft.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'changed'):skills.import_delivery(self.w,{'request_id':d['request_id'],'task_id':'authoring'})

    def test_duplicate_name_and_registry_conflict(self):
        d=self.draft();self.save(d)
        with self.assertRaisesRegex(ValueError,'name exists'):self.draft()
        d=self.draft('Other');(self.w/'workflows.json').write_text((self.w/'workflows.json').read_text()+' ')
        with self.assertRaisesRegex(ValueError,'changed'):self.save(d)

    def test_update_conflict_and_backup(self):
        d=self.draft();saved=self.save(d);path=Path(saved['path'])
        edit=skills.edit_existing(self.w,{'workflow_id':saved['workflow_id']});proposal={**edit['proposal'],'markdown':edit['proposal']['markdown']+'\nNew requirement.\n'}
        reviewed=skills.review(self.w,{'draft_id':edit['id'],'proposal':proposal});old=path.read_text();saved2=self.save(reviewed)
        self.assertEqual(json.loads(Path(saved2['backup']).read_text())['method'],old)
        edit=skills.edit_existing(self.w,{'workflow_id':saved['workflow_id']});reviewed=skills.review(self.w,{'draft_id':edit['id'],'proposal':edit['proposal']});path.write_text('External edit')
        with self.assertRaisesRegex(ValueError,'changed'):self.save(reviewed)
        self.assertEqual(path.read_text(),'External edit')

    def test_method_reference_is_frozen(self):
        saved=self.save(self.draft()); scope=resolve(self.w,{'workflow_id':saved['workflow_id']},'')
        first=dict(scope['method_ref']);Path(saved['path']).write_text('new method')
        second=resolve(self.w,{'workflow_id':saved['workflow_id']},'')
        self.assertEqual(first['id'],second['method_ref']['id']);self.assertNotEqual(first['sha256'],second['method_ref']['sha256']);self.assertEqual(scope['method_ref'],first)

    def test_personal_registry_preserves_index_and_other_metadata(self):
        index=self.w/'index.md';index.write_text('# Personal methods\n');(self.w/'workflows.json').write_text(json.dumps({'scope':'personal','index_path':str(index),'custom':'retain','overrides':[]}))
        self.save(self.draft());cfg=json.loads((self.w/'workflows.json').read_text());self.assertEqual(cfg['custom'],'retain');self.assertEqual(index.read_text(),'# Personal methods\n')
        self.assertEqual(len(skills.view(self.w)['methods']),1)

    def test_failed_registry_write_restores_method(self):
        d=self.draft();real=skills.atomic
        def fail(path,raw):
            if path.name=='workflows.json':raise OSError('disk failure')
            real(path,raw)
        with patch.object(skills,'atomic',side_effect=fail),self.assertRaises(OSError):self.save(d)
        self.assertFalse(Path(d['path']).exists());self.assertEqual((self.w/'workflows.json').read_text(),'[]')
        self.save(d)

    def test_crash_after_files_before_metadata_is_recovered(self):
        d=self.draft();real=skills.atomic
        def fail(path,raw):
            if path.name=='state.json' and any(d['state']=='saved' for d in json.loads(raw)['drafts'].values()):raise OSError('crash before metadata')
            real(path,raw)
        with patch.object(skills,'atomic',side_effect=fail),self.assertRaises(OSError):self.save(d)
        raw=(self.w/'workflows.json').read_bytes();saved=self.save(d)
        self.assertTrue(saved['recovered']);self.assertEqual((self.w/'workflows.json').read_bytes(),raw)
        self.assertEqual(len(json.loads(raw)),1)

    def test_cancelled_import_cannot_write_and_method_context_limits(self):
        d=self.draft();saved=self.save(d)
        paths=[]
        for n in range(10):
            p=self.w/('source'+str(n)+'.md');p.write_text('fact');paths.append(str(p))
        with self.assertRaisesRegex(ValueError,'including the workflow'):
            resolve(self.w,{'workflow_id':saved['workflow_id'],'context_files':paths},' '.join('<'+p+'>' for p in paths))

    def test_personal_index_changes_require_fresh_preview(self):
        index=self.w/'index.md';index.write_text('# Methods\n')
        (self.w/'workflows.json').write_text(json.dumps({'scope':'personal','index_path':str(index),'overrides':[]}))
        d=self.draft();source=self.w/'external.md';source.write_text('external method')
        index.write_text('| WF-OTHER-001 | Other | Other | Other name | Other purpose | [Method](<'+str(source)+'>) |\n')
        with self.assertRaisesRegex(ValueError,'changed'):self.save(d)
        self.assertFalse(Path(d['path']).exists())

    def test_preflight_keeps_unverified_output_and_executor_explicit(self):
        saved=self.save(self.draft());r=skills.preflight(self.w,{'workflow_id':saved['workflow_id']})
        self.assertIn('TBD',r['output_location']);self.assertIn('not checked',r['executor']);self.assertIn('TBD',r['requirements']['unresolved'])

    def test_input_limits_and_missing_source(self):
        with self.assertRaises((ValueError, OSError)):skills.prepare(self.w,{'context_files':['/missing.md']})
        files=[]
        for n in range(11):
            p=self.w/(str(n)+'.md');p.write_text('facts');files.append(str(p))
        with self.assertRaises(ValueError):skills.prepare(self.w,{'context_files':files})

if __name__=='__main__':unittest.main()
