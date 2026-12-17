"""Locally transcribe captured images with an explicitly installed Tesseract."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.getenv('MICRO_MONITOR_DATA', ROOT / 'private'))
SOURCES = DATA / 'sources'
HEARTBEAT = DATA / 'ocr-status.json'
IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tif', '.tiff', '.webp'}

def write_status(state, processed=0, failed=0):
    DATA.mkdir(parents=True, exist_ok=True)
    payload = {'state':state, 'processed':processed, 'failed':failed, 'checked_at':datetime.now(timezone.utc).isoformat()}
    temp = HEARTBEAT.with_suffix('.tmp')
    temp.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
    temp.replace(HEARTBEAT)

def executable():
    override = os.environ.get('MICRO_MONITOR_TESSERACT')
    if override:
        return override if Path(override).is_file() else None
    found = shutil.which('tesseract')
    if found: return found
    default = Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'Tesseract-OCR' / 'tesseract.exe'
    return str(default) if default.is_file() else None

def transcribe(image, command, language='spa'):
    env = os.environ.copy()
    custom_data = DATA / 'tessdata'
    if (custom_data / (language + '.traineddata')).is_file():
        env['TESSDATA_PREFIX'] = str(custom_data.resolve())
    completed = subprocess.run([command, str(image), 'stdout', '-l', language], capture_output=True, timeout=120, check=False, env=env)
    if completed.returncode:
        raise RuntimeError('El motor OCR devolvió un error. Compruebe el idioma instalado y el archivo de imagen.')
    return completed.stdout.decode('utf-8', errors='replace').strip()

def scan(command, language='spa'):
    done = failed = 0
    for metadata in SOURCES.glob('*/source.json'):
        try:
            source = json.loads(metadata.read_text(encoding='utf-8'))
            for name in source.get('attachments', []):
                if not isinstance(name, str) or name != Path(name).name or Path(name).suffix.lower() not in IMAGE_EXTENSIONS:
                    continue
                image = metadata.parent / name
                if not image.is_file(): continue
                digest = hashlib.sha256(image.read_bytes()).hexdigest()
                sidecar = metadata.parent / (name + '.ocr.json')
                if sidecar.exists():
                    try:
                        previous = json.loads(sidecar.read_text(encoding='utf-8'))
                        if previous.get('image_sha256') == digest and previous.get('language') == language: continue
                    except (OSError, ValueError): pass
                try:
                    text = transcribe(image, command, language)
                    payload = {'image_sha256': digest, 'language': language, 'text': text,
                               'note': 'Texto generado por OCR; pendiente de verificar con la imagen.'}
                    temp = sidecar.with_suffix('.tmp')
                    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
                    temp.replace(sidecar)
                    done += 1
                except (OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
                    failed += 1
                    print(f'OCR no procesó una imagen: {type(exc).__name__}', file=sys.stderr, flush=True)
        except (OSError, ValueError, TypeError):
            failed += 1
    return done, failed

def run_cycle():
    command = executable()
    if not command:
        write_status('unavailable')
        return
    write_status('processing')
    done, failed = scan(command)
    write_status('error' if failed else 'ok', done, failed)

def worker(stop):
    while not stop.is_set():
        try: run_cycle()
        except Exception as exc:
            try: write_status('error', failed=1)
            except OSError: pass
            print(f'Error OCR: {type(exc).__name__}', file=sys.stderr, flush=True)
        stop.wait(60)

def main():
    parser = argparse.ArgumentParser(description='Procesa imágenes locales con Tesseract.')
    parser.add_argument('--language', default='spa')
    parser.add_argument('--watch', action='store_true', help='Repetir cada minuto')
    args = parser.parse_args()
    command = executable()
    if not command:
        print('No se encontró Tesseract. Instale el programa y el idioma español.', file=sys.stderr)
        return 1
    while True:
        done, failed = scan(command, args.language)
        print(f'OCR: {done} imagen(es) procesadas; {failed} error(es).', flush=True)
        if not args.watch: return 1 if failed else 0
        time.sleep(60)

if __name__ == '__main__': sys.exit(main())
