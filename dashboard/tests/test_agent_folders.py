import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import agent_folders as af
import project_materials as pm
import workflow_scope as ws


class SharedFolders(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.w = Path(temp.name).resolve()
        self.root = self.w / 'projects'
        self.root.mkdir()
        self.file = self.root / 'brief.md'
        self.file.write_text('Agency Aurora')
        self.save = dict(action='folder-save', path=str(self.root), agents=list(af.AGENTS))
        self.row = pm.action(self.w, self.save)['folders'][0]

    def scope(self, agent):
        return ws.resolve(self.w, {'provider':agent}, 'Review <@projects/brief.md>')

    def test_shared(self):
        scopes = [self.scope(agent) for agent in af.AGENTS]
        for scope in scopes:
            self.assertEqual(scope['context'], [ws.read_input(str(self.file))])
        self.assertIn(str(self.file), af.grok_instruction(self.w, scopes[-1]))
        self.file.write_text('Agency Aurora v2')
        with self.assertRaises(ValueError):
            af.grok_instruction(self.w, scopes[-1])
        self.assertNotEqual(scopes[0], self.scope('codex'))

    def test_edit(self):
        old = self.scope('grok_bot')
        with self.assertRaises(ValueError):
            pm.action(self.w, self.save)
        edit = dict(self.row, action='folder-save', agents=['codex'])
        new = pm.action(self.w, edit)['folders'][0]
        for fn in (lambda: pm.action(self.w, edit), lambda: self.scope('grok_bot'),
                   lambda: af.grok_instruction(self.w, old)):
            with self.assertRaises(ValueError):
                fn()
        self.assertEqual(pm.action(self.w, dict(new, action='folder-remove'))['folders'], [])
        self.assertTrue(self.file.exists())

    def test_limits(self):
        (self.root / 'link.md').symlink_to(self.file)
        for name in ('../brief.md', 'link.md', '/brief.md', '.hidden'):
            with self.assertRaises(ValueError):
                af.references(self.w, '<@projects/'+name+'>')
        self.root.rename(self.w/'old')
        self.root.mkdir()
        self.assertFalse(pm.action(self.w, {'action':'folder-list'})['folders'][0]['available'])

    def test_coordinator_grok_local_request_offline(self):
        import uuid
        from unittest.mock import patch
        from test_grok_cli import Fake, BOT
        from interactive_codex import mock_route
        from execution_records import digest, canonical
        import master_chat
        (self.w/'tasks.json').write_text('{"tasks":[]}')
        (self.w/'workflows.json').write_text('[]')
        master_chat.submit(self.w, dict(request_id=str(uuid.uuid4()), confirmed=True,
            text='[dispatch] [grok] Review <@projects/brief.md>',
            identity=digest(canonical(mock_route()))), mock=True, background=False)
        proposal = next(iter(master_chat.read(self.w)['proposals'].values()))
        client = Fake()
        with patch('grok_cli.Client', return_value=client), patch('grok_cli.publish'), \
                patch.object(client, 'rpc', wraps=client.rpc) as rpc:
            master_chat.confirm(self.w, dict(proposal_id=proposal['id'], confirmed=True,
                billing_confirmed=True, bot_id=BOT), mock=True,
                adapter=lambda w,p,route,mock,bot: master_chat.dispatch_adapter(w,p,route,bot=bot))
            sent = [c.args[1]['text'] for c in rpc.call_args_list if c.args[0]=='SendGrokBotUserMessage']
            self.assertEqual(len(sent), 1)
            self.assertIn(str(self.file), sent[0])
            self.assertIn('This computer', sent[0])
            self.assertNotIn('Agency Aurora', sent[0])

    def test_live_registry(self):
        import json
        from unittest.mock import patch
        with patch.dict('os.environ', {'CODEX_HOME':str(self.w),'CLAUDE_CONFIG_DIR':str(self.w),'CREWS_FOLDER_SOURCE':str(self.w)}):
            def matrix():
                return pm.action(self.w, {'action':'folder-matrix'})
            self.assertNotIn('studio', matrix()['agents'])
            (self.w/'agents.json').write_text(json.dumps({'studio':{'name':'Studio','folders':[str(self.root),str(self.w/'missing')]}}))
            (self.w/'.codex-global-state.json').write_text(json.dumps({'electron-saved-workspace-roots':[str(self.root)]}))
            rows = matrix()['folders']
            self.assertEqual(len(rows),2)
            project=next(r for r in rows if r['root']==str(self.root))
            self.assertEqual(set(project['owners']),{'studio','codex'})
            self.assertNotIn('studio',project['agents'])
            self.assertFalse(next(r for r in rows if r['name']=='missing')['available'])
            pm.action(self.w,dict(self.row,action='folder-save',agents=['studio']))
            self.scope('studio')
            (self.w/'agents.json').unlink()
            with self.assertRaises(ValueError):
                self.scope('studio')
            (self.w/'tasks.json').write_text(json.dumps({'tasks':[{'execution':{'attempts':[
                {'provider':'other','other':{'workspace_root':str(self.root)}}]}}]}))
            self.assertIn('other',matrix()['folders'][0]['owners'])

    def test_native_read_in_text_response(self):
        import claude_cli
        from unittest.mock import patch
        native=claude_cli.Native()
        with patch.object(native,'run') as run:
            native.launch(dict(name='trial',text_only=True,context_files=[str(self.file)],cwd=str(self.w)), 'test')
            args=run.call_args.args[0]
            self.assertEqual(args[args.index('--tools')+1],'Read')

    def test_evidence_must_match(self):
        import json
        import hashlib
        from folder_discovery import read_proof
        p = self.w/'project-materials'/'read-proof.json'
        data = dict(file='sample.txt',time='test',values=dict.fromkeys(af.AGENTS,'match'),
                    sha256=hashlib.sha256(b'match\n').hexdigest())
        p.write_text(json.dumps(data))
        self.assertTrue(read_proof(self.w))
        data['values']['grok_bot']='other'
        p.write_text(json.dumps(data))
        self.assertFalse(read_proof(self.w))
