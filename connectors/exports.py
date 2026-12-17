"""Private, file-based sources. Never fetch remote content embedded in mail."""
import hashlib
import json
import uuid
from email import policy
from email.parser import BytesParser
from html.parser import HTMLParser

from connectors import outlook, whatsapp

LIMITS = {'.eml': 64, '.txt': 30, '.zip': 500}


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('style', 'script', 'head'):
            self.hidden += 1
        if tag in ('br', 'p', 'div', 'tr'):
            self.parts.append('\n')
        elif tag in ('td', 'th'):
            self.parts.append('\t')

    def handle_endtag(self, tag):
        if tag in ('style', 'script', 'head'):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, text):
        if not self.hidden:
            self.parts.append(text)


def import_mail(path, sender, sources):
    raw = path.read_bytes()
    message = BytesParser(policy=policy.default).parsebytes(raw)
    headers = message.get_all('From', [])
    if len(headers) != 1 or len(headers[0].addresses) != 1:
        raise ValueError('Remitente ausente o ambiguo')
    origin = headers[0].addresses[0]
    if not sender or not outlook.sender_matches(sender, origin.display_name, origin.addr_spec):
        raise ValueError('El remitente no coincide con el filtro')
    sid = hashlib.sha256(b'eml\0' + raw).hexdigest()
    folder = sources / sid
    meta = folder / 'source.json'
    if meta.exists():
        return False
    body = message.get_body(preferencelist=('plain', 'html'))
    text = body.get_content() if body else ''
    if body and body.get_content_type() == 'text/html':
        parser = PlainText()
        parser.feed(text)
        parser.close()
        text = ''.join(parser.parts).strip()
    folder.mkdir(exist_ok=True, parents=True)
    images = []
    for part in message.walk():
        if part.is_multipart():
            continue
        name = outlook.safe_name(part.get_filename() or 'imagen')
        ext = '.' + part.get_content_subtype().lower()
        if not name.lower().endswith(tuple(outlook.IMAGE_EXTENSIONS)):
            if part.get_content_maintype() != 'image' or ext not in outlook.IMAGE_EXTENSIONS:
                continue
            name += ext
        name = f'{len(images)+1:03d}_{name}'
        (folder / name).write_bytes(part.get_payload(decode=True))
        images.append(name)
    data = dict(id=sid, type='Correo EML', sender_name=origin.display_name,
                sender_address=origin.addr_spec, subject=str(message.get('Subject', '')),
                body=text, received_at='', attachments=images, verification='Pendiente de verificar')
    temp = meta.with_suffix('.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False), encoding='utf8')
    temp.replace(meta)
    return True


class ExportInbox:
    def __init__(self, root):
        self.root = root
        self.seen = {}

    def scan(self, sender, log):
        inbox = self.root / 'inbox'
        inbox.mkdir(parents=True, exist_ok=True)
        current = {}
        for path in inbox.iterdir():
            ext = path.suffix.lower()
            if ext not in LIMITS or path.is_symlink() or not path.is_file():
                continue
            try:
                stat = path.stat()
                stamp = stat.st_size, stat.st_mtime_ns
                if self.seen.get(path) != stamp:
                    current[path] = stamp
                    continue
                if stat.st_size > LIMITS[ext] * 1024**2:
                    raise ValueError('Tamaño excesivo')
                if ext == '.eml':
                    import_mail(path, sender, self.root / 'sources')
                else:
                    whatsapp.import_export(path, 'Saneamientos', self.root / 'sources')
                destination = 'procesados'
            except OSError:
                continue
            except Exception as exc:
                destination = 'revisar'
                log(path.name, 'Revisar archivo y filtro de remitente. ' + type(exc).__name__)
            target = self.root / destination
            target.mkdir(exist_ok=True)
            try:
                path.rename(target / (uuid.uuid4().hex + ext))
            except OSError:
                continue
        self.seen = current
