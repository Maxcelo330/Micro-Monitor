"""Micro Monitor: local collector and dashboard service."""
from __future__ import annotations
import hashlib, json, os, sqlite3, threading, time
import re
import uuid
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import notifications
from extractors.labeled import suggest
from extractors.whatsapp_chat import split_chat
from connectors import outlook, ocr
from connectors.exports import ExportInbox, LIMITS

ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv("MICRO_MONITOR_DATA", ROOT / "private"))
INBOX, DB = DATA / "inbox", DATA / "micro_monitor.sqlite3"
WEB = ROOT / "web"
STOP = threading.Event()
FIELDS = ("type", "sampled_at", "result_date", "equipment", "point", "result", "person", "status", "action", "subject", "source", "activity", "evidence", "deviation_id", "confirmed")
STATUSES = {"Pendiente", "En seguimiento", "Cerrado", "Realizado"}

@contextmanager
def connect():
    DATA.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB, timeout=10)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()

def init_db():
    with connect() as c:
        c.executescript('''CREATE TABLE IF NOT EXISTS records (id TEXT PRIMARY KEY, type TEXT NOT NULL, sampled_at TEXT, result_date TEXT, date TEXT, equipment TEXT, point TEXT NOT NULL, result TEXT, person TEXT, status TEXT NOT NULL, action TEXT, subject TEXT, source TEXT NOT NULL, activity TEXT, evidence TEXT, deviation_id TEXT, confirmed INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS errors (id INTEGER PRIMARY KEY, file TEXT, message TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS record_history (id INTEGER PRIMARY KEY, record_id TEXT NOT NULL, changed_at TEXT NOT NULL, before_json TEXT NOT NULL, after_json TEXT NOT NULL);''')
        if 'version' not in {row['name'] for row in c.execute('PRAGMA table_info(records)')}:
            c.execute('ALTER TABLE records ADD COLUMN version INTEGER NOT NULL DEFAULT 0')

def normalize(raw):
    if not isinstance(raw, dict): raise ValueError("Cada registro debe ser un objeto JSON")
    kind = str(raw.get("type", "")).strip()
    if kind not in ("Desvío", "Saneamiento"): raise ValueError("type debe ser Desvío o Saneamiento")
    item = {k: (str(raw.get(k) or "").strip()[:4000] if k != "confirmed" else bool(raw.get(k, False))) for k in FIELDS}
    item["type"] = kind
    item["date"] = item["sampled_at"] or item["result_date"] or str(raw.get("date") or "")
    item["status"] = item["status"] or "Pendiente"
    if item["status"] not in STATUSES: raise ValueError("Estado no permitido")
    if not item["point"] or not item["source"]: raise ValueError("point y source son obligatorios")
    if kind == "Desvío" and not (item["sampled_at"] or raw.get("date")): raise ValueError("Indica sampled_at o date")
    if kind == "Saneamiento" and not item["date"]: raise ValueError("Indica date para el saneamiento")
    fingerprint = json.dumps(item, sort_keys=True, ensure_ascii=False)
    item["id"] = hashlib.sha256(fingerprint.encode()).hexdigest()
    item["created_at"] = datetime.now(timezone.utc).isoformat()
    return item

def store(raw):
    item = normalize(raw)
    columns = ("id",) + FIELDS + ("date", "created_at")
    vals = [int(item[k]) if k == "confirmed" else item[k] for k in columns]
    with connect() as c:
        cur = c.execute(f"INSERT OR IGNORE INTO records ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})", vals)
    return item["id"], cur.rowcount == 1

def get_records():
    with connect() as c: return [dict(r) for r in c.execute("SELECT * FROM records ORDER BY COALESCE(sampled_at,date,created_at) DESC")]

def record_error(file, message):
    with connect() as c: c.execute("INSERT INTO errors(file,message,created_at) VALUES(?,?,?)", (file, str(message)[:1000], datetime.now(timezone.utc).isoformat()))

def scan_inbox():
    INBOX.mkdir(parents=True, exist_ok=True)
    for path in INBOX.glob("*.json"):
        try:
            payload = json.loads(path.read_text(encoding="utf-8-sig"))
            for row in payload if isinstance(payload, list) else [payload]: store(row)
            path.unlink()
        except Exception as exc:
            record_error(path.name, exc)
            failed = path.with_suffix(path.suffix + ".error")
            try: path.replace(failed)
            except OSError: pass

def watcher():
    exports = ExportInbox(DATA)
    while not STOP.is_set():
        try:
            scan_inbox()
            try:
                exports.scan(read_outlook_settings()['sender'], record_error)
            except Exception as exc:
                record_error('exports', type(exc).__name__)
            notifications.scan_sources()
            with connect() as c:
                for row in c.execute("SELECT id,created_at FROM records WHERE type='Desvío'"):
                    notifications.register_event('deviation:'+row['id'], datetime.fromisoformat(row['created_at']).timestamp())
        except Exception as exc: record_error("watcher", exc)
        STOP.wait(3)

def push_worker():
    while not STOP.is_set():
        try: notifications.dispatch()
        except Exception as exc: record_error('push', type(exc).__name__)
        STOP.wait(5)

@asynccontextmanager
async def lifespan(app):
    init_db(); notifications.init(); notifications.key(); INBOX.mkdir(parents=True, exist_ok=True); STOP.clear()
    thread = threading.Thread(target=watcher, daemon=True); thread.start()
    push = threading.Thread(target=push_worker, daemon=True); push.start()
    mail = threading.Thread(target=outlook.worker, args=(STOP,), daemon=True); mail.start()
    images = threading.Thread(target=ocr.worker, args=(STOP,), daemon=True); images.start()
    yield
    STOP.set(); thread.join(timeout=2); push.join(timeout=2); mail.join(timeout=2); images.join(timeout=2)

app = FastAPI(title="Micro Monitor", version="1.0.0", lifespan=lifespan)
app.mount("/assets", StaticFiles(directory=WEB), name="assets")

class NewRecord(BaseModel):
    type: str
    point: str
    source: str
    sampled_at: str = ""
    result_date: str = ""
    date: str = ""
    equipment: str = ""
    result: str = ""
    person: str = ""
    status: str = "Pendiente"
    action: str = ""
    subject: str = ""
    activity: str = ""
    evidence: str = ""
    deviation_id: str = ""
    confirmed: bool = False

class RecordUpdate(BaseModel):
    version: int = Field(ge=0)
    status: str
    confirmed: bool
    action: str = Field(default='', max_length=4000)

class OutlookSettings(BaseModel):
    enabled: bool = False
    mailbox: str = Field(default='', max_length=300)
    folder: list[str] = Field(default_factory=list, max_length=20)
    sender: str = Field(default="", max_length=300)
    keywords: list[str] = Field(default_factory=list, max_length=50)
    capture_all: bool = False
    interval_seconds: int = Field(default=60, ge=30, le=3600)

class OutlookDiscovery(BaseModel):
    mailbox: str | None = Field(default=None, max_length=300)

def save_outlook_settings(settings):
    data = settings.model_dump()
    data['mailbox'] = data['mailbox'].strip()
    data['folder'] = [value.strip() for value in data['folder'] if value.strip()]
    data['sender'] = data['sender'].strip()
    if data['sender']:
        data['capture_all'] = False
        data['keywords'] = []
    data['keywords'] = [value.strip() for value in data['keywords'] if value.strip()]
    if any(len(x)>300 for x in data['folder']+data['keywords']): raise ValueError('Carpeta o palabra demasiado larga')
    if data['enabled'] and (not data['mailbox'] or not data['folder'] or (not data['sender'] and not data['capture_all'] and not data['keywords'])):
        raise ValueError('Indica buzón, carpeta y remitente o palabras clave, o selecciona la carpeta dedicada.')
    DATA.mkdir(parents=True, exist_ok=True)
    temp = DATA / ('outlook.' + uuid.uuid4().hex + '.tmp')
    try:
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        temp.replace(DATA / 'outlook.json')
    finally:
        if temp.exists(): temp.unlink()
    return data

def update_record(record_id, update):
    if update.status not in STATUSES: raise ValueError('Estado no permitido')
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        before = c.execute('SELECT status, confirmed, action, version FROM records WHERE id=?', (record_id,)).fetchone()
        if before is None: raise LookupError('Registro no encontrado')
        if before['version'] != update.version: raise RuntimeError('El registro cambió; recarga antes de guardar')
        old = dict(before)
        new = {'status':update.status, 'confirmed':int(update.confirmed), 'action':update.action.strip(), 'version':update.version+1}
        if all(old[k] == new[k] for k in ('status','confirmed','action')): return old
        c.execute('UPDATE records SET status=?, confirmed=?, action=?, version=? WHERE id=?', (new['status'],new['confirmed'],new['action'],new['version'],record_id))
        c.execute('INSERT INTO record_history(record_id,changed_at,before_json,after_json) VALUES(?,?,?,?)', (record_id,datetime.now(timezone.utc).isoformat(),json.dumps(old,ensure_ascii=False),json.dumps(new,ensure_ascii=False)))
        return new

@app.get("/")
def home(): return FileResponse(WEB / "index.html")

@app.get('/sw.js')
def service_worker(): return FileResponse(WEB / 'sw.js', headers={'Cache-Control':'no-cache'})

@app.get('/api/push/key')
def push_key(): return {'public_key': notifications.key()}

@app.post('/api/push/subscribe')
def push_subscribe(subscription: dict, request: Request):
    require_push_header(request)
    try:
        notifications.scan_sources()
        with connect() as c:
            for row in c.execute("SELECT id,created_at FROM records WHERE type='Desvío'"):
                notifications.register_event('deviation:'+row['id'], datetime.fromisoformat(row['created_at']).timestamp())
        notifications.subscribe(subscription)
    except (ValueError, TypeError): raise HTTPException(422, 'Suscripción no válida')
    return {'subscribed': True}

@app.post('/api/push/unsubscribe')
def push_unsubscribe(subscription: dict, request: Request):
    require_push_header(request)
    endpoint = subscription.get('endpoint')
    if not isinstance(endpoint, str) or len(endpoint)>4096: raise HTTPException(422, 'Suscripción no válida')
    notifications.unsubscribe(endpoint)
    return {'subscribed': False}

@app.post('/api/push/test')
def push_test(request: Request):
    require_push_header(request)
    if not notifications.summary()['devices']: raise HTTPException(409, 'Primero activa las notificaciones en el dispositivo.')
    notifications.register_event('test:'+uuid.uuid4().hex, time.time()+0.01)
    return {'queued':True}

def require_push_header(request):
    if request.headers.get('X-Micro-Monitor') != 'push': raise HTTPException(403, 'Solicitud no válida')

@app.get('/api/outlook/settings')
def read_outlook_settings():
    path=DATA / 'outlook.json'
    if not path.exists(): return OutlookSettings(sender='Analista Microbiología').model_dump()
    try: return OutlookSettings.model_validate_json(path.read_text(encoding='utf-8-sig')).model_dump()
    except (OSError, ValueError): raise HTTPException(500, 'No se puede leer la configuración de Outlook.')

@app.put('/api/outlook/settings')
def put_outlook_settings(settings: OutlookSettings, request: Request):
    if request.headers.get('X-Micro-Monitor') != 'outlook-settings': raise HTTPException(403, 'Solicitud no válida')
    try: return save_outlook_settings(settings)
    except ValueError as exc: raise HTTPException(422, str(exc))

@app.post('/api/outlook/discover')
def discover_outlook(query: OutlookDiscovery, request: Request):
    if request.headers.get('X-Micro-Monitor') != 'outlook-settings': raise HTTPException(403, 'Solicitud no válida')
    try: return outlook.discover(query.mailbox)
    except LookupError: raise HTTPException(404, 'No se encontró ese buzón en Outlook clásico.')
    except Exception: raise HTTPException(503, 'No se pudo acceder a Outlook clásico. Ábrelo con el perfil autorizado y vuelve a intentar.')

@app.get("/api/records")
def records():
    return get_records()

@app.post("/api/records")
def create_record(record: NewRecord):
    try: rid, created = store(record.model_dump())
    except ValueError as exc: raise HTTPException(422, str(exc))
    return {"id": rid, "created": created}

@app.patch('/api/records/{record_id}')
def edit_record(record_id: str, update: RecordUpdate, request: Request):
    if request.headers.get('X-Micro-Monitor') != 'update': raise HTTPException(403, 'Solicitud no válida')
    try: return update_record(record_id, update)
    except ValueError as exc: raise HTTPException(422, str(exc))
    except LookupError as exc: raise HTTPException(404, str(exc))
    except RuntimeError as exc: raise HTTPException(409, str(exc))

@app.get('/api/records/{record_id}/history')
def record_history(record_id: str):
    with connect() as c:
        rows = c.execute('SELECT changed_at,before_json,after_json FROM record_history WHERE record_id=? ORDER BY id DESC', (record_id,)).fetchall()
    return [{'changed_at':r['changed_at'], 'before':json.loads(r['before_json']), 'after':json.loads(r['after_json'])} for r in rows]

@app.post('/api/exports/{extension}')
async def receive_export(extension: str, request: Request):
    ext = '.' + extension.lower()
    if request.headers.get('X-Micro-Monitor') != 'export' or ext not in LIMITS:
        raise HTTPException(403)
    token = uuid.uuid4().hex
    temp = INBOX / (token + '.part')
    try:
        with temp.open('xb') as output:
            async for chunk in request.stream():
                if output.tell() + len(chunk) > LIMITS[ext] * 1024**2:
                    raise HTTPException(413)
                output.write(chunk)
            if not output.tell():
                raise HTTPException(422)
        temp.rename(INBOX / (token + ext))
    finally:
        temp.unlink(missing_ok=True)
    return {'queued': True}


@app.get("/api/status")
def status():
    with connect() as c:
        count = c.execute("SELECT count(*) FROM records").fetchone()[0]
        last = c.execute("SELECT max(created_at) FROM records").fetchone()[0]
        errors = c.execute("SELECT count(*) FROM errors").fetchone()[0]
    return {"running": True, "records": count, "last_update": last, "errors": errors, "push": notifications.summary(), "connectors": {"outlook": outlook_status(), "whatsapp": "no conectado", "ocr": ocr_status()}}

def ocr_status():
    try:
        data = json.loads((DATA / 'ocr-status.json').read_text(encoding='utf-8'))
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(data['checked_at'])).total_seconds()
        if age < -60 or age > 600: return 'sin señal reciente'
        return {'ok':'listo', 'processing':'procesando imágenes', 'error':'error al procesar', 'unavailable':'motor no disponible'}.get(data.get('state'), 'estado desconocido')
    except (OSError, ValueError, TypeError, KeyError): return 'sin señal reciente'

def outlook_status(now=None):
    try:
        config_path = DATA / 'outlook.json'
        if not config_path.exists(): return 'no conectado'
        config = json.loads(config_path.read_text(encoding='utf-8-sig'))
        if not isinstance(config, dict): return 'configuración inválida'
        if config.get('enabled') is not True: return 'no conectado'
        data = json.loads((DATA / 'outlook-status.json').read_text(encoding='utf-8'))
        if data.get('config_hash') != outlook.config_fingerprint(config): return 'esperando lectura con la configuración nueva'
        checked = datetime.fromisoformat(data['checked_at'])
        age = ((now or datetime.now(timezone.utc)) - checked).total_seconds()
        interval = max(30, min(int(data.get('interval_seconds', 60)), 86400))
        if age < -60 or age > max(180, 3 * interval): return 'sin señal del recolector'
        if data.get('state') == 'ok': return 'consultando buzón'
        if data.get('state') == 'starting': return 'iniciando'
        return 'error al consultar Outlook'
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        return 'no conectado'

@app.get("/api/errors")
def errors():
    with connect() as c: return [dict(r) for r in c.execute("SELECT * FROM errors ORDER BY id DESC LIMIT 30")]

@app.get('/api/sources')
def source_records():
    sources = []
    for file in (DATA / 'sources').glob('*/source.json'):
        try:
            item = json.loads(file.read_text(encoding='utf-8'))
            if re.fullmatch(r'[a-f0-9]{64}', str(item.get('id', ''))) and file.parent.name == item['id']:
                item['ocr'] = {}
                for name in item.get('attachments', []):
                    if not isinstance(name, str) or name != Path(name).name: continue
                    try:
                        sidecar = json.loads((file.parent / (name + '.ocr.json')).read_text(encoding='utf-8'))
                        item['ocr'][name] = str(sidecar.get('text', ''))
                    except (OSError, ValueError, TypeError): pass
                sources.append(item)
        except (OSError, ValueError):
            continue
    return sorted(sources, key=lambda x: x.get('received_at', ''), reverse=True)

@app.get('/api/sources/{source_id}/images/{filename}')
def source_image(source_id: str, filename: str):
    if not re.fullmatch(r'[a-f0-9]{64}', source_id) or filename != Path(filename).name:
        raise HTTPException(404)
    folder = DATA / 'sources' / source_id
    try:
        item = json.loads((folder / 'source.json').read_text(encoding='utf-8'))
        image = folder / filename
        if filename not in item.get('attachments', []) or image.suffix.lower() not in {'.png','.jpg','.jpeg','.gif','.bmp','.tif','.tiff','.webp'} or not image.is_file():
            raise HTTPException(404)
    except (OSError, ValueError):
        raise HTTPException(404)
    return FileResponse(image, headers={'X-Content-Type-Options': 'nosniff', 'Content-Disposition': 'inline'})

@app.get('/api/sources/{source_id}/suggestions')
def source_suggestions(source_id: str):
    if not re.fullmatch(r'[a-f0-9]{64}', source_id): raise HTTPException(404)
    item = next((source for source in source_records() if source['id'] == source_id), None)
    if not item: raise HTTPException(404)
    if item.get('type') == 'Exportación WhatsApp':
        return {'fields':{}, 'message':'La exportación reúne muchos mensajes; no se combinan datos de mensajes distintos.'}
    parts = [('Texto del correo', item.get('body', ''))]
    parts.extend((f'OCR de {name}', text) for name, text in item.get('ocr', {}).items())
    return {'fields':suggest(parts), 'message':'Sugerencias por etiquetas explícitas. Verifique cada dato con su fuente.'}

@app.get('/api/sources/{source_id}/messages')
def source_messages(source_id: str, offset: int = 0, limit: int = 20):
    if not re.fullmatch(r'[a-f0-9]{64}', source_id) or offset < 0 or not 1 <= limit <= 50: raise HTTPException(422)
    file = DATA / 'sources' / source_id / 'source.json'
    try:
        source = json.loads(file.read_text(encoding='utf-8'))
    except (OSError, ValueError): raise HTTPException(404)
    if source.get('id') != source_id or source.get('type') != 'Exportación WhatsApp': raise HTTPException(404)
    chunks = split_chat(source.get('body', ''))
    return {'total':len(chunks),'offset':offset,'messages':[{'index':i,'text':chunks[i]} for i in range(offset,min(offset+limit,len(chunks)))]}

