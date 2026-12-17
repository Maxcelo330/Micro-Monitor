"""Import a manually exported WhatsApp chat, without accessing browser sessions."""
import argparse
import hashlib
import json
import os
import sys
import zipfile
from pathlib import Path, PurePosixPath

from connectors.outlook import IMAGE_EXTENSIONS, safe_name

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.getenv('MICRO_MONITOR_DATA', ROOT / 'private'))
SOURCES = DATA / 'sources'
MAX_TEXT = 30 * 1024 * 1024
MAX_MEDIA = 30 * 1024 * 1024
MAX_TOTAL = 500 * 1024 * 1024

def import_export(path, group_name, sources=None):
    path = Path(path)
    group_name = group_name.strip()
    if not group_name:
        raise ValueError('Indique el nombre del grupo')
    if path.suffix.lower() == '.txt':
        if path.stat().st_size > MAX_TEXT: raise ValueError('Archivo de texto demasiado grande')
        text = path.read_bytes()
        media = []
    elif path.suffix.lower() == '.zip':
        with zipfile.ZipFile(path) as archive:
            files = [item for item in archive.infolist() if not item.is_dir()]
            transcripts = [item for item in files if PurePosixPath(item.filename.replace('\\', '/')).suffix.lower() == '.txt']
            if len(transcripts) != 1: raise ValueError('El ZIP debe contener exactamente un archivo .txt del chat')
            if transcripts[0].file_size > MAX_TEXT: raise ValueError('Archivo de texto demasiado grande')
            if sum(item.file_size for item in files) > MAX_TOTAL: raise ValueError('Exportación demasiado grande')
            text = archive.read(transcripts[0])
            media = []
            for item in files:
                name = PurePosixPath(item.filename.replace('\\', '/')).name
                if Path(name).suffix.lower() in IMAGE_EXTENSIONS:
                    if item.file_size > MAX_MEDIA: raise ValueError('Una imagen supera el tamaño permitido')
                    media.append((name, archive.read(item)))
    else:
        raise ValueError('Use un archivo TXT o ZIP exportado por WhatsApp')
    body = text.decode('utf-8-sig')
    if not body.strip(): raise ValueError('El chat está vacío')
    # No date parsing: preserve WhatsApp's original date/time and timezone as shown.
    fingerprint = hashlib.sha256(b'whatsapp-export\0' + group_name.encode('utf-8') + b'\0' + text)
    for name, content in media:
        fingerprint.update(b'\0' + name.encode('utf-8') + b'\0' + hashlib.sha256(content).digest())
    identifier = fingerprint.hexdigest()
    folder = (sources or SOURCES) / identifier
    metadata = folder / 'source.json'
    if metadata.exists(): return identifier, False
    folder.mkdir(parents=True, exist_ok=True)
    attachments = []
    for index, (name, content) in enumerate(media, 1):
        filename = f'{index:03d}_{safe_name(name)}'
        (folder / filename).write_bytes(content)
        attachments.append(filename)
    source = {'id': identifier, 'type': 'Exportación WhatsApp',
              'subject': 'Grupo: ' + group_name, 'received_at': '',
              'body': body, 'attachments': attachments,
              'verification': 'Pendiente de verificar'}
    temporary = metadata.with_suffix('.tmp')
    temporary.write_text(json.dumps(source, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(metadata)
    return identifier, True

def main():
    parser = argparse.ArgumentParser(description='Importa una exportación manual de WhatsApp a la bandeja privada.')
    parser.add_argument('file', help='Ruta al TXT o ZIP exportado por WhatsApp')
    parser.add_argument('--group', required=True, help='Nombre del grupo para identificar la fuente')
    args = parser.parse_args()
    try:
        _, created = import_export(args.file, args.group)
        print('Exportación importada.' if created else 'Esta exportación ya estaba importada.')
    except (OSError, ValueError, UnicodeError, zipfile.BadZipFile) as exc:
        print('No se pudo importar:', str(exc), file=sys.stderr)
        return 1
    return 0

if __name__ == '__main__':
    sys.exit(main())
