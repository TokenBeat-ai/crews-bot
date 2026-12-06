import copy,json,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_delivery_command
from execution_records import now
from task_chats import key
from render_dashboard import render
import task_review

class RunningGateTests(test_delivery_command.DeliveryCommandTests):
    def activity(self,state):
        t=self.saved();t['host']='codex';t['thread_id']='11111111-1111-4111-8111-111111111111'
        (self.w/'tasks.json').write_text(json.dumps({'tasks':[t]}))
        from task_chats import links
        k=key(links(t)[0]);obs={k:{'activity':state,'observed_at':now()}}
        (self.w/'.chat-activity.json').write_text(json.dumps({'observed_at':now(),'chats':obs}));return obs
    def test_running_overrides_review_and_done_without_changing_records(self):
        self.submit();self.activity('running')
        for status in ['review','done','waiting','running']:
            t=self.saved();t['status']=status
            (self.w/'tasks.json').write_text(json.dumps({'tasks':[t]}));before=(self.w/'tasks.json').read_bytes()
            render(self.w/'tasks.json',self.w/'workflows.json',self.w/'dashboard.html')
            import re
            data=json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>',(self.w/'dashboard.html').read_text(),re.S).group(1))
            self.assertEqual(data['tasks'][0]['main_status'],'running');self.assertFalse(data['tasks'][0]['review_view']['ready'])
            self.assertEqual(before,(self.w/'tasks.json').read_bytes())
    def test_backend_rechecks_new_running_and_rejects_human_and_agent(self):
        self.submit();self.activity('idle');t=self.saved();before=copy.deepcopy(t)
        obs=self.activity('running')
        self.activity('idle')
        with patch('chat_activity.collect',return_value=obs) as refresh:
            for kind in ['human','coordinator']:
                with self.assertRaisesRegex(ValueError,'Running'):task_review.accept(self.w,t,'reviewer','checked',kind)
            self.assertEqual(refresh.call_count,2)
        self.assertEqual(t,before)
    def test_idle_unknown_restore_saved_review_without_acceptance(self):
        self.submit()
        for state in ['idle','unknown']:
            self.activity(state);task_review.ready(self.w,self.saved())
            self.assertEqual(self.saved()['status'],'review');self.assertFalse(self.saved().get('acceptance'))
    def test_nonprimary_running_blocks_and_stale_cache_is_unknown(self):
        self.submit();obs=self.activity('idle');t=self.saved()
        child=dict(provider='codex',host='local',kind='chat',id='22222222-2222-4222-8222-222222222222',evidence='Explicit second Chat',role='reference')
        t['chat_links']=[child];(self.w/'tasks.json').write_text(json.dumps({'tasks':[t]}))
        obs[key(child)]={'activity':'running'}
        p=self.w/'.chat-activity.json';p.write_text(json.dumps({'observed_at':now(),'chats':obs}))
        with self.assertRaisesRegex(ValueError,'Running'):task_review.ready(self.w,t)
        p.write_text(json.dumps({'observed_at':'2000-01-01T00:00:00+00:00','chats':obs}))
        task_review.ready(self.w,t)
