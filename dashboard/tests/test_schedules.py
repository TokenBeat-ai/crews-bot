import json
import sqlite3
import sys
import tempfile
import unittest
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from schedules import Scheduler, native, recommend, occurrence

NOW = datetime(2026,12,22,8,45,tzinfo=timezone.utc)
CFG = dict(op='save',time='09:00',zone='UTC',days=list(range(5)),scope=[],fixed=[],mode='suggested')


def fixtures(root):
    path = root / 'tasks.json'
    db = root / 'native.db'
    uid = str(uuid.uuid4())
    tasks = [dict(id='T10'+str(i),title=name,status='review' if i<3 else 'waiting',
                  next=step,verified_at=NOW.isoformat(),evidence='Fictional demo',
                  user_priority=i==0,blocks_count=int(i==2)) for i,(name,step) in enumerate([
        ('Approve the summer headline','Compare A and B before design starts.'),
        ('Confirm the invite list','Review the last two names.'),
        ('Choose a homepage layout','Check the mobile mockup.'),
        ('Review interviews','Highlight one quote.'),
        ('Shortlist photos','Choose two landscape shots.')])]
    tasks[0]['chat_links']=[dict(id=uid,provider='codex',kind='chat',host='local',evidence='Demo')]
    path.write_text(json.dumps(dict(controller='Demo',updated_at=NOW.isoformat(),notice='Fictional data only',tasks=tasks)))
    with closing(sqlite3.connect(db)) as conn:
        conn.executescript('''CREATE TABLE automations(id,name,kind,status,target_thread_id,rrule,next_run_at,last_run_at);
        CREATE TABLE automation_runs(automation_id,thread_id,status,created_at);''')
        conn.executemany('INSERT INTO automations VALUES(?,?,?,?,?,?,?,?)',[
            ('h','Campaign follow-up','heartbeat','ACTIVE',uid,'FREQ=WEEKLY;BYDAY=MO,WE;BYHOUR=10',1798016400000,None),
            ('c','Weekly review','cron','PAUSED',None,'FREQ=WEEKLY;BYDAY=FR;BYHOUR=15',None,1797580800000)])
        for i in range(2):
            conn.execute('INSERT INTO automation_runs VALUES(?,?,?,?)',('c',str(uuid.uuid4()),'ARCHIVED',1797580800000-i*604800000))
        conn.commit()
    return path,db,tasks


class Schedules(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path,self.db,self.tasks=fixtures(Path(tmp.name))
        self.alerts=[]
        self.service=Scheduler(self.path,self.db,1,self.notify)

    def notify(self):
        with closing(sqlite3.connect(self.service.path)) as db:
            self.assertTrue(json.loads(db.execute('select payload from state').fetchone()[0])['briefs'])
        self.alerts.append(1)
        return 'requested'

    def call(self,op='tick',minutes=15,**kw):
        return self.service.handle(dict(op=op,**kw),NOW+timedelta(minutes=minutes))

    def test_native_and_binding(self):
        original=self.db.read_bytes(),self.path.read_bytes()
        self.tasks[1]['chat_links']=self.tasks[0]['chat_links']
        h,c=native(self.db,self.tasks)
        self.assertEqual(h['via'],['T100','T101'])
        self.assertEqual(len({r['id'] for r in c['runs']}),2)
        self.assertFalse(c['via'])
        self.assertEqual(self.call('link',schedule='c',task='T101')['rows'][1]['direct'],'T101')
        self.assertFalse(self.call('link',schedule='c',task='')['rows'][1]['direct'])
        self.assertEqual(original,(self.db.read_bytes(),self.path.read_bytes()))

    def test_zero_two_five(self):
        for count in [0,2,5]:
            self.assertEqual(len(recommend(self.tasks[:count],CFG,NOW)[1]),min(count,3))
        self.assertFalse(recommend(self.tasks[3:],CFG,NOW)[1])

    def test_restart_and_catchup(self):
        self.service.handle(CFG,NOW)
        self.assertTrue(self.call(minutes=70)['brief']['late'])
        self.service=Scheduler(self.path,self.db,1,self.notify)
        self.call(minutes=80)
        self.assertEqual(len(self.alerts),1)
        self.assertFalse(self.call(minutes=4*1440+60)['brief'])
        self.call(minutes=6*1440+60)
        self.assertEqual(len(self.alerts),2)

    def test_pause_off(self):
        self.service.handle(CFG,NOW)
        self.call('paused',1)
        self.call()
        self.call('active',17)
        self.call(minutes=20)
        self.call('off',22)
        self.call(minutes=1500)
        self.assertFalse(self.alerts)

    def test_replace_snooze(self):
        self.service.handle(CFG,NOW)
        self.call()
        self.call('replace',task='T100',new='T103')
        self.call('snooze',task='T103')
        self.call(minutes=44)
        self.assertEqual(len(self.alerts),1)
        self.call(minutes=45)
        self.call(minutes=46)
        self.assertEqual(len(self.alerts),2)
        self.tasks[3]['accessible']=False
        self.tasks[1]['status']='done'
        self.path.write_text(json.dumps(dict(tasks=self.tasks)))
        self.assertEqual(self.call('view',47)['brief']['items'],['T102'])

    def test_fixed_and_scope(self):
        self.service.handle(dict(CFG,mode='fixed',fixed=['T104'],scope=['T104']),NOW)
        self.assertEqual(self.call()['brief']['items'],['T104'])

    def test_denied(self):
        def denied():
            raise PermissionError()
        self.service.notify=denied
        self.service.handle(CFG,NOW)
        self.call()
        self.assertIn('permissions',self.call('view')['brief']['delivery'])

    def test_zone(self):
        self.assertEqual(occurrence(datetime(2026,3,8).date(),dict(zone='America/New_York',time='02:30')).hour,3)
        self.assertIn('2026-12-23T09',self.service.handle(dict(CFG,zone='Asia/Shanghai'),NOW)['upcoming'])

    def test_missing_database(self):
        self.db.unlink()
        self.assertTrue(self.call('view')['error'])
        self.assertFalse(self.db.exists())


class PlanTests(unittest.TestCase):
    def setUp(self):
        from schedules import work_plan
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path,self.db,self.tasks=fixtures(Path(tmp.name))
        service=Scheduler(self.path,self.db,1)
        self.now=NOW.astimezone()
        self.day=self.now.date().isoformat()
        self.call=lambda op='view',**kw:work_plan(service,dict(op=op,day=self.day,**kw),self.now)

    def test_only_schedules(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute('DELETE FROM automations')
            db.commit()
        self.assertEqual(self.call()['items'],[])
        self.assertNotIn('choices',self.call())
        with self.assertRaises(ValueError):self.call('add',key='T101')

    def test_shared_order(self):
        ms=int(self.now.timestamp()*1000)
        with closing(sqlite3.connect(self.db)) as db:
            db.execute('DELETE FROM automations')
            for k,delta in [('A',3),('B',2),('C',None),('D',-3),('E',-1),('F',2)]:
                db.execute('INSERT INTO automations VALUES(?,?,?,?,?,?,?,?)',
                           (k,k,'heartbeat','ACTIVE',None,'',None if delta is None else ms+delta*1000,None))
            db.commit()
        self.assertEqual([r['id'] for r in self.call()['rows']],list('BFAEDC'))
        items=self.call()['items']
        self.assertEqual([r['schedule'] for r in items],list('BFAED'))
        self.call('check',key=items[0]['key'],done=True)
        self.assertTrue(self.call()['items'][0]['done'])

    def test_occurrences_and_paused(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute('update automations set next_run_at=?',(int(NOW.timestamp()*1000),))
            db.commit()
        self.assertEqual(len(self.call()['items']),1)
        self.assertEqual(self.call()['items'][0]['source'],'heartbeat')
        self.assertEqual(self.call()['items'][0]['tasks'],['T100'])

    def test_link_chat(self):
        cid=self.tasks[0]['chat_links'][0]['id']
        with self.assertRaises(ValueError):self.call('link_chat',schedule='h',chat=cid)
        with self.assertRaises(ValueError):self.call('link_chat',schedule='c',chat=str(uuid.uuid4()))
        self.call('link_chat',schedule='c',chat=cid)
        row=next(r for r in self.call()['rows'] if r['id']=='c')
        self.assertEqual(row['chat'],cid)
        self.assertEqual(row['via'],['T100'])
        self.assertTrue(row['manual'])
        self.tasks[0]['chat_links']=[]
        self.path.write_text(json.dumps(dict(tasks=self.tasks)))
        self.assertEqual(next(r for r in self.call()['rows'] if r['id']=='c')['via'],[])
        self.call('link_chat',schedule='c',chat='')
        self.assertIsNone(next(r for r in self.call()['rows'] if r['id']=='c')['chat'])

    def test_closed_and_stale(self):
        self.tasks[2]['status']='done'
        self.path.write_text(json.dumps(dict(tasks=self.tasks)))
        with self.assertRaises(ValueError):self.call('add',key='T102')
        with self.assertRaises(ValueError):self.call('check',key='T104',done=True)
        self.db.unlink()
        self.assertTrue(self.call()['error'])
        self.assertEqual(self.call()['items'],[])

    def test_read_only_native_history(self):
        before = self.db.read_bytes(), self.path.read_bytes()
        rows = {r['id']:r for r in self.call()['rows']}
        self.assertEqual(rows['h']['via'], ['T100'])
        self.assertEqual(len({r['id'] for r in rows['c']['runs']}), 2)
        self.assertIsNone(rows['c']['chat'])
        self.assertEqual(before, (self.db.read_bytes(), self.path.read_bytes()))

    def test_bad_schema_does_not_expose_paths(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute('DROP TABLE automation_runs')
        result = self.call()
        self.assertEqual(result['rows'], [])
        self.assertNotIn(str(self.db), result['error'])
