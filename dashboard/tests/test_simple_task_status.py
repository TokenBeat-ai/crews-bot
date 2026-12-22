import json,unittest,tempfile
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from task_resumption import state,reconcile
from task_chats import key
from execution_records import now

class SimpleTaskStatusTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.w=Path(self.tmp.name)
        self.link=dict(provider='codex',host='local',kind='chat',id='11111111-1111-4111-8111-111111111111',evidence='Explicit link')
        self.other={**self.link,'id':'22222222-2222-4222-8222-222222222222'}
        self.task=dict(id='T',title='T',status='running',next='work',evidence='',verified_at='',has_started=True,chat_links=[self.link,self.other],delivery_history=[{'old':'preserved'}])
    def tearDown(self):self.tmp.cleanup()
    def obs(self,a,b):return {key(self.link):{'activity':a},key(self.other):{'activity':b}}
    def test_any_running_wins_including_reference(self):
        for current in ['waiting','running','review','done']:
            self.task['status']=current;self.assertEqual(state(self.task,self.obs('idle','running')),'running')
    def test_all_idle_reviews_without_delivery(self):
        self.assertEqual(state(self.task,self.obs('idle','idle')),'review')
        (self.w/'tasks.json').write_text(json.dumps({'tasks':[self.task]}));reconcile(self.w,self.obs('idle','idle'))
        t=json.loads((self.w/'tasks.json').read_text())['tasks'][0];self.assertEqual(t['status'],'review');self.assertNotIn('review_delivery',t);self.assertEqual(t['delivery_history'],self.task['delivery_history']);self.assertNotIn('acceptance',t)
    def test_unknown_keeps_previous_state(self):
        for current in ['waiting','running','review','done']:
            self.task['status']=current;self.assertEqual(state(self.task,self.obs('idle','unknown')),current)
    def test_unstarted_stays_unstarted(self):
        self.task.update(status='waiting',has_started=False);self.assertEqual(state(self.task,self.obs('idle','idle')),'waiting')
    def test_completed_stays_completed_until_new_work(self):
        self.task.update(status='done',acceptance={'at':now()},acceptance_history=[{'old':'kept'}]);self.assertEqual(state(self.task,self.obs('idle','idle')),'done')
        (self.w/'tasks.json').write_text(json.dumps({'tasks':[self.task]}));reconcile(self.w,self.obs('running','idle'));reconcile(self.w,self.obs('idle','idle'))
        t=json.loads((self.w/'tasks.json').read_text())['tasks'][0];self.assertEqual(t['status'],'review');self.assertEqual(t['acceptance_history'],self.task['acceptance_history']);self.assertNotIn('acceptance',t)
    def test_new_short_turn_after_acceptance_reviews(self):
        self.task.update(status='done',acceptance={'at':'2020-01-01T00:00:00+00:00','activity_baseline':{key(self.link):'previous'}})
        obs=self.obs('idle','idle');obs[key(self.link)].update(turn_id='new',event_at=now());self.assertEqual(state(self.task,obs),'review')
    def test_old_confirmed_terminal_observation_remains_idle(self):
        from chat_activity import collect
        self.task['chat_links']=[self.link]
        self.task['execution']={'attempts':[dict(id='A1',provider='codex',codex={'transport':'app-server'},remote_session={'id':self.link['id']},phase='reported_complete',artifacts=[],observation={'observed_at':'2020-01-01T00:00:00+00:00'})]}
        (self.w/'tasks.json').write_text(json.dumps({'tasks':[self.task]}));observations=collect(self.w)
        self.assertEqual(observations[key(self.link)]['activity'],'idle');self.assertEqual(state(self.task,observations),'review')
