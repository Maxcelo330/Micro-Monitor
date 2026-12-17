import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from connectors import ocr

class OCRTest(unittest.TestCase):
    def test_cycle_reports_unavailable_engine(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(ocr,'DATA',Path(tmp)), patch.object(ocr,'HEARTBEAT',Path(tmp)/'status.json'), patch.object(ocr,'executable',return_value=None):
            ocr.run_cycle()
            status=json.loads(ocr.HEARTBEAT.read_text(encoding='utf8'))
            self.assertEqual(status['state'],'unavailable')
    def test_process_retry_and_cache(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(ocr, 'SOURCES', Path(tmp)):
            source = Path(tmp) / ('a' * 64)
            source.mkdir()
            (source / 'source.json').write_text(json.dumps({'attachments':['image.png']}), encoding='utf8')
            (source / 'image.png').write_bytes(b'fake image')
            with patch.object(ocr, 'transcribe', side_effect=RuntimeError('test')):
                self.assertEqual(ocr.scan('fake'), (0, 1))
                self.assertFalse((source / 'image.png.ocr.json').exists())
            with patch.object(ocr, 'transcribe', return_value='texto ficticio') as call:
                self.assertEqual(ocr.scan('fake'), (1, 0))
                self.assertEqual(ocr.scan('fake'), (0, 0))
                self.assertEqual(call.call_count, 1)
            record = json.loads((source / 'image.png.ocr.json').read_text(encoding='utf8'))
            self.assertEqual(record['text'], 'texto ficticio')
            self.assertIn('pendiente de verificar', record['note'])
    def test_ignores_path_traversal(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(ocr, 'SOURCES', Path(tmp)):
            source = Path(tmp) / 'source'; source.mkdir()
            (source / 'source.json').write_text(json.dumps({'attachments':['../secret.png']}), encoding='utf8')
            with patch.object(ocr, 'transcribe') as call:
                self.assertEqual(ocr.scan('fake'), (0, 0))
                call.assert_not_called()
