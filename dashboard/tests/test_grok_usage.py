import csv,io,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from grok_usage import summarize,save,load,FIELDS

class GrokUsageTests(unittest.TestCase):
    def raw(self,changes=None):
        row=dict(Date='2026-12-02T03:48:00Z',User='fixture@example.test',Model='grok-bot-default',Kind='Included',Cost='-')
        row.update(dict(zip(FIELDS,map(str,[1,2,3,4,10]))));row.update(changes or {})
        f=io.StringIO();w=csv.DictWriter(f,fieldnames=list(row));w.writeheader();w.writerow(row);return f.getvalue().encode()
    def test_real_counts_no_guessed_model_cost_or_task(self):
        d=summarize(self.raw(),'fixture@example.test','2026-12-02')
        self.assertEqual(d['tokens']['Total Tokens'],10)
        for k in ['task_attribution','cost_usd','underlying_model']:self.assertIsNone(d[k])
        self.assertNotIn('fixture@example.test',json.dumps(d))
    def test_mismatch_rejected(self):
        for changes in [{'Total Tokens':'11'},{'Cache Read':'-1'}]:
            with self.assertRaises(ValueError):summarize(self.raw(changes),'fixture@example.test','2026-12-02')
    def test_unrelated_rows_excluded(self):
        for changes in [{'User':'other@example.test'},{'Model':'grok-4.7-high'},{'Date':'2026-12-01T00:00:00Z'}]:
            with self.assertRaises(ValueError):summarize(self.raw(changes),'fixture@example.test','2026-12-02')
    def test_missing_is_not_zero(self):
        raw=self.raw()+self.raw(dict.fromkeys(FIELDS,'-')).split(b'\n',1)[1]
        d=summarize(raw,'fixture@example.test','2026-12-02')
        self.assertEqual(d['missing_token_events'],1);self.assertEqual(d['events'],1)
        self.assertEqual(d['tokens']['Total Tokens'],10)
    def test_repeat_replaces_not_adds_and_lock(self):
        with tempfile.TemporaryDirectory() as d:
            save(d,self.raw(),'fixture@example.test','2026-12-02');save(d,self.raw(),'fixture@example.test','2026-12-02')
            self.assertEqual(load(d)['tokens']['Total Tokens'],10)
            with self.assertRaises(ValueError):save(d,self.raw(),'fixture@example.test','2026-12-02','bad')
            (Path(d)/'tasks.dashboard.lock').touch()
            with self.assertRaises(FileExistsError):save(d,self.raw(),'fixture@example.test','2026-12-02')
