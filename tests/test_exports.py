import json
import tempfile
import unittest
from email.message import EmailMessage
from pathlib import Path

from connectors.exports import ExportInbox


class ExportsTest(unittest.TestCase):
    def test_import_filter_images_archive_and_repeat(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inbox = root / 'inbox'
            inbox.mkdir()
            collector = ExportInbox(root)
            errors = []
            def poll():
                collector.scan('Analista Microbiología', lambda *args: errors.append(args))
            mail = EmailMessage()
            mail['From'] = 'Analista Microbiologia <lab@example.invalid>'
            mail.set_content('<head><style>hidden</style></head><p>Punto: Ficticio</p>', subtype='html')
            mail.add_attachment(b'image', maintype='image', subtype='png', disposition='inline')
            original = mail.as_bytes()
            (inbox/'test.eml').write_bytes(original)
            mail.replace_header('From','Otro <other@example.invalid>')
            (inbox/'other.eml').write_bytes(mail.as_bytes())
            (inbox/'chat.txt').write_text('Ejemplo', encoding='utf8')
            poll()
            self.assertFalse((root/'sources').exists())
            poll()
            (inbox/'again.eml').write_bytes(original)
            poll()
            poll()
            sources = [json.loads(p.read_text(encoding='utf8')) for p in (root/'sources').glob('*/source.json')]
            self.assertEqual(len(sources), 2)
            item = next(s for s in sources if s['type']=='Correo EML')
            self.assertEqual(item['body'],'Punto: Ficticio')
            self.assertEqual(len(item['attachments']),1)
            self.assertEqual(len(errors),1)
            self.assertEqual(len(list((root/'revisar').iterdir())),1)
            self.assertEqual(len(list((root/'procesados').iterdir())),3)
