import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from skill_catalog import approve, catalog, lookup


class SkillDiscovery(unittest.TestCase):
    def test_confirmation_and_resolution(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            w = home/'preview'
            w.mkdir()
            def scan():
                return catalog(home, workspace=w)
            a = home/'.codex/skills/example/SKILL.md'
            b = home/'.claude/skills/example/SKILL.md'
            for path in (a, b):
                path.parent.mkdir(parents=True)
            a.write_text('---\nname: Example\ndescription: Fictional test\n---\n')
            b.symlink_to(a)
            self.assertFalse(scan()['items'])
            with self.assertRaises(ValueError):
                approve(w, '../other', home)
            for folder in scan()['pending']:
                approve(w, folder['id'], home)
            self.assertEqual([r['status'] for r in lookup(scan(), ['example', 'other'])],
                             ['found', 'missing'])
            b.unlink()
            b.write_text(a.read_text())
            self.assertEqual(lookup(scan(), ['Example'])[0]['status'], 'ask')
            root = b.parents[1]
            root.rename(home/'new')
            root.symlink_to(home/'new')
            self.assertEqual(len(scan()['pending']), 1)
            self.assertEqual(len(scan()['items']), 1)


class CoordinatorSkillTest(unittest.TestCase):
    def test_confirmed_method_and_stale_proposal(self):
        import master_chat as master
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp).resolve()/'SKILL.md'
            file.write_text('private test method')
            options = {'a': dict(name='Example', description='example', locations=[], file=str(file))}
            self.assertNotIn('private test method', master.skill_instructions(options))
            plan = dict(action='dispatch', provider='codex', skill_ids=['a'])
            plan['skill_refs'] = master.selected_skills(options, plan)
            self.assertEqual(master.selected_skills(options, plan | {'provider':'claude_code'}),plan['skill_refs'])
            self.assertEqual(master.selected_skills(options, plan | {'provider':'grok_bot'}),plan['skill_refs'])
            with patch.object(master, 'skill_options', return_value=options):
                self.assertIn('private test method', master.skill_text(tmp, plan))
                file.write_text('changed')
                with self.assertRaises(ValueError):
                    master.skill_text(tmp, plan)
            for change in [dict(action='answer'), dict(provider='invalid'), dict(skill_ids=['unknown'])]:
                with self.assertRaises(ValueError):
                    master.selected_skills(options, plan | change)
