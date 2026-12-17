import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from connectors import whatsapp
from extractors.whatsapp_chat import split_chat
import monitor

class WhatsAppExportTest(unittest.TestCase):
    def test_import_and_repeat_with_media(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(whatsapp, 'SOURCES', Path(tmp) / 'sources'):
            export = Path(tmp) / 'chat.zip'
            with zipfile.ZipFile(export, 'w') as z:
                z.writestr('_chat.txt', '16/12/2026, 09:00 - Persona ficticia: Limpieza informada')
                z.writestr('../foto.png', b'fake image')
            sid, created = whatsapp.import_export(export, 'Grupo ficticio')
            self.assertTrue(created)
            self.assertFalse(whatsapp.import_export(export, 'Grupo ficticio')[1])
            source = json.loads((whatsapp.SOURCES / sid / 'source.json').read_text(encoding='utf8'))
            self.assertIn('Limpieza informada', source['body'])
            self.assertEqual(source['received_at'], '')
            self.assertEqual((whatsapp.SOURCES / sid / source['attachments'][0]).read_bytes(), b'fake image')
            self.assertFalse((Path(tmp) / 'foto.png').exists())

    def test_invalid_zip_does_not_import(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(whatsapp, 'SOURCES', Path(tmp) / 'sources'):
            export = Path(tmp) / 'chat.zip'
            with zipfile.ZipFile(export, 'w') as z:
                z.writestr('a.txt', 'one')
                z.writestr('b.txt', 'two')
            with self.assertRaises(ValueError): whatsapp.import_export(export, 'Grupo')
            self.assertFalse(whatsapp.SOURCES.exists())

    def test_split_preserves_android_ios_and_unrecognized_text(self):
        body=('Aviso sin fecha\n16/12/2026, 09:00 - Persona: Primera línea\ncontinuación\n'
              '[17/12/2026, 10:25:00] Otra persona: Mensaje siguiente\n')
        chunks=split_chat(body)
        self.assertEqual(len(chunks),3)
        self.assertEqual(''.join(chunks),body)
        self.assertIn('continuación',chunks[1])
        self.assertEqual(split_chat('formato desconocido\ntexto\n'),['formato desconocido\ntexto\n'])

    def test_message_pagination_reads_export_without_interpreting_dates(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(monitor, 'DATA', Path(tmp)):
            sid='a'*64
            directory=Path(tmp)/'sources'/sid;directory.mkdir(parents=True)
            body='16/12/2026, 09:00 - Persona: Actividad\n17/12/2026, 10:00 - Otra: Hecho\n'
            (directory/'source.json').write_text(json.dumps({'id':sid,'type':'Exportación WhatsApp','body':body}),encoding='utf8')
            page=monitor.source_messages(sid,offset=1,limit=1)
            self.assertEqual(page['total'],2)
            self.assertEqual(page['messages'][0]['index'],1)
            self.assertIn('17/12/2026, 10:00',page['messages'][0]['text'])
