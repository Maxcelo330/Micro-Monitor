import json, os, tempfile, unittest
from pathlib import Path
import monitor

class MonitorTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); monitor.DATA=Path(self.tmp.name); monitor.DB=monitor.DATA/'test.sqlite'; monitor.INBOX=monitor.DATA/'inbox'; monitor.init_db()
    def tearDown(self): self.tmp.cleanup()
    def sample(self): return {'type':'Desvío','sampled_at':'2026-12-16T09:00','point':'Tanque ficticio','source':'Correo de ejemplo','result':'< 1 UFC','confirmed':False}
    def test_deduplication(self):
        self.assertTrue(monitor.store(self.sample())[1]); self.assertFalse(monitor.store(self.sample())[1])
    def test_required_source(self):
        with self.assertRaises(ValueError): monitor.store({'type':'Desvío','sampled_at':'2026-12-16','point':'X'})
    def test_inbox_import_and_removal(self):
        monitor.INBOX.mkdir(); p=monitor.INBOX/'fake.json'; p.write_text(json.dumps(self.sample()),encoding='utf8'); monitor.scan_inbox(); self.assertFalse(p.exists()); self.assertEqual(len(monitor.records()),1)
    def test_invalid_json_logged_and_preserved(self):
        monitor.INBOX.mkdir(); p=monitor.INBOX/'bad.json'; p.write_text('{',encoding='utf8'); monitor.scan_inbox(); self.assertTrue((monitor.INBOX/'bad.json.error').exists())

if __name__=='__main__': unittest.main()
