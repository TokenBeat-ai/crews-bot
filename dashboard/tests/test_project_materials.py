import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import project_materials as pm
from execution_records import digest
from deliver_task import deliver


class MaterialsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve(); self.w = self.root/'workspace'; self.w.mkdir()
        self.p = self.root/'fictional-brand'; self.p.mkdir()
        (self.p/'brief.md').write_text('# Fictional brief\nLaunch a reusable cup.\n')
        (self.p/'README.md').write_text('User owned README. Preserve exactly.\n')
        (self.w/'tasks.json').write_text(json.dumps({'tasks':[{'id':'demo','title':'Fictional material organization','status':'running','next':'Prepare index','verified_at':'','evidence':'Isolated test','is_example':True}]}))
        (self.w/'workflows.json').write_text('[]')
        self.project = pm.select(self.w, {'path':str(self.p),'confirmed':True})

    def prepare(self):
        return pm.prepare(self.w, {'project_id':self.project['id'],'materials':['brief.md'],'mode':'organize'})['ticket']

    def proposal(self):
        t = self.prepare()
        pm.link(self.w,t['id'],'demo',digest((self.w/'tasks.json').read_bytes()))
        p = self.root/'materials-proposal.json'; p.write_text(json.dumps({'ticket_id':t['id'],'markdown':'# Fictional project\n\n- Brief: brief.md\n\nMissing: launch date.\n'}))
        deliver(self.w,'demo',[p],'Isolated fixture, not a live Agent trial')
        d = pm.preview(self.w, {'ticket_id':t['id'],'task_id':'demo'})
        return pm.review_edit(self.w, {'preview_id':d['id'],'markdown':d['markdown']})

    def confirm(self,d):
        return pm.confirm(self.w, {'preview_id':d['id'],'review_sha256':d['review_sha256'],'confirmed':True})

    def test_scope_and_no_project_writes(self):
        before={p.name:p.read_bytes() for p in self.p.iterdir()}
        t=self.prepare();self.assertIn('scope',pm.prepare(self.w,{'project_id':self.project['id'],'materials':['brief.md']})['prompt'])
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.p.iterdir()})
        self.assertEqual(t['materials'][0]['relative_path'],'brief.md')

    def test_cancel_and_explicit_confirmation(self):
        d=self.proposal()
        with self.assertRaises(ValueError):pm.confirm(self.w,{'preview_id':d['id']})
        pm.cancel(self.w,{'preview_id':d['id']})
        with self.assertRaises(ValueError):self.confirm(d)
        self.assertFalse((self.p/pm.INDEX).exists())

    def test_confirm_repeat_and_readme_preserved(self):
        d=self.proposal();before=(self.p/'README.md').read_bytes()
        self.confirm(d);stamp=(self.p/pm.INDEX).stat().st_mtime_ns;self.confirm(d)
        self.assertEqual(stamp,(self.p/pm.INDEX).stat().st_mtime_ns)
        self.assertEqual(before,(self.p/'README.md').read_bytes())
        self.assertEqual(pm.view(self.w,self.project['id'])['task_ids'],['demo'])
        tasks=json.loads((self.w/'tasks.json').read_text());self.assertEqual(tasks['tasks'][0]['status'],'review')
        self.assertIn('pf-folder-title',(self.w/'dashboard.html').read_text())

    def test_existing_index_backup(self):
        (self.p/pm.INDEX).write_text(pm.MARKER+'Previous index\n')
        d=self.proposal();r=self.confirm(d)
        self.assertEqual(Path(r['backup']).read_text(),pm.MARKER+'Previous index\n')

    def test_unmanaged_index_protected(self):
        (self.p/pm.INDEX).write_text('User owned')
        with self.assertRaisesRegex(ValueError,'unmanaged'):self.proposal()
        self.assertEqual((self.p/pm.INDEX).read_text(),'User owned')

    def test_concurrent_edit_requires_new_preview(self):
        (self.p/pm.INDEX).write_text(pm.MARKER+'old')
        d=self.proposal();(self.p/pm.INDEX).write_text(pm.MARKER+'new user edit')
        with self.assertRaisesRegex(ValueError,'changed'):self.confirm(d)
        self.assertEqual((self.p/pm.INDEX).read_text(),pm.MARKER+'new user edit')

    def test_write_failure_and_retry(self):
        (self.p/pm.INDEX).write_text(pm.MARKER+'old')
        d=self.proposal();replace=os.replace
        def fail(src,dst,*a,**kw):
            if dst==pm.INDEX:raise OSError('simulated disk failure')
            return replace(src,dst,*a,**kw)
        with patch('project_materials.os.replace',side_effect=fail):
            with self.assertRaises(OSError):self.confirm(d)
        self.assertEqual((self.p/pm.INDEX).read_text(),pm.MARKER+'old')
        self.assertTrue((pm.location(self.w)/(d['id']+'.before.md')).exists())
        self.confirm(d)

    def test_crash_after_write_recovers_without_rewrite(self):
        d=self.proposal();atomic=pm.atomic
        def fail(path,raw):
            if path.name=='state.json' and b'"state": "written"' in raw:raise OSError('metadata write failure')
            return atomic(path,raw)
        with patch('project_materials.atomic',side_effect=fail):
            with self.assertRaises(OSError):self.confirm(d)
        stamp=(self.p/pm.INDEX).stat().st_mtime_ns;r=self.confirm(d)
        self.assertTrue(r['recovered']);self.assertEqual(stamp,(self.p/pm.INDEX).stat().st_mtime_ns)

    def test_missing_outside_symlink_and_changed_inputs(self):
        (self.p/'link.md').symlink_to(self.p/'brief.md')
        for name in ['../outside.md','/etc/passwd','link.md','missing.md']:
            with self.assertRaises((ValueError,OSError)):pm.open_material(self.w,self.project['id'],name)
        d=self.proposal();(self.p/'brief.md').write_text('Changed')
        with self.assertRaisesRegex(ValueError,'changed'):self.confirm(d)

    def test_subfolder_scope_and_empty(self):
        (self.p/'sub').mkdir();(self.p/'sub'/'extra.md').write_text('Extra')
        with self.assertRaises(ValueError):pm.open_material(self.w,self.project['id'],'sub/extra.md')
        p=pm.select(self.w,{'path':str(self.p),'recursive':True,'confirmed':True})
        self.assertEqual(pm.open_material(self.w,p['id'],'sub/extra.md'),b'Extra')
        empty=self.root/'empty';empty.mkdir();self.assertEqual(pm.select(self.w,{'path':str(empty),'confirmed':True})['files'],[])

    def test_limits_and_format(self):
        for i in range(11):(self.p/f'{i}.txt').write_text('a')
        with self.assertRaises(ValueError):pm.prepare(self.w,{'project_id':self.project['id'],'materials':[f'{i}.txt' for i in range(11)]})
        (self.p/'big.txt').write_text('x'*100001)
        with self.assertRaises(ValueError):pm.prepare(self.w,{'project_id':self.project['id'],'materials':['big.txt']})
        (self.p/'bad.txt').write_bytes(b'\xff')
        with self.assertRaises(ValueError):pm.prepare(self.w,{'project_id':self.project['id'],'materials':['bad.txt']})

    def test_stale_revision_and_reference_survives_content_change(self):
        t=self.prepare()
        with self.assertRaisesRegex(ValueError,'revision'):pm.link(self.w,t['id'],'demo','stale')
        pm.link(self.w,t['id'],'demo',digest((self.w/'tasks.json').read_bytes()))
        saved=json.loads((self.w/'tasks.json').read_text())['tasks'][0]['material_refs']
        (self.p/'brief.md').write_text('changed later')
        self.assertEqual(saved,json.loads((self.w/'tasks.json').read_text())['tasks'][0]['material_refs'])

    def test_no_arbitrary_proposal_or_changed_delivery(self):
        t=self.prepare()
        with self.assertRaises(ValueError):pm.preview(self.w,{'ticket_id':t['id'],'task_id':'demo'})
        d=self.proposal();(self.w/d['source']['path']).write_text('{}')
        with self.assertRaisesRegex(ValueError,'delivery changed'):pm.preview(self.w,{'ticket_id':d['ticket_id'],'task_id':'demo'})

    def test_review_required_after_edit(self):
        d=self.proposal()
        newer=pm.review_edit(self.w,{'preview_id':d['id'],'markdown':'Edited by user'})
        with self.assertRaises(ValueError):self.confirm(d)
        self.confirm(newer)
        self.assertIn('Edited by user',(self.p/pm.INDEX).read_text())

    # Extra boundaries specific to resumable preparation and selected method inputs.
    def test_saved_preparation_and_readonly_refresh(self):
        t=self.prepare();r=pm.action(self.w,{'action':'preparation','ticket_id':t['id']})
        self.assertEqual(r['ticket']['id'],t['id']);self.assertIn('Classify',r['prompt'])
        path=pm.location(self.w)/'state.json';stamp=path.stat().st_mtime_ns
        pm.view(self.w,self.project['id']);self.assertEqual(stamp,path.stat().st_mtime_ns)

    def test_workflow_counts_toward_input_limit_and_fingerprint(self):
        method=self.root/'method.md';method.write_text('Follow this method.')
        (self.w/'workflows.json').write_text(json.dumps([{'id':'WF-TEST-099','name':'Test','purpose':'Test','path':str(method),'category':'Test'}]))
        for i in range(10):(self.p/f'{i}.txt').write_text('a')
        with self.assertRaisesRegex(ValueError,'ten input'):pm.prepare(self.w,{'project_id':self.project['id'],'materials':[f'{i}.txt' for i in range(10)],'workflow_id':'WF-TEST-099'})
        t=pm.prepare(self.w,{'project_id':self.project['id'],'materials':['brief.md'],'workflow_id':'WF-TEST-099'})['ticket']
        self.assertEqual(t['file_scope']['context'][0]['sha256'],digest(method.read_bytes()))
        method.write_text('New method')
        with self.assertRaisesRegex(ValueError,'changed'):pm.verify_ticket(t)

    def test_private_file_open_and_replaced_root(self):
        (self.p/'secret.md').write_text('excluded')
        with self.assertRaisesRegex(ValueError,'Private'):pm.open_material(self.w,self.project['id'],'secret.md')
        self.p.rename(self.root/'moved');self.p.mkdir()
        with self.assertRaisesRegex(ValueError,'identity'):pm.open_material(self.w,self.project['id'],'brief.md')

    def test_two_tasks_retain_independent_references(self):
        first=self.prepare();pm.link(self.w,first['id'],'demo',digest((self.w/'tasks.json').read_bytes()))
        data=json.loads((self.w/'tasks.json').read_text());data['tasks'].append({'id':'next','title':'Next','status':'waiting','next':'','verified_at':'','evidence':''});(self.w/'tasks.json').write_text(json.dumps(data))
        with self.assertRaises(ValueError):pm.link(self.w,first['id'],'next',digest((self.w/'tasks.json').read_bytes()))
        second=pm.prepare(self.w,{'project_id':self.project['id'],'materials':['README.md']})['ticket'];pm.link(self.w,second['id'],'next',digest((self.w/'tasks.json').read_bytes()))
        self.assertEqual(pm.view(self.w,self.project['id'])['task_ids'],['demo','next'])

if __name__=='__main__':unittest.main()
