"""Micro Monitor: local collector and dashboard service."""
from __future__ import annotations
import hashlib, json, os, sqlite3, threading, time
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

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
        CREATE TABLE IF NOT EXISTS errors (id INTEGER PRIMARY KEY, file TEXT, message TEXT NOT NULL, created_at TEXT NOT NULL);''')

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
    while not STOP.is_set():
        try: scan_inbox()
        except Exception as exc: record_error("watcher", exc)
        STOP.wait(3)

@asynccontextmanager
async def lifespan(app):
    init_db(); INBOX.mkdir(parents=True, exist_ok=True); STOP.clear()
    thread = threading.Thread(target=watcher, daemon=True); thread.start()
    yield
    STOP.set(); thread.join(timeout=2)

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

@app.get("/")
def home(): return FileResponse(WEB / "index.html")

@app.get("/api/records")
def records():
    return get_records()

@app.post("/api/records")
def create_record(record: NewRecord):
    try: rid, created = store(record.model_dump())
    except ValueError as exc: raise HTTPException(422, str(exc))
    return {"id": rid, "created": created}

@app.get("/api/status")
def status():
    with connect() as c:
        count = c.execute("SELECT count(*) FROM records").fetchone()[0]
        last = c.execute("SELECT max(created_at) FROM records").fetchone()[0]
        errors = c.execute("SELECT count(*) FROM errors").fetchone()[0]
    return {"running": True, "records": count, "last_update": last, "errors": errors, "connectors": {"outlook": "no conectado", "whatsapp": "no conectado"}}

@app.get("/api/errors")
def errors():
    with connect() as c: return [dict(r) for r in c.execute("SELECT * FROM errors ORDER BY id DESC LIMIT 30")]

