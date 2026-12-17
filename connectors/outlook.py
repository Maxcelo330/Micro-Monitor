"""Read-only Outlook classic collector, disabled until explicitly configured.

The service runs this worker under the signed-in Windows user. It uses the
supported Outlook Object Model, never reads browser sessions or credentials.
"""
import hashlib
import json
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.getenv('MICRO_MONITOR_DATA', ROOT / 'private'))
CONFIG = DATA / 'outlook.json'
SOURCES = DATA / 'sources'
HEARTBEAT = DATA / 'outlook-status.json'
IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tif', '.tiff', '.webp'}

def mailbox_names(namespace):
    """List display names only; does not access email content."""
    folders = namespace.Folders
    return [str(folders.Item(i).Name) for i in range(1, min(folders.Count, 100) + 1)]

def folder_paths(root, limit=300, max_depth=4):
    paths = []
    truncated = False
    def walk(folder, prefix):
        nonlocal truncated
        children = folder.Folders
        for i in range(1, children.Count + 1):
            if len(paths) >= limit:
                truncated = True
                return
            child = children.Item(i)
            path = prefix + [str(child.Name)]
            paths.append(path)
            if len(path) < max_depth: walk(child, path)
            elif child.Folders.Count: truncated = True
    walk(root, [])
    return {'folders': paths, 'truncated': truncated}

def discover(mailbox=None):
    """Inspect an already-running Outlook profile, without opening messages."""
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    try:
        app = win32com.client.GetActiveObject('Outlook.Application')
        namespace = app.GetNamespace('MAPI')
        if mailbox is None: return {'mailboxes': mailbox_names(namespace)}
        if mailbox not in mailbox_names(namespace): raise LookupError('Buzón no encontrado')
        return folder_paths(namespace.Folders.Item(mailbox))
    finally:
        pythoncom.CoUninitialize()

def config_fingerprint(config):
    return hashlib.sha256(json.dumps(config, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')).hexdigest()

def write_status(state, message, added=0, interval=60, config=None):
    DATA.mkdir(parents=True, exist_ok=True)
    data = {'state': state, 'message': message, 'added': added,
            'checked_at': datetime.now(timezone.utc).isoformat(), 'interval_seconds': interval}
    if config is not None: data['config_hash'] = config_fingerprint(config)
    tmp = HEARTBEAT.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    tmp.replace(HEARTBEAT)

def safe_name(name):
    name = re.sub(r'[^\w. -]', '_', Path(str(name)).name, flags=re.UNICODE).strip(' .')
    return name[:120] or 'imagen'

def source_id(store_id, entry_id):
    return hashlib.sha256((str(store_id) + '\0' + str(entry_id)).encode()).hexdigest()

def matches(subject, body, keywords, attachment_names=()):
    content = (str(subject or '') + '\n' + str(body or '') + '\n' + '\n'.join(attachment_names)).casefold()
    return any(str(word).strip().casefold() in content for word in keywords if str(word).strip())

def sender_matches(expected, name, address):
    if '@' in expected:
        return expected.strip().casefold() == address.strip().casefold()
    def words(value):
        plain = unicodedata.normalize('NFKD', value.casefold())
        return re.findall(r'[a-z0-9]+', ''.join(c for c in plain if not unicodedata.combining(c)))
    target = words(expected)
    return bool(target) and target == words(name)

def collect(message, store_id, folder_path, keywords, capture_all=False, sender=''):
    if getattr(message, 'Class', None) != 43:
        return False
    name_from = str(getattr(message, 'SenderName', '') or '')
    address = str(getattr(message, 'SenderEmailAddress', '') or '')
    if getattr(message, 'SenderEmailType', '') == 'EX':
        try:
            address = str(message.PropertyAccessor.GetProperty(
                'http://schemas.microsoft.com/mapi/proptag/0x5D01001F') or '')
        except Exception:
            address = ''
            if '@' in sender:
                user = message.Sender.GetExchangeUser()
                if not user: raise ValueError('Dirección SMTP no disponible')
                address = str(user.PrimarySmtpAddress or '')
    if sender and not sender_matches(sender, name_from, address):
        return False
    identifier = source_id(store_id, message.EntryID)
    folder = SOURCES / identifier
    metadata = folder / 'source.json'
    if metadata.exists():
        return False
    subject, body = str(message.Subject or ''), str(message.Body or '')
    attachment_names = [str(message.Attachments.Item(i).FileName or '') for i in range(1, message.Attachments.Count + 1)]
    if not sender and capture_all is not True and not matches(subject, body, keywords, attachment_names):
        return False
    folder.mkdir(parents=True, exist_ok=True)
    images = []
    for index in range(1, message.Attachments.Count + 1):
        attachment = message.Attachments.Item(index)
        name = safe_name(attachment.FileName)
        if Path(name).suffix.lower() not in IMAGE_EXTENSIONS:
            continue
        filename = f'{index:03d}_{name}'
        attachment.SaveAsFile(str((folder / filename).resolve()))
        images.append(filename)
    received = message.ReceivedTime.isoformat() if message.ReceivedTime else ''
    payload = {'id': identifier, 'type': 'Correo Outlook', 'subject': subject,
               'sender_name': name_from, 'sender_address': address, 'received_at': received, 'folder': folder_path, 'body': body,
               'attachments': images, 'verification': 'Pendiente de verificar'}
    temp = metadata.with_suffix('.tmp')
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(metadata)
    return True

def scan(config):
    import pythoncom
    import win32com.client
    mailbox = str(config.get('mailbox', '')).strip()
    folder_parts = config.get('folder', [])
    keywords = config.get('keywords', [])
    sender = config.get('sender', '').strip()
    capture_all = config.get('capture_all', False)
    if (not mailbox or not isinstance(folder_parts, list) or not folder_parts or
        not all(isinstance(part,str) and part.strip() for part in folder_parts) or
        not isinstance(keywords, list) or not all(isinstance(x,str) for x in keywords) or
        not isinstance(capture_all, bool) or (not sender and not capture_all and not any(x.strip() for x in keywords))):
        raise ValueError('Configure mailbox, folder y keywords o capture_all en private/outlook.json')
    pythoncom.CoInitialize()
    try:
        outlook = win32com.client.Dispatch('Outlook.Application')
        namespace = outlook.GetNamespace('MAPI')
        folder = namespace.Folders.Item(mailbox)
        for part in folder_parts:
            folder = folder.Folders.Item(str(part))
        items = folder.Items
        added = 0
        failed = 0
        for index in range(1, items.Count + 1):
            try:
                added += int(collect(items.Item(index), folder.StoreID, '/'.join(folder_parts), keywords, capture_all, sender))
            except Exception as exc:
                failed += 1
                print(f'No se pudo leer el elemento {index}: {type(exc).__name__}', file=sys.stderr, flush=True)
        if failed:
            print(f'Outlook: {failed} elemento(s) fallaron; se reintentarán en el próximo ciclo.', file=sys.stderr, flush=True)
        return added, failed
    finally:
        pythoncom.CoUninitialize()

def run_cycle(config):
    """Process one explicitly configured folder and persist an honest status."""
    interval = max(30, min(3600, int(config.get('interval_seconds', 60))))
    try:
        write_status('starting', 'Consultando Outlook clásico.', interval=interval, config=config)
        added, failed = scan(config)
        if failed:
            write_status('error', f'{failed} correo(s) no se pudieron leer; se reintentará.', added, interval, config=config)
        else:
            write_status('ok', 'Buzón consultado correctamente.', added, interval, config=config)
        return interval
    except Exception as exc:
        write_status('error', 'No se pudo consultar Outlook. Revise el perfil y el registro del servicio.', interval=interval, config=config)
        print(f'Error de Outlook: {type(exc).__name__}', file=sys.stderr, flush=True)
        return interval

def worker(stop):
    """Retry configured Outlook while the local app runs; never activate itself."""
    while not stop.is_set():
        try:
            if not CONFIG.is_file():
                stop.wait(10)
                continue
            config = json.loads(CONFIG.read_text(encoding='utf-8-sig'))
            if config.get('enabled') is not True:
                stop.wait(10)
                continue
            interval = run_cycle(config)
            stop.wait(interval)
        except Exception as exc:
            try: write_status('error', 'Configuración de Outlook inválida o no accesible.')
            except OSError: pass
            print(f'Error de configuración Outlook: {type(exc).__name__}', file=sys.stderr, flush=True)
            stop.wait(30)

def main():
    sys.exit('El conector ahora se inicia con el servicio Micro Monitor. Configure private/outlook.json e inicie scripts/start.ps1.')

if __name__ == '__main__':
    main()
