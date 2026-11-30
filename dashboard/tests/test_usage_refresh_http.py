"""Refresh-button integration: approved sources, persistence and HTTP boundaries."""
import hashlib
import json
import re
import threading
import unittest
import urllib.request
import urllib.error
from unittest.mock import patch
import test_usage_snapshot as fixtures
import usage_snapshot as usage
from render_dashboard import render
from serve import Handler, ThreadingHTTPServer

class UsageRefreshHTTPTests(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.SnapshotTests('test_math_missing_zero')
        self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        f=self.fixture;self.output=f.ws/'dashboard.html'
        f.refresh();render(f.ws/'tasks.json',f.ws/'workflows.json',self.output)
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.server.token='test-token';self.server.tasks_path=f.ws/'tasks.json'
        self.server.workflows_path=f.ws/'workflows.json';self.server.dashboard_path=self.output
        self.server.usage_allowlist=f.config
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.stop)
        self.base='http://127.0.0.1:'+str(self.server.server_port)
    def stop(self):
        self.server.shutdown();self.server.server_close();self.thread.join()
    def post(self,body=None,route='/refresh',valid=True):
        req=urllib.request.Request(self.base+route,data=json.dumps(body or {}).encode(),headers={'Content-Type':'application/json','Origin':self.base,'X-Dashboard-Token':self.server.token if valid else 'invalid'},method='POST')
        try:
            with urllib.request.urlopen(req) as response:return response.status,json.load(response)
        except urllib.error.HTTPError as exc:
            status=exc.code;exc.close();return status,None
    def record(self):return usage.load_saved(self.fixture.ws)['chats'][fixtures.C]
    def test_click_collects_saves_renders_and_replaces(self):
        f=self.fixture;tasks=(f.ws/'tasks.json').read_bytes();f.source(130)
        for _ in range(2):
            status,result=self.post({'chat':'UNAUTHORIZED','allowlist':'SECRET_SENTINEL'})
            self.assertEqual(status,200);self.assertEqual(result['usage'],{'enabled':True,'updated':1,'failed':0})
        self.assertEqual(self.record()['snapshot']['usage']['total_tokens'],130)
        data=json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>',self.output.read_text(),re.S).group(1))
        self.assertEqual(data['usage']['chats'][fixtures.C]['snapshot']['usage']['total_tokens'],130)
        self.assertEqual(len(data['usage']['chats']),1);self.assertEqual((f.ws/'tasks.json').read_bytes(),tasks)
    def test_source_failure_preserves_values_and_reports_partial_failure(self):
        previous=self.record()['snapshot'];self.fixture.log.write_text('SECRET_SENTINEL malformed\n')
        status,result=self.post();self.assertEqual(status,200);self.assertEqual(result['usage']['failed'],1)
        row=self.record();self.assertEqual(row['snapshot'],previous);self.assertEqual(row['error'],'malformed')
        self.assertNotIn('SECRET_SENTINEL',self.output.read_text());self.assertNotIn(str(self.fixture.host),json.dumps(result))
    def test_get_invalid_token_and_unconfigured_server_do_not_collect(self):
        self.fixture.source(130);before=(self.fixture.ws/'usage.snapshot.json').read_bytes()
        with patch('serve.refresh_selected',side_effect=AssertionError('unexpected capture')):
            with urllib.request.urlopen(self.base+'/dashboard.html') as response:self.assertEqual(response.status,200)
            self.assertEqual(self.post(valid=False)[0],403)
            self.server.usage_allowlist=None
            self.assertEqual(self.post()[1]['usage']['enabled'],False)
        self.assertEqual((self.fixture.ws/'usage.snapshot.json').read_bytes(),before)
    def test_missing_config_and_busy_writer_are_safe(self):
        self.server.usage_allowlist=self.fixture.root/'missing-SECRET_SENTINEL.json'
        status,result=self.post();self.assertEqual(status,200);self.assertEqual(result['usage']['failed'],1);self.assertNotIn('SECRET_SENTINEL',json.dumps(result))
        self.server.usage_allowlist=self.fixture.config
        with patch('usage_snapshot.refresh',side_effect=usage.UsageError('busy')):
            self.assertEqual(self.post()[1]['usage']['failed'],1)
        self.assertEqual(self.record()['snapshot']['usage']['total_tokens'],100)
    def test_dashboard_lock_and_task_action_do_not_start_collection(self):
        lock=(self.fixture.ws/'tasks.json').with_suffix('.dashboard.lock');lock.touch()
        with patch('serve.refresh_selected',side_effect=AssertionError('unexpected capture')):
            self.assertEqual(self.post()[0],409);lock.unlink()
            revision=hashlib.sha256((self.fixture.ws/'tasks.json').read_bytes()).hexdigest()
            status,_=self.post({'id':'TASK-B','action':'remove','revision':revision},route='/task-action');self.assertEqual(status,200)

    def test_dynamic_selection_collects_registered_tasks_not_other_sessions(self):
        import sqlite3
        f=self.fixture
        config=json.loads(f.config.read_text());config.update(selection='dashboard_tasks',rollout_roots=[str(f.host)]);config.pop('chats');f.config.write_text(json.dumps(config))
        second='22222222-2222-2222-2222-222222222222';third='33333333-3333-3333-3333-333333333333'
        source=f.host/'second.jsonl';source.write_text(f.log.read_text().replace(fixtures.C,second))
        unrelated=f.host/'unrelated.jsonl';unrelated.write_text('DO_NOT_READ malformed sentinel')
        with sqlite3.connect(f.db) as db:
            db.execute('insert into threads values(?,?,?)',(second,str(source),fixtures.V))
            db.execute('insert into threads values(?,?,?)',(third,str(unrelated),fixtures.V))
        data=json.loads((f.ws/'tasks.json').read_text());task=dict(data['tasks'][0],id='TASK-NEW',thread_id=second);data['tasks'].append(task);(f.ws/'tasks.json').write_text(json.dumps(data))
        status,result=self.post();self.assertEqual(status,200);self.assertEqual(result['usage'],{'enabled':True,'updated':2,'failed':0})
        saved=usage.load_saved(f.ws)['chats'];self.assertEqual(set(saved),{fixtures.C,second})
        with self.assertRaises(usage.UsageError):usage.refresh(f.ws,f.config,third)
        data['tasks']=[task];(f.ws/'tasks.json').write_text(json.dumps(data))
        self.assertEqual(self.post()[1]['usage']['updated'],1)
    def test_dynamic_selection_still_rejects_non_log_root(self):
        import sqlite3
        f=self.fixture;config=json.loads(f.config.read_text());config.update(selection='dashboard_tasks',rollout_roots=[str(f.host)]);f.config.write_text(json.dumps(config))
        outside=f.root/'outside.jsonl';outside.write_text(f.log.read_text())
        with sqlite3.connect(f.db) as db:db.execute('update threads set rollout_path=?',(str(outside),))
        result=self.post()[1];self.assertEqual(result['usage']['failed'],1);self.assertEqual(self.record()['error'],'path_denied')

if __name__=='__main__':unittest.main()
