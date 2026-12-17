"""Private, generic Web Push notifications with a persistent delivery queue."""
import base64
import hashlib
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlparse

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pywebpush import webpush, WebPushException

ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv('MICRO_MONITOR_DATA', ROOT / 'private'))
DATABASE = DATA / 'push.sqlite3'
PRIVATE_KEY = DATA / 'vapid-private.pem'
PUSH_HOSTS = ('fcm.googleapis.com', 'updates.push.services.mozilla.com',
              'web.push.apple.com', 'notify.windows.com')
PAYLOAD = json.dumps({'title':'Micro Monitor', 'body':'Hay una novedad para revisar en el panel privado.'})

@contextmanager
def connect():
    DATA.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DATABASE, timeout=10)
    db.execute('PRAGMA foreign_keys=ON')
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

def init():
    with connect() as db:
        db.executescript('''CREATE TABLE IF NOT EXISTS subscriptions (id TEXT PRIMARY KEY, data TEXT NOT NULL, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS deliveries (event_id TEXT NOT NULL, sub_id TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', attempts INTEGER NOT NULL DEFAULT 0, next_try REAL NOT NULL DEFAULT 0, PRIMARY KEY(event_id, sub_id), FOREIGN KEY(sub_id) REFERENCES subscriptions(id) ON DELETE CASCADE);''')

def key():
    DATA.mkdir(parents=True, exist_ok=True)
    if not PRIVATE_KEY.exists():
        private = ec.generate_private_key(ec.SECP256R1())
        pem = private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        try:
            with PRIVATE_KEY.open('xb') as handle: handle.write(pem)
        except FileExistsError: pass
    private = serialization.load_pem_private_key(PRIVATE_KEY.read_bytes(), password=None)
    public = private.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(public).decode('ascii').rstrip('=')

def subscribe(info):
    if not isinstance(info, dict) or not isinstance(info.get('keys'), dict): raise ValueError('Suscripción inválida')
    endpoint = info.get('endpoint', '')
    url = urlparse(endpoint)
    host = (url.hostname or '').lower()
    if len(endpoint) > 4096 or url.scheme != 'https' or url.username or url.password or url.port not in (None, 443) or not any(host == domain or host.endswith('.'+domain) for domain in PUSH_HOSTS):
        raise ValueError('Proveedor de notificaciones no reconocido')
    keys = info['keys']
    if not all(isinstance(keys.get(k), str) and 1 <= len(keys[k]) <= 256 for k in ('p256dh','auth')): raise ValueError('Claves de suscripción inválidas')
    subid = hashlib.sha256(endpoint.encode()).hexdigest()
    encoded = json.dumps({'endpoint':endpoint, 'keys':{'p256dh':keys['p256dh'], 'auth':keys['auth']}})
    with connect() as db:
        db.execute('INSERT INTO subscriptions(id,data,created) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data', (subid, encoded, time.time()))
    return subid

def unsubscribe(endpoint):
    with connect() as db: db.execute('DELETE FROM subscriptions WHERE id=?', (hashlib.sha256(endpoint.encode()).hexdigest(),))

def register_event(identifier, created):
    with connect() as db:
        cur = db.execute('INSERT OR IGNORE INTO events(id,created) VALUES(?,?)', (identifier, created))
        if cur.rowcount:
            db.execute("INSERT INTO deliveries(event_id,sub_id) SELECT ?,id FROM subscriptions WHERE created <= ?", (identifier,created))
        return bool(cur.rowcount)

def scan_sources():
    for metadata in (DATA / 'sources').glob('*/source.json'):
        try:
            if len(metadata.parent.name) != 64: continue
            register_event('source:' + metadata.parent.name, metadata.stat().st_mtime)
        except OSError: continue

def dispatch(limit=20):
    with connect() as db:
        rows = db.execute("SELECT d.event_id,d.sub_id,s.data,d.attempts FROM deliveries d JOIN subscriptions s ON s.id=d.sub_id WHERE d.status='pending' AND d.next_try<=? LIMIT ?", (time.time(),limit)).fetchall()
    for event_id, subid, data, attempts in rows:
        try:
            webpush(subscription_info=json.loads(data), data=PAYLOAD, vapid_private_key=str(PRIVATE_KEY), vapid_claims={'sub':'https://github.com/Maxcelo330/Micro-Monitor'}, ttl=3600, timeout=10)
        except WebPushException as exc:
            status = getattr(getattr(exc, 'response', None), 'status_code', None)
            with connect() as db:
                if status in (404,410): db.execute('DELETE FROM subscriptions WHERE id=?', (subid,))
                else: db.execute('UPDATE deliveries SET attempts=attempts+1,next_try=? WHERE event_id=? AND sub_id=?', (time.time()+min(3600,30*2**min(attempts,7)),event_id,subid))
        except Exception:
            with connect() as db: db.execute('UPDATE deliveries SET attempts=attempts+1,next_try=? WHERE event_id=? AND sub_id=?', (time.time()+min(3600,30*2**min(attempts,7)),event_id,subid))
        else:
            with connect() as db: db.execute("UPDATE deliveries SET status='sent' WHERE event_id=? AND sub_id=?",(event_id,subid))

def summary():
    with connect() as db:
        subs=db.execute('SELECT count(*) FROM subscriptions').fetchone()[0]
        pending=db.execute("SELECT count(*) FROM deliveries WHERE status='pending'").fetchone()[0]
    return {'devices':subs,'pending':pending}
