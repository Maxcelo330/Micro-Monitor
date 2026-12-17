import json, os, tempfile, unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
import monitor
from connectors import outlook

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
    def test_outlook_heartbeat_is_not_mistaken_for_live_after_stop(self):
        now = datetime.now(timezone.utc)
        status = monitor.DATA/'outlook-status.json'
        self.assertEqual(monitor.outlook_status(now), 'no conectado')
        (monitor.DATA/'outlook.json').write_text('{"enabled":true}', encoding='utf8')
        cfg={'enabled':True}
        status.write_text(json.dumps({'checked_at':now.isoformat(),'state':'ok','interval_seconds':60,'config_hash':outlook.config_fingerprint(cfg)}), encoding='utf8')
        self.assertEqual(monitor.outlook_status(now), 'consultando buzón')
        self.assertEqual(monitor.outlook_status(now + timedelta(minutes=4)), 'sin señal del recolector')
        status.write_text(json.dumps({'checked_at':now.isoformat(),'state':'error','interval_seconds':60,'config_hash':outlook.config_fingerprint(cfg)}), encoding='utf8')
        self.assertEqual(monitor.outlook_status(now), 'error al consultar Outlook')
        (monitor.DATA/'outlook.json').write_text('{"enabled":false}', encoding='utf8')
        self.assertEqual(monitor.outlook_status(now), 'no conectado')
    def test_config_requires_explicit_folder_and_keeps_disabled_by_default(self):
        with self.assertRaises(ValueError):
            monitor.save_outlook_settings(monitor.OutlookSettings(enabled=True,mailbox='Buzón ficticio'))
        self.assertFalse((monitor.DATA/'outlook.json').exists())
        cfg=monitor.save_outlook_settings(monitor.OutlookSettings(enabled=True,mailbox='Buzón ficticio',folder=['Reportes'],keywords=['micro']))
        self.assertEqual(cfg['folder'],['Reportes'])
        self.assertFalse(cfg['capture_all'])
        self.assertEqual(monitor.read_outlook_settings()['mailbox'],'Buzón ficticio')
    def test_outlook_old_heartbeat_does_not_claim_new_config_is_connected(self):
        now=datetime.now(timezone.utc)
        cfg=monitor.save_outlook_settings(monitor.OutlookSettings(enabled=True,mailbox='Nuevo',folder=['Reportes'],capture_all=True))
        (monitor.DATA/'outlook-status.json').write_text(json.dumps({'checked_at':now.isoformat(),'state':'ok','config_hash':outlook.config_fingerprint({'enabled':True})}),encoding='utf8')
        self.assertEqual(monitor.outlook_status(now),'esperando lectura con la configuración nueva')
    def test_updates_preserve_source_and_record_history_and_reject_stale_edit(self):
        rid,_ = monitor.store(self.sample())
        updated = monitor.update_record(rid, monitor.RecordUpdate(version=0,status='En seguimiento',confirmed=True,action='Revisión ficticia'))
        self.assertEqual(updated['version'],1)
        saved=monitor.get_records()[0]
        self.assertEqual(saved['source'],'Correo de ejemplo')
        self.assertEqual(saved['result'],'< 1 UFC')
        self.assertEqual(saved['status'],'En seguimiento')
        self.assertEqual(len(monitor.record_history(rid)),1)
        with self.assertRaises(RuntimeError):
            monitor.update_record(rid, monitor.RecordUpdate(version=0,status='Cerrado',confirmed=True,action=''))
        self.assertEqual(len(monitor.record_history(rid)),1)

if __name__=='__main__': unittest.main()
