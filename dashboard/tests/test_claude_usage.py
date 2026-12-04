import json
import unittest
from claude_usage import parse, snapshot

class UsageTests(unittest.TestCase):
    def event(self, mid='m', output=4, sid='s'):
        return json.dumps(dict(type='assistant',sessionId=sid,message=dict(id=mid,model='deepseek-flash',usage=dict(input_tokens=1,cache_read_input_tokens=2,cache_creation_input_tokens=3,output_tokens=output))))
    def test_duplicate_and_cache_semantics(self):
        s=snapshot(parse('\n'.join([self.event(),self.event(),self.event(sid='other')]),'s'))
        self.assertEqual(s['usage']['total_tokens'],10)
        self.assertEqual(s['usage']['input_tokens'],6)
        self.assertEqual(s['message_count'],1)
        self.assertIsNone(s['cost_usd'])
    def test_stream_final(self):
        self.assertEqual(snapshot(parse(self.event()+'\n'+self.event(output=8),'s'))['usage']['output_tokens'],8)
    def test_conflict(self):
        with self.assertRaises(ValueError):parse(self.event()+'\n'+self.event(output=2),'s')
    def test_missing_not_zero(self):
        d=json.loads(self.event());del d['message']['usage']['input_tokens']
        with self.assertRaises(ValueError):parse(json.dumps(d),'s')
