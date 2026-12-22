import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_folders import action
import native_folders as nf


class NativeFolders(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.w=Path(temp.name).resolve()
        for k in ('cc','cx','shared'):
            (self.w/k).mkdir()
        self.p=str(self.w/'shared')
        env=patch.dict(os.environ,CLAUDE_CONFIG_DIR=str(self.w/'cc'),CODEX_HOME=str(self.w/'cx'),
                       CREWS_NATIVE_FOLDER_CONTROLS='1',CREWS_FOLDER_SOURCE=str(self.w))
        env.start()
        self.addCleanup(env.stop)
        action(self.w,dict(action='folder-save',agents=['codex'],path=self.p))

    def request(self,a,on=True):
        matrix=action(self.w,{'action':'folder-matrix'})
        return dict(action='folder-native',agent=a,path=self.p,confirmed=True,checked=on,
                    revision=matrix['native'][a]['revision'])

    def test_roundtrip(self):
        for a in nf.TARGETS:
            p=nf.read(a)[0]
            initial=(b'# comment\n[projects."x"]\ntrust_level="trusted"\n' if a=='codex' else
                     b'{\n  "env": {\n    "TOKEN": "private-fixture"\n  }\n}\n')
            p.write_bytes(initial)
            req=self.request(a)
            action(self.w,req)
            self.assertEqual(nf.read(a)[3],[self.p])
            with self.assertRaises(ValueError):
                action(self.w,req)
            result=action(self.w,dict(action='folder-matrix'))
            self.assertNotIn('private-fixture',json.dumps(result))
            self.assertEqual(result['folders'][0]['native'][a],'managed')
            action(self.w,self.request(a,False))
            self.assertEqual(p.read_bytes(),initial)

    def test_existing_not_removed(self):
        for a in nf.TARGETS:
            path=nf.read(a)[0]
            other=str(self.w/'existing')
            path.write_text(('[sandbox_workspace_write]\nwritable_roots = '+json.dumps([other])+'\n')
                 if a=='codex' else json.dumps({'permissions':{'additionalDirectories':[other]}}))
            with self.assertRaises(ValueError):
                action(self.w,dict(self.request(a,False),path=other))
            action(self.w,self.request(a))
            action(self.w,self.request(a,False))
            self.assertEqual(nf.read(a)[3],[other])

    def test_reject(self):
        req=self.request('claude_code')
        for update in [dict(agent='grok_bot'),dict(confirmed=False),dict(path='/'),dict(revision='stale')]:
            with self.assertRaises(ValueError):
                action(self.w,dict(req,**update))
        with patch.dict(os.environ,CREWS_NATIVE_FOLDER_CONTROLS='0'):
            with self.assertRaises(ValueError):
                action(self.w,req)
        self.assertFalse(nf.read('claude_code')[0].exists())

    def test_absent_file(self):
        for a in nf.TARGETS:
            action(self.w,self.request(a))
            action(self.w,self.request(a,False))
            self.assertFalse(nf.read(a)[0].exists())

    def test_external_change(self):
        a='claude_code'
        path=nf.read(a)[0]
        req=self.request(a)
        path.write_text('{"permissions":{"allow":[]}}')
        with self.assertRaises(ValueError):
            action(self.w,req)
        self.assertEqual(path.read_text(),'{"permissions":{"allow":[]}}')
        path.write_text('{')
        self.assertTrue(action(self.w,{'action':'folder-matrix'})['native'][a]['error'])

    def test_failed_receipt_rolls_back(self):
        req=self.request('codex')
        with patch('project_materials.atomic',side_effect=OSError('failed')):
            with self.assertRaises(OSError):
                action(self.w,req)
        self.assertFalse(nf.read('codex')[0].exists())

    def test_listing_does_not_assign(self):
        extra=self.w/'another'
        extra.mkdir()
        row=action(self.w,dict(action='folder-list-add',path=str(extra)))['folders'][-1]
        self.assertEqual(row['agents'],[])
        self.assertFalse(nf.read('claude_code')[0].exists())

    def test_default_folders_first_and_device_scope(self):
        import platform
        from datetime import datetime
        self.enterContext(patch('folder_discovery.Path.home',return_value=self.w))
        base=self.w/'Documents'
        base.mkdir()
        (base/'Codex').mkdir()
        first=base/'ClaudeProjects'/'First'
        first.mkdir(parents=True)
        (self.w/'cc.json').write_text(json.dumps({'projects':{str(first):{'hasTrustDialogAccepted':True}}}))
        for name in ('workspace-tasks','claude-tasks','saved'):
            (self.w/name).mkdir()
        (self.w/'cx'/'.codex-global-state.json').write_text(json.dumps({
            'thread-workspace-root-hints':{'trial':str(base/'Codex')},
            'electron-saved-workspace-roots':[str(self.w/'saved')]}))
        def matrix():
            return action(self.w,{'action':'folder-matrix'})
        result=matrix()
        self.assertEqual([r['name'] for r in result['folders']],
                         ['Codex','ClaudeProjects','shared','saved'])
        self.assertEqual([r['default_owner'] for r in result['folders']],['codex','claude_code',None,None])
        for row in result['folders'][:2]:
            for agent in ('codex','claude_code'):
                req=dict(self.request(agent),path=row['root'])
                if agent==row['default_owner']:
                    for checked in (True,False):
                        with self.assertRaisesRegex(ValueError,'locked'):
                            action(self.w,dict(req,checked=checked))
                else:
                    action(self.w,req)
                    self.assertIn(row['root'],nf.read(agent)[3])
                    action(self.w,dict(self.request(agent,False),path=row['root']))
                    self.assertNotIn(row['root'],nf.read(agent)[3])
        self.assertFalse(result['grok_device'])
        self.assertNotIn('proof',result)
        record=self.w/'project-materials/grok-device.json'
        for mode in ('always','ask','never'):
            item=dict(device=platform.node(),mode=mode,checked=datetime.now().astimezone().isoformat())
            record.write_text(json.dumps(item))
            self.assertEqual(matrix()['grok_device']['mode'],mode)
        record.write_text(json.dumps(dict(item,device='unrelated-machine')))
        self.assertFalse(matrix()['grok_device'])

    def test_saved_project_catalog_and_finder(self):
        import sqlite3
        cx=self.w/'cx'
        with sqlite3.connect(cx/'state_5.sqlite') as db:
            db.execute('create table project_roots(path text)')
            db.execute('insert into project_roots values(?)',(self.p,))
        db.close()
        matrix=action(self.w,{'action':'folder-matrix'})
        self.assertEqual(matrix['folders'][0]['owners']['codex'],'Saved project')
        self.assertIsNone(matrix['folders'][0]['default_owner'])
        self.assertIsNone(matrix['local_read_checked'])
        with patch('sys.platform','darwin'), patch('subprocess.run') as run:
            action(self.w,{'action':'folder-open','path':self.p})
            self.assertEqual(run.call_args.args[0],['/usr/bin/open','-a','Finder',self.p])
            with self.assertRaises(ValueError):
                action(self.w,{'action':'folder-open','path':str(self.w)})
            self.assertEqual(run.call_count,1)
