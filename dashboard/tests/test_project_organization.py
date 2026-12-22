import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import project_materials as pm
import project_organization as org
from execution_records import digest
from deliver_task import deliver


class OrganizationTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve(); self.w = self.root/'workspace'; self.w.mkdir()
        self.p = self.root/'brand'; self.p.mkdir()
        (self.p/'brief.md').write_text('Fictional cup launch brief')
        (self.p/'products.csv').write_text('name,price\ncup,12\n')
        (self.p/'README.md').write_text('User README')
        (self.p/'reference.png').write_bytes(b'\x89PNG\r\n\x1a\nfixture')
        method=self.root/'method.md';method.write_text('Propose file locations; never change original files before confirmation.')
        (self.w/'workflows.json').write_text(json.dumps([{'id':'WF-TEST-099','name':'Organization test','purpose':'Test','path':str(method),'category':'Test'}]))
        (self.w/'tasks.json').write_text(json.dumps({'tasks':[{'id':'demo','title':'Organization test','status':'running','next':'Propose','verified_at':'','evidence':'test fixture'}]}))
        self.project = pm.select(self.w, {'path':str(self.p),'confirmed':True})

    def prepare(self,names=None):
        return pm.prepare(self.w,{'project_id':self.project['id'],'mode':'structure','workflow_id':'WF-TEST-099','materials':names or ['brief.md','products.csv','reference.png']})['ticket']

    def draft(self):
        t=self.prepare();pm.link(self.w,t['id'],'demo',digest((self.w/'tasks.json').read_bytes()))
        payload={'ticket_id':t['id'],'kind':'file-organization','operations':[{'source':'brief.md','destination':'Requirements/brief.md','reason':'Requirements'},{'source':'products.csv','destination':'Product/products.csv','reason':'Product table'},{'source':'reference.png','destination':'References/example.png','reason':'Rename explicitly'}]}
        path=self.root/'materials-proposal.json';path.write_text(json.dumps(payload))
        deliver(self.w,'demo',[path],'Unit test fixture, not an Agent trial')
        d=org.preview(self.w,{'ticket_id':t['id'],'task_id':'demo'})
        return org.review(self.w,{'preview_id':d['id'],'operations':d['operations']})

    def run_plan(self,d,restore=False):
        return org.execute(self.w,{'preview_id':d['id'],'review_sha256':d['review_sha256'],'confirmed':True},restore=restore)

    def test_plan_confirm_preserves_bytes_and_downstream_paths(self):
        before={f.name:f.read_bytes() for f in self.p.iterdir()};d=self.draft()
        self.assertEqual(before,{f.name:f.read_bytes() for f in self.p.iterdir()})
        r=self.run_plan(d);self.assertEqual(r['state'],'organized')
        for o in d['operations']:self.assertEqual((self.p/o['destination']).read_bytes(),before[o['source']])
        self.assertEqual((self.p/'README.md').read_bytes(),before['README.md'])
        listing=pm.view(self.w,self.project['id'])
        self.assertIn('Requirements/brief.md',[f['relative_path'] for f in listing['files']])
        self.assertEqual(pm.open_material(self.w,self.project['id'],'Requirements/brief.md'),before['brief.md'])
        t=pm.prepare(self.w,{'project_id':self.project['id'],'materials':['Requirements/brief.md'],'workflow_id':'WF-TEST-099'})['ticket']
        self.assertTrue(t['materials'][0]['path'].endswith('/Requirements/brief.md'))
        stamp=(self.p/'Requirements/brief.md').stat().st_mtime_ns
        self.run_plan(d);self.assertEqual((self.p/'Requirements/brief.md').stat().st_mtime_ns,stamp)
        r=self.run_plan(d,True);self.assertEqual(r['state'],'restored')
        self.assertEqual(before,{f.name:f.read_bytes() for f in self.p.iterdir()})
        self.assertEqual(self.run_plan(d,True)['state'],'restored')

    def test_no_workflow_no_confirmation_and_cancel(self):
        with self.assertRaisesRegex(ValueError,'workflow'):org.prepare(self.w,{'project_id':self.project['id'],'materials':['brief.md']})
        d=self.draft()
        with self.assertRaises(ValueError):org.execute(self.w,{'preview_id':d['id']})
        org.cancel(self.w,{'preview_id':d['id']})
        with self.assertRaisesRegex(ValueError,'cancelled'):self.run_plan(d)
        self.assertTrue((self.p/'brief.md').exists())

    def test_edited_plan_invalidates_old_confirmation(self):
        d=self.draft();ops=json.loads(json.dumps(d['operations']));ops[0]['destination']='Briefs/new-name.md'
        changed=org.review(self.w,{'preview_id':d['id'],'operations':ops})
        with self.assertRaisesRegex(ValueError,'Review'):self.run_plan(d)
        self.assertEqual(self.run_plan(changed)['state'],'organized')

    def test_reject_bad_plans(self):
        d=self.draft()
        for destination in ['../outside.md','/absolute.md','README.md','brief.md','folder/../bad.md','Hidden/.private.md','brief.md/nested.txt','Requirements/brief.md/child.txt']:
            ops=json.loads(json.dumps(d['operations']));ops[1]['destination']=destination
            with self.subTest(destination=destination):
                with self.assertRaises((ValueError,OSError)):org.review(self.w,{'preview_id':d['id'],'operations':ops})
        ops=d['operations'][:1]
        with self.assertRaises(ValueError):org.review(self.w,{'preview_id':d['id'],'operations':ops})
        ops=json.loads(json.dumps(d['operations']));ops[1]['destination']=ops[0]['destination'].lower()
        with self.assertRaises(ValueError):org.review(self.w,{'preview_id':d['id'],'operations':ops})

    def test_same_name_conflict_and_source_change_prevent_all_moves(self):
        d=self.draft();(self.p/'Product').mkdir();(self.p/'Product/products.csv').write_text('user newer file')
        with self.assertRaises((ValueError,OSError)):self.run_plan(d)
        self.assertTrue((self.p/'brief.md').exists())
        self.assertEqual((self.p/'Product/products.csv').read_text(),'user newer file')
        (self.p/'brief.md').write_text('changed')
        with self.assertRaisesRegex(ValueError,'changed'):self.run_plan(d)

    def test_symlinks_and_unselected_subfolder(self):
        outside=self.root/'outside';outside.mkdir();(outside/'no.txt').write_text('outside')
        (self.p/'Requirements').symlink_to(outside,target_is_directory=True)
        (self.p/'link.md').symlink_to(self.p/'brief.md')
        listing=pm.inventory(self.project);self.assertFalse(next(x for x in listing['files'] if x['relative_path']=='link.md')['organizable'])
        with self.assertRaises((ValueError,OSError)):self.draft()
        with self.assertRaises(ValueError):self.prepare(['Requirements/no.txt'])
        self.assertEqual((outside/'no.txt').read_text(),'outside')

    def test_failed_second_move_can_resume(self):
        d=self.draft();original=org.rename_exclusive;count=[0]
        def fail(*args):
            count[0]+=1
            if count[0]==2:raise OSError('simulated move failure')
            original(*args)
        with patch('project_organization.rename_exclusive',side_effect=fail):r=self.run_plan(d)
        self.assertEqual(r['state'],'failed');self.assertTrue((self.p/'Requirements/brief.md').exists());self.assertTrue((self.p/'products.csv').exists())
        self.assertEqual(self.run_plan(d)['state'],'organized')

    def test_partial_failure_can_restore(self):
        d=self.draft();original=org.rename_exclusive;count=[0]
        def fail(*args):
            count[0]+=1
            if count[0]==2:raise OSError('simulated move failure')
            original(*args)
        with patch('project_organization.rename_exclusive',side_effect=fail):self.run_plan(d)
        self.assertEqual(self.run_plan(d,True)['state'],'restored')
        self.assertTrue((self.p/'brief.md').exists());self.assertFalse((self.p/'Requirements').exists())

    def test_crash_after_rename_is_reconciled(self):
        d=self.draft();original=org.rename_exclusive
        def crash(*args):original(*args);raise KeyboardInterrupt('crash after atomic rename')
        with patch('project_organization.rename_exclusive',side_effect=crash):
            with self.assertRaises(KeyboardInterrupt):self.run_plan(d)
        self.assertEqual(org.current_receipt(self.w,d)['state'],'applying')
        self.assertEqual(org.current_receipt(self.w,d)['progress'][0],'organized')
        with self.assertRaises(ValueError):org.review(self.w,{'preview_id':d['id'],'operations':d['operations']})
        with self.assertRaises(ValueError):org.cancel(self.w,{'preview_id':d['id']})
        self.assertEqual(self.run_plan(d)['state'],'organized')

    def test_restore_refuses_newer_files(self):
        d=self.draft();self.run_plan(d);(self.p/'brief.md').write_text('new user file')
        r=self.run_plan(d,True);self.assertEqual(r['state'],'restore_failed')
        self.assertEqual((self.p/'brief.md').read_text(),'new user file');self.assertTrue((self.p/'Requirements/brief.md').exists())
        self.assertTrue((self.p/'Product/products.csv').exists())

    def test_rename_exclusive_keeps_racing_destination(self):
        d=self.draft();original=org.rename_exclusive
        def race(src_fd,src,dst_fd,dst):
            import os
            fd=os.open(dst,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600,dir_fd=dst_fd);os.write(fd,b'racing user file');os.close(fd)
            original(src_fd,src,dst_fd,dst)
        with patch('project_organization.rename_exclusive',side_effect=race):r=self.run_plan(d)
        self.assertEqual(r['state'],'failed');self.assertTrue((self.p/'brief.md').exists())
        self.assertEqual((self.p/'Requirements/brief.md').read_bytes(),b'racing user file')

    def test_metadata_failure_after_completion_recovers_tracking(self):
        d=self.draft();original=pm.atomic
        def fail(path, raw):
            if path.name=='state.json' and b'"state": "organized"' in raw: raise OSError('state commit failed')
            original(path,raw)
        with patch('project_materials.atomic',side_effect=fail):
            with self.assertRaises(OSError):self.run_plan(d)
        self.assertEqual(org.current_receipt(self.w,d)['state'],'organized')
        self.assertEqual(self.run_plan(d)['state'],'organized')
        self.assertIn('Requirements/brief.md',[r['relative_path'] for r in pm.view(self.w,self.project['id'])['files']])

    def test_binary_and_more_than_ten_structure_inputs(self):
        names=[]
        for i in range(12):
            name=f'file-{i}.docx';(self.p/name).write_bytes(b'binary fixture');names.append(name)
        t=self.prepare(names);self.assertEqual(len(t['materials']),12)
        self.assertEqual(len(t['file_scope']['context']),2)
        self.assertEqual(pm.open_material(self.w,self.project['id'],names[0]),b'binary fixture')

    def test_source_swapped_after_preflight_is_not_accepted(self):
        d=self.draft();original=org.rename_exclusive
        def swap(src_fd,src,dst_fd,dst):
            import os
            fd=os.open(src,os.O_WRONLY|os.O_TRUNC,dir_fd=src_fd);os.write(fd,b'concurrent edit');os.close(fd)
            original(src_fd,src,dst_fd,dst)
        with patch('project_organization.rename_exclusive',side_effect=swap):r=self.run_plan(d)
        self.assertEqual(r['state'],'failed')
        self.assertEqual((self.p/'Requirements/brief.md').read_bytes(),b'concurrent edit')
        self.assertEqual(self.run_plan(d,True)['state'],'restore_failed')

    def test_replaced_root_and_changed_delivery(self):
        d=self.draft();self.p.rename(self.root/'old');self.p.mkdir()
        with self.assertRaises(ValueError):self.run_plan(d)

    def test_unchanged_files_and_private_scope(self):
        (self.p/'secret.txt').write_text('not context')
        with self.assertRaises(ValueError):self.prepare(['secret.txt'])
        with self.assertRaises(ValueError):self.prepare(['README.md'])
        d=self.draft();ops=d['operations'];ops[0]['destination']=ops[0]['source']
        d=org.review(self.w,{'preview_id':d['id'],'operations':ops});self.assertEqual(self.run_plan(d)['state'],'organized')
        self.assertTrue((self.p/'brief.md').exists())

if __name__=='__main__':unittest.main()
