import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import coordinator_entry as entry
from execution_records import mutate, digest
from grok_dispatch import records
from sync_state import state

A = dict(provider='codex', host='local', chat_id='11111111-1111-4111-8111-111111111111')
B = dict(provider='codex', host='local', chat_id='22222222-2222-4222-8222-222222222222')
C = dict(provider='codex', host='local', chat_id='33333333-3333-4333-8333-333333333333')

class EntryTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.w = Path(self.temp.name).resolve()
        self.tasks = self.w/'tasks.json'; self.tasks.write_text('{"tasks":[]}')
        self.env = patch.dict(os.environ, {}, clear=True); self.env.start(); self.addCleanup(self.env.stop)
        self.addCleanup(setattr, entry, '_SERVICE', entry._SERVICE); entry._SERVICE = False

    def request(self, who=A, **extra):
        return dict(revision=entry.read(self.w)['revision'], identity=who, identity_evidence='fake host current ID', explicit_start=True,
                    pin=dict(state='confirmed', baseline='unpinned', identity=who, readback_evidence='fake host list pinned'), **extra)

    def start(self):
        return entry.change(self.w, 'resolve', self.request())

    def prepare(self):
        self.start()
        return entry.change(self.w, 'prepare', self.request(target=B, scope='fictional state; no business dispatch', authorized_handover=True))

    def target_request(self):
        d = entry.read(self.w); p = d['pending']
        return self.request(B, handover_id=p['id'], loaded_workspace=str(self.w), loaded_scope=p['scope'], loaded_tasks_revision=p['tasks_revision'])

    def handover(self):
        self.prepare()
        entry.change(self.w, 'acknowledge', self.target_request())
        return entry.change(self.w, 'commit', self.target_request())

    def test_start_reuse_and_different_chat_no_takeover(self):
        before = self.tasks.read_bytes(); self.start()
        resumed = self.request(); resumed['pin']['baseline'] = 'pinned'
        entry.change(self.w, 'resolve', resumed)
        self.assertEqual(entry.read(self.w)['active']['initial_pin']['baseline'], 'unpinned')
        old = (self.w/'coordinator-entry.json').read_bytes()
        result = entry.change(self.w, 'resolve', self.request(B))
        self.assertEqual(result['result'], 'existing_coordinator'); self.assertFalse(result['may_write'])
        self.assertEqual((self.w/'coordinator-entry.json').read_bytes(), old)
        self.assertEqual(self.tasks.read_bytes(), before)

    def test_research_and_missing_identity_cannot_claim(self):
        p = self.request(); p['explicit_start'] = False
        with self.assertRaises(ValueError): entry.change(self.w, 'resolve', p)
        p = self.request(); p['identity_evidence'] = ''
        with self.assertRaises(ValueError): entry.change(self.w, 'resolve', p)
        self.assertIsNone(entry.read(self.w)['active'])

    def test_pin_fallback_does_not_claim_confirmation(self):
        p = self.request(); p['pin'] = dict(state='unavailable', baseline='unknown')
        entry.change(self.w, 'resolve', p)
        self.assertEqual(entry.view(self.w)['pin'], 'unavailable')
        p = self.request(); p['pin']['identity'] = B
        with self.assertRaises(ValueError): entry.change(self.w, 'resolve', p)

    def test_missing_ack_wrong_scope_and_pin_failure_keep_source(self):
        self.prepare()
        with self.assertRaises(ValueError): entry.change(self.w, 'commit', self.target_request())
        p = self.target_request(); p['loaded_scope'] = 'other'
        with self.assertRaises(ValueError): entry.change(self.w, 'acknowledge', p)
        p = self.target_request(); p['pin']['state'] = 'failed'
        with self.assertRaises(ValueError): entry.change(self.w, 'acknowledge', p)
        self.assertEqual(entry.read(self.w)['active']['identity'], A)
        self.assertIsNotNone(entry.read(self.w)['pending'])

    def test_success_conservatively_retains_user_and_uncertain_pin(self):
        for baseline in ['pinned', 'unknown', 'unpinned']:
            with self.subTest(baseline=baseline):
                p = self.request(); p['pin']['baseline'] = baseline
                entry.change(self.w, 'resolve', p)
                entry.change(self.w, 'prepare', self.request(target=B, scope='scope', authorized_handover=True))
                entry.change(self.w, 'acknowledge', self.target_request())
                stale = self.target_request()
                d = entry.change(self.w, 'commit', stale)
                self.assertEqual(d['active']['identity'], B); self.assertIsNone(d['pending'])
                self.assertEqual(d['retired'][-1]['cleanup'], 'preserved_unverifiable_user_intervention')
                with self.assertRaises(ValueError): entry.change(self.w, 'commit', stale)
                (self.w/'coordinator-entry.json').unlink()

    def test_stale_revision_and_two_preparations(self):
        self.start(); p = self.request(target=B, scope='scope', authorized_handover=True)
        entry.change(self.w, 'prepare', p)
        p['target'] = C
        with self.assertRaises(ValueError): entry.change(self.w, 'prepare', p)
        self.assertEqual(entry.read(self.w)['pending']['target'], B)

    def test_cancel_is_source_only_and_never_unpins(self):
        self.prepare(); p = self.target_request()
        with self.assertRaises(ValueError): entry.change(self.w, 'cancel', p)
        p['identity'] = A
        d = entry.change(self.w, 'cancel', p)
        self.assertEqual(d['active']['identity'], A); self.assertIsNone(d['pending'])
        self.assertEqual(d['cancelled'][0]['cleanup'], 'preserve_manual_or_uncertain')

    def test_actual_write_gate_old_unknown_and_preparing_target(self):
        self.prepare(); before = self.tasks.read_bytes()
        for who in [B, C, None]:
            with patch.dict(os.environ, {'CREWS_COORDINATOR_CHAT_ID':who['chat_id']} if who else {}, clear=True):
                with self.assertRaises(ValueError): mutate(self.tasks, digest(before), 'register', {})
                with self.assertRaises(ValueError):
                    with records(self.tasks) as d: d['tasks'].append({'unexpected':True})
                with self.assertRaises(ValueError):
                    with state(self.w) as d: d['replies'].append({'unexpected':True})
        entry.change(self.w, 'acknowledge', self.target_request())
        entry.change(self.w, 'commit', self.target_request())
        with patch.dict(os.environ, {'CREWS_COORDINATOR_CHAT_ID':A['chat_id']}):
            with self.assertRaises(ValueError):
                with records(self.tasks): pass
        with patch.dict(os.environ, {'CREWS_COORDINATOR_CHAT_ID':B['chat_id']}):
            with records(self.tasks) as d: d['note'] = 'new owner'
        self.assertEqual(json.loads(self.tasks.read_text())['note'], 'new owner')

    def test_atomic_commit_waits_for_inflight_writer_across_processes(self):
        self.prepare(); entry.change(self.w, 'acknowledge', self.target_request())
        script = '''import sys,time,json,os
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from grok_dispatch import records
w=Path(sys.argv[2])
with records(w/'tasks.json') as d:
 print('locked',flush=True)
 time.sleep(.3)
 d['old_write_completed']=True
'''
        env = dict(os.environ, CREWS_COORDINATOR_CHAT_ID=A['chat_id'])
        proc = subprocess.Popen([sys.executable, '-c', script, str(Path(entry.__file__).parent), str(self.w)], env=env, stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(proc.stdout.readline().strip(), 'locked')
            with self.assertRaisesRegex(ValueError, 'Task state changed'):
                entry.change(self.w, 'commit', self.target_request())
            self.assertEqual(entry.read(self.w)['active']['identity'], A)
            self.assertTrue(json.loads(self.tasks.read_text())['old_write_completed'])
            proc.wait(timeout=3); self.assertEqual(proc.returncode, 0)
        finally:
            proc.stdout.close()
            if proc.poll() is None: proc.kill(); proc.wait()

    def test_concurrent_takeovers_have_one_pending_owner(self):
        self.start()
        requests = [self.request(target=t, scope='scope', authorized_handover=True) for t in [B,C]]
        barrier = threading.Barrier(2); outcomes = []
        def attempt(p):
            barrier.wait()
            try: entry.change(self.w, 'prepare', p); outcomes.append('ok')
            except ValueError: outcomes.append('conflict')
        threads = [threading.Thread(target=attempt, args=(p,)) for p in requests]
        for t in threads: t.start()
        for t in threads: t.join(timeout=3)
        self.assertCountEqual(outcomes, ['ok','conflict'])
        self.assertEqual(entry.read(self.w)['active']['identity'], A)

    def test_server_surface_remains_independent(self):
        self.handover(); entry.service_process()
        with records(self.tasks) as d: d['observed'] = True
        self.assertTrue(json.loads(self.tasks.read_text())['observed'])

    def test_wrong_workspace_record_fails_closed(self):
        self.start(); d = entry.read(self.w); d['workspace'] = '/other'; (self.w/'coordinator-entry.json').write_text(json.dumps(d))
        self.assertEqual(entry.view(self.w)['state'], 'unresolved')
        with self.assertRaises(ValueError):
            with records(self.tasks): pass

if __name__=='__main__': unittest.main()
