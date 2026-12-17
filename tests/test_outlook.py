import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from connectors import outlook

class Attachments:
    Count = 1
    def Item(self, index): return self
    FileName = 'informe.png'
    def SaveAsFile(self, path): Path(path).write_bytes(b'fake image')

class Message:
    Class = 43
    Subject = 'Reporte microbiología'
    Body = 'Punto ficticio para revisar'
    EntryID = 'test-entry'
    ReceivedTime = None
    Attachments = Attachments()

class CollectorTest(unittest.TestCase):
    def test_sender_only_images_and_rejection(self):
        class Report(Message):
            SenderName = 'ANALISTA  MICROBIOLOGIA'
            Subject = Body = ''
            SenderEmailAddress = 'lab@example.invalid'
        with tempfile.TemporaryDirectory() as tmp, patch.object(outlook, 'SOURCES', Path(tmp)):
            self.assertTrue(outlook.collect(Report(), 'store', 'Inbox', ['ignored'], sender='Analista Microbiología'))
            source = json.loads(next(Path(tmp).glob('*/source.json')).read_text(encoding='utf8'))
            self.assertEqual(source['sender_address'], Report.SenderEmailAddress)
            self.assertEqual(len(source['attachments']), 1)
            self.assertFalse(outlook.collect(Message(), 'other', 'Inbox', ['micro'], True, 'Analista Microbiología'))

    def test_address_exact(self):
        self.assertTrue(outlook.sender_matches('LAB@example.invalid', '', 'lab@example.invalid'))
        self.assertFalse(outlook.sender_matches('lab@example.invalid', 'lab@example.invalid', 'other@example.invalid'))
        self.assertFalse(outlook.sender_matches('Analista Microbiología', 'Ex Analista Microbiología', ''))

    def test_folder_discovery_only_returns_names_and_limits_depth(self):
        class FolderCollection:
            def __init__(self, items): self.items=items; self.Count=len(items)
            def Item(self, index): return self.items[index-1]
        class Folder:
            def __init__(self, name, children=()): self.Name=name; self.Folders=FolderCollection(children)
        tree=Folder('mailbox',[Folder('Inbox',[Folder('Micro',[Folder('2026')])]),Folder('Reports')])
        found=outlook.folder_paths(tree,limit=10,max_depth=2)
        self.assertEqual(found['folders'],[['Inbox'],['Inbox','Micro'],['Reports']])
        self.assertTrue(found['truncated'])
        self.assertEqual(outlook.folder_paths(tree,limit=1)['folders'],[['Inbox']])
    def test_capture_image_and_deduplicate(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(outlook, 'SOURCES', Path(tmp)):
            self.assertTrue(outlook.collect(Message(), 'store', 'Inbox', ['microbiología']))
            self.assertFalse(outlook.collect(Message(), 'store', 'Inbox', ['microbiología']))
            files = list(Path(tmp).glob('*/source.json'))
            self.assertEqual(len(files), 1)
            source = json.loads(files[0].read_text(encoding='utf8'))
            self.assertEqual(source['verification'], 'Pendiente de verificar')
            self.assertTrue((files[0].parent / source['attachments'][0]).is_file())
    def test_unrelated_mail_is_not_captured(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(outlook, 'SOURCES', Path(tmp)):
            self.assertFalse(outlook.collect(Message(), 'store', 'Inbox', ['saneamiento']))
            self.assertEqual(list(Path(tmp).iterdir()), [])
    def test_images_only_email_can_be_captured_from_designated_folder(self):
        class ImageOnly(Message):
            Subject='Informe'; Body='Ver adjunto'; EntryID='image-only'
        with tempfile.TemporaryDirectory() as tmp, patch.object(outlook, 'SOURCES', Path(tmp)):
            self.assertFalse(outlook.collect(ImageOnly(), 'store', 'reports', ['microbiología']))
            self.assertTrue(outlook.collect(ImageOnly(), 'store', 'reports', [], capture_all=True))
            source=json.loads(next(Path(tmp).glob('*/source.json')).read_text(encoding='utf8'))
            self.assertEqual(source['body'],'Ver adjunto')
            self.assertTrue((next(Path(tmp).iterdir()) / source['attachments'][0]).is_file())
    def test_keyword_can_match_attachment_filename(self):
        class ReportImage(Attachments): FileName='microbiologia.png'
        class ImageOnly(Message):
            Subject='Informe'; Body='Ver adjunto'; EntryID='attachment-name'; Attachments=ReportImage()
        with tempfile.TemporaryDirectory() as tmp, patch.object(outlook, 'SOURCES', Path(tmp)):
            self.assertTrue(outlook.collect(ImageOnly(), 'store', 'reports', ['microbiologia']))
    def test_cycle_records_success_and_partial_failure(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(outlook, 'DATA', Path(tmp)), patch.object(outlook, 'HEARTBEAT', Path(tmp)/'status.json'):
            with patch.object(outlook, 'scan', return_value=(2,0)):
                self.assertEqual(outlook.run_cycle({'interval_seconds':45}),45)
                self.assertEqual(json.loads(outlook.HEARTBEAT.read_text(encoding='utf8'))['state'],'ok')
            with patch.object(outlook, 'scan', return_value=(1,1)):
                outlook.run_cycle({'interval_seconds':45})
                self.assertEqual(json.loads(outlook.HEARTBEAT.read_text(encoding='utf8'))['state'],'error')
    def test_cycle_failure_is_not_reported_as_connected(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(outlook, 'DATA', Path(tmp)), patch.object(outlook, 'HEARTBEAT', Path(tmp)/'status.json'):
            with patch.object(outlook, 'scan', side_effect=RuntimeError('private detail')):
                outlook.run_cycle({})
            status=outlook.HEARTBEAT.read_text(encoding='utf8')
            self.assertEqual(json.loads(status)['state'],'error')
            self.assertNotIn('private detail',status)
