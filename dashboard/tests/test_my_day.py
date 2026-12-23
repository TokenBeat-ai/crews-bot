import json
import sys
import tempfile
import unittest
from pathlib import Path
from datetime import date
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from my_day import store


class MyDayTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path=Path(folder.name)/'isolated.sqlite'
        self.tasks=[dict(id='T20000101-01',status='running',title='\u5199\u8ba1\u5212'),
                    dict(id='T20000101-02',status='review',title='\u67e5\u6536\u5408\u540c')]
        self.rev=0

    def run_op(self,op='view',**kw):
        result=store(self.path,dict({'op':op,'rev':self.rev},**kw),self.tasks,date(2026,12,23))
        self.rev=result['rev']
        return result

    def add(self,text):
        result=self.run_op('capture',text=text)
        self.assertEqual(result['errors'],[])
        return result['state']

    def test_capture_repeat_edit_reopen_undo(self):
        text='\u56db\u70b9\u63a5\u5b69\u5b50\uff0c\u4e2d\u5348\u524d\u56de\u62a5\u4ef7\uff0c\u6709\u7a7a\u6bd4\u8f83\u7ade\u54c1'
        original=self.add(text)
        self.assertEqual(len(original['todos']),2)
        self.assertEqual(original['todos'][1]['due'],720)
        self.assertEqual(original['blocks'][0]['a'],960)
        self.assertIsNone(original['blocks'][0]['b'])
        self.assertEqual(self.add(text),original)
        self.assertEqual(self.rev,1)
        self.assertEqual(self.add('\u6539\u5230\u4e94\u70b9\u51fa\u95e8')['blocks'][0]['a'],1020)
        self.run_op('undo')
        self.assertEqual(self.run_op()['state'],original)
        self.assertEqual(self.add('\u4e0a\u5348\u5341\u70b9\u7559\u534a\u5c0f\u65f6\u56de\u62a5\u4ef7')['blocks'][1]['b'],630)

    def test_partial_and_conflict(self):
        self.add('\u660e\u5929\u4e0b\u5348\u4e09\u70b9\u5230\u56db\u70b9\u89c1\u5ba2\u6237')
        res=self.run_op('capture',text='\u660e\u592915:30\u8dd1\u6b65\uff0c\u4e70\u83dc\uff0c\u5468\u4e94\u4e0b\u5348\u4e94\u70b9\u5f00\u4f1a')
        self.assertEqual(len(res['errors']),1)
        self.assertEqual(res['state']['todos'][0]['name'],'\u4e70\u83dc')
        self.assertEqual(res['state']['blocks'][1]['date'],'2026-12-25')
        self.assertEqual(self.add('\u660e\u592916:00\u56de\u5bb6')['blocks'][-1]['a'],960)

    def test_ambiguous_and_blank(self):
        self.add(' ')
        self.assertEqual(self.rev,0)
        before=self.add('\u4e0a\u53489\u70b9\u5f00\u4f1a\uff0c\u4e0b\u53482\u70b9\u89c1\u5ba2\u6237')
        result=self.run_op('capture',text='\u6539\u6210\u4e94\u70b9')
        self.assertTrue(result['errors'])
        self.assertEqual(result['state'],before)

    def test_real_task_link_no_writeback(self):
        old=json.dumps(self.tasks)
        items=self.add('T20000101-01 \u660e\u5929\u4e0b\u5348\u4e09\u70b9\uff0c\u67e5\u6536\u5408\u540c')
        self.assertEqual({t['task'] for t in items['todos']},{t['id'] for t in self.tasks})
        self.assertEqual(json.dumps(self.tasks),old)
        self.assertTrue(self.run_op('capture',text='T20000101-99 \u4e70\u83dc')['errors'])
        self.assertEqual(len(self.add('T20000101-01 \u660e\u5929\u4e0b\u5348\u4e09\u70b9')['todos']),2)

    def test_stale_writer(self):
        self.add('\u4e70\u83dc')
        with self.assertRaises(ValueError):
            self.run_op('capture',rev=0,text='\u4e0d\u8981\u8986\u76d6')

    def test_manual_edit_and_undo(self):
        state=self.add('\u4e70\u83dc')
        state['todos'][0]['done']=True
        self.run_op('save',state=state)
        self.assertTrue(self.run_op()['state']['todos'][0]['done'])
        self.assertFalse(self.run_op('undo')['state']['todos'][0].get('done',False))

    def test_english(self):
        state=self.add('Buy milk, call Jane by noon, tomorrow at 3pm meet Alex')
        self.assertEqual(state['blocks'][0]['a'],900)
        self.assertEqual(state['blocks'][0]['date'],'2026-12-24')
        self.assertEqual(state['todos'][0]['due'],720)

    def test_dictation_without_punctuation(self):
        items=self.add('\u56db\u70b9\u63a5\u5b69\u5b50\u4e2d\u5348\u524d\u56de\u62a5\u4ef7\u6709\u7a7a\u6bd4\u8f83\u7ade\u54c1')
        self.assertEqual(len(items['todos']),2)
        self.assertEqual(len(items['blocks']),1)

    def test_shared_date(self):
        items=self.add('\u660e\u5929\u4e0a\u5348\u5341\u70b9\uff0c\u5f00\u4f1a\uff0c\u4e0b\u5348\u4e09\u70b9\u89c1\u5ba2\u6237')
        self.assertEqual([x['date'] for x in items['blocks']],['2026-12-24']*2)
        self.assertEqual([x['a'] for x in items['blocks']],[600,900])

    def test_skill_and_dashboard_share_storage(self):
        import subprocess
        page=self.path.with_suffix('.html')
        page.write_text('<script type="application/json" id="data">'+json.dumps({'tasks':self.tasks})+'</script>')
        def skill(**data):
            return json.loads(subprocess.check_output(
                [sys.executable,str(Path(__file__).resolve().parents[1]/'my_day.py'),'--dashboard',str(page)],
                text=True,input=json.dumps(data)))
        created=skill(op='capture',rev=0,text='\u660e\u5929\u5341\u70b9\u5f00\u4f1a\uff0c\u5199\u62a5\u544a')
        self.assertEqual(created['state'],store(page.with_suffix('.myday.sqlite'),{'op':'view'},self.tasks)['state'])
        self.assertEqual(len(created['state']['blocks']),1)
        self.assertFalse(skill(op='undo',rev=1)['state']['todos'])

    def test_native_calendar_no_scheduler(self):
        result=self.add('\u6bcf\u4e2a\u5de5\u4f5c\u65e5 08:00–08:30 \u7ec3\u7434\uff0c\u6bcf\u5468\u4e00 16:00\u523016:45 \u6e38\u6cf3')
        self.assertEqual(len(result['series']),2)
        self.assertEqual(result['blocks'],[])
        self.add('\u6bcf\u5468\u4e00 16:00\u523016:45 \u6e38\u6cf3')
        self.assertEqual(self.rev,1)
        events=self.run_op('range',start='2028-01-03',end='2028-01-09')['events']
        self.assertEqual(len(events),6)
        self.assertEqual(events[0]['name'],'\u7ec3\u7434')
        self.run_op('skip',uid=events[0]['series'],date=events[0]['date'])
        self.assertEqual(len(self.run_op('range',start='2028-01-03',end='2028-01-09')['events']),5)
        self.assertTrue(self.run_op('capture',text='2028-01-04 08:20 \u53d6\u4ef6')['errors'])
        self.run_op('remove_series',uid=events[0]['series'])
        self.assertEqual(len(self.run_op()['state']['series']),1)

    def test_custom_monthly_daily(self):
        self.run_op('series',name='Walk',date='2027-01-01',start='07:00',repeat='daily')
        self.run_op('series',name='Study',date='2027-01-01',start='08:00',repeat='custom',days=[1,3])
        self.run_op('series',name='Rent',date='2027-01-31',start='09:00',repeat='monthly')
        self.assertEqual(len(self.run_op('range',start='2027-02-01',end='2027-02-28')['events']),36)
        self.assertEqual(len(self.run_op('range',start='2027-03-31',end='2027-03-31')['events']),2)
        with self.assertRaises(ValueError):
            self.run_op('series',name='Clash',date='2027-01-01',start='07:00',repeat='daily')
