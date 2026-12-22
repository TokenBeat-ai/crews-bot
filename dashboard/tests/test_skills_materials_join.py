"""Deterministic integration coverage, separate from the recorded live Agent demo."""
import copy
import json
from pathlib import Path
import unittest
import test_project_materials as fixtures
from execution_records import digest
import project_materials as materials
import business_skills as skills
from deliver_task import deliver

class SkillsMaterialsJoin(unittest.TestCase):
    setUp=fixtures.MaterialsTest.setUp

    def test_two_tasks_reuse_method_and_preserve_old_references_and_deliveries(self):
        method=self.w/'method.md';method.write_text('# Method\nRead selected brief, cite facts, deliver outline.\n')
        (self.w/'workflows.json').write_text(json.dumps([{'id':'WF-BUSINESS-001','name':'Fictional method','purpose':'Outline','category':'Business','path':str(method),'availability':'not_checked'}]))
        data=json.loads((self.w/'tasks.json').read_text());second=copy.deepcopy(data['tasks'][0]);second['id']='second';data['tasks'].append(second);(self.w/'tasks.json').write_text(json.dumps(data))
        (self.p/'second.md').write_text('Different fictional campaign')
        tickets=[]
        for tid,name in [('demo','brief.md'),('second','second.md')]:
            t=materials.prepare(self.w,{'project_id':self.project['id'],'materials':[name],'workflow_id':'WF-BUSINESS-001'})['ticket'];tickets.append(t)
            materials.link(self.w,t['id'],tid,digest((self.w/'tasks.json').read_bytes()))
            f=self.root/(tid+'.md');f.write_text('Test-only output for '+name)
            deliver(self.w,tid,[f],'Deterministic integration fixture, not live Agent evidence')
        before=json.loads((self.w/'tasks.json').read_text())
        self.assertEqual(tickets[0]['file_scope']['method_ref'],tickets[1]['file_scope']['method_ref'])
        self.assertNotEqual(tickets[0]['materials'],tickets[1]['materials'])
        edit=skills.edit_existing(self.w,{'workflow_id':'WF-BUSINESS-001'})
        reviewed=skills.review(self.w,{'draft_id':edit['id'],'proposal':{**edit['proposal'],'markdown':'# Updated method\nCheck citations twice.\n'}})
        skills.save(self.w,{'draft_id':edit['id'],'review_sha256':reviewed['review_sha256'],'confirmed':True})
        self.assertEqual(before,json.loads((self.w/'tasks.json').read_text()))
        self.assertEqual(materials.view(self.w,self.project['id'])['task_ids'],['demo','second'])
        for t in before['tasks']:
            self.assertEqual(t['status'],'review');self.assertFalse(t.get('review_acceptance'))
            for artifact in t['review_delivery']['artifacts']:
                self.assertEqual(digest((self.w/artifact['path']).read_bytes()),artifact['sha256'])
        with self.assertRaisesRegex(ValueError,'changed'):skills.preflight(self.w,{'ticket_id':tickets[0]['id']})
