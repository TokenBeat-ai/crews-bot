import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bulk_tasks import apply_selection, removal_revision
from task_review import basis, accept


class BulkTasks(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'tasks.json'
        self.tasks = [dict(id=str(i), status='review', title='Sample', verified_at='', evidence='', next='')
                      for i in range(5)]
        self.tasks[2]['status'] = 'running'
        self.tasks[3]['status'] = 'done'
        self.items = [dict(id=t['id'], basis=basis(t)) for t in self.tasks]
        self.save()

    def save(self):
        self.raw = json.dumps(dict(tasks=self.tasks)).encode()
        self.path.write_bytes(self.raw)
        self.rev = hashlib.sha256(self.raw).hexdigest()

    def selection(self):
        return dict(action='remove', revision=self.rev, items=[
            dict(id=t['id'], remove_revision=removal_revision(t)) for t in self.tasks[:2]])

    def test_unrelated_observation_keeps_selection_valid(self):
        body = self.selection()
        self.tasks[3]['desktop_observation'] = {'observed_at': 'new'}
        self.save()
        self.assertEqual(apply_selection(self.path, body)['applied'], ['0','1'])
        self.assertEqual(json.loads(self.path.read_text())['tasks'], self.tasks[2:])
        self.assertEqual(self.path.with_suffix('.dashboard-backup.json').read_bytes(), self.raw)
        with self.assertRaises(ValueError):
            apply_selection(self.path, body)

    def test_selected_change_blocks_entire_remove(self):
        body = self.selection()
        self.tasks[1]['status'] = 'running'
        self.save()
        with self.assertRaisesRegex(ValueError, 'Selected task changed'):
            apply_selection(self.path, body)
        self.assertEqual(self.path.read_bytes(), self.raw)
        del body['items'][1]['remove_revision']
        with self.assertRaises(ValueError):
            apply_selection(self.path, body)
        self.assertEqual(self.path.read_bytes(), self.raw)

    def test_complete(self):
        self.tasks[1]['task_revision'] = 2
        self.save()
        body = dict(action='complete', items=self.items[:4])
        result = apply_selection(self.path, body)
        self.assertEqual(result['applied'], ['0'])
        self.assertEqual(set(result['skipped']), {'1','2','3'})
        records = json.loads(self.path.read_text())['tasks']
        self.assertEqual(records[1:], self.tasks[1:])
        self.assertEqual(records[0]['acceptance']['kind'], 'human')
        before = self.path.read_bytes()
        self.assertEqual(apply_selection(self.path, body)['applied'], [])
        self.assertEqual(self.path.read_bytes(), before)

    def test_remove_and_backup(self):
        self.tasks[0]['execution'] = {'attempts': []}
        self.save()
        body = dict(action='remove', items=self.items[:3], revision=self.rev)
        self.assertEqual(apply_selection(self.path, body)['applied'], ['0','1','2'])
        self.assertEqual(self.path.with_suffix('.dashboard-backup.json').read_bytes(), self.raw)
        data = json.loads(self.path.read_text())
        self.assertEqual(data['archived_tasks'], self.tasks[:1])
        self.assertEqual(data['tasks'], self.tasks[3:])
        with self.assertRaises(ValueError):
            apply_selection(self.path, body)

    def test_retry(self):
        def intermittent(w, task, *args, **kwargs):
            if task['id']=='1':
                task['status']='done'
                raise OSError()
            accept(w,task,*args,**kwargs)
        with patch('bulk_tasks.accept', side_effect=intermittent):
            result=apply_selection(self.path,dict(action='complete',items=self.items[:2]))
        self.assertEqual(list(result['failed']),['1'])
        self.assertEqual(apply_selection(self.path,dict(action='complete',items=self.items[1:2]))['applied'],['1'])
        for task in json.loads(self.path.read_text())['tasks'][:2]:
            self.assertEqual(len(task['acceptance_history']),1)

    def test_invalid(self):
        for items in [[], self.items*2, [None]]:
            with self.assertRaises(ValueError):
                apply_selection(self.path,dict(action='remove',items=items,revision=self.rev))
        self.assertEqual(self.path.read_bytes(),self.raw)

    def test_endpoint(self):
        from render_dashboard import render
        from serve import Handler, ThreadingHTTPServer
        from threading import Thread
        from http.client import HTTPConnection
        with ThreadingHTTPServer(('127.0.0.1',0), Handler) as server:
            server.tasks_path=self.path
            server.workflows_path=self.path.parent/'workflows.json'
            server.workflows_path.write_text('[]')
            server.dashboard_path=self.path.parent/'dashboard.html'
            server.token='sample'
            render(self.path,server.workflows_path,server.dashboard_path)
            Thread(target=server.serve_forever,daemon=True).start()
            self.addCleanup(server.shutdown)
            client=HTTPConnection('127.0.0.1',server.server_port,timeout=5)
            def request(token, payload=b''):
                client.request('POST','/bulk-tasks',payload,
                    {'Origin':f'http://127.0.0.1:{server.server_port}','X-Dashboard-Token':token})
                response=client.getresponse()
                return response.status,response.read()
            self.assertEqual(request('invalid')[0],403)
            server.plan_preview=True
            self.assertEqual(request('sample')[0],403)
            self.assertEqual(self.path.read_bytes(),self.raw)
            server.plan_preview=False
            status,payload=request('sample',json.dumps(dict(action='complete',items=self.items[:1])))
            self.assertEqual(status,200,payload)
            self.assertEqual(json.loads(payload)['applied'],['0'])
            self.assertIn('"main_status": "done"',server.dashboard_path.read_text())
            client.close()
