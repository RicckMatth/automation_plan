"""Private local library and bounded run metadata, outside Git."""
import sqlite3,json,secrets
from pathlib import Path
from datetime import datetime,timezone
from contextlib import contextmanager
import flow

DB=Path(__file__).resolve().parent/'workspace_data'/'studio.sqlite3'
def now(): return datetime.now(timezone.utc).isoformat()
@contextmanager
def db():
    DB.parent.mkdir(parents=True,exist_ok=True)
    conn=sqlite3.connect(DB,timeout=10)
    try:
        conn.execute('CREATE TABLE IF NOT EXISTS flows(id TEXT PRIMARY KEY,name TEXT,project TEXT,updated TEXT,graph TEXT)')
        conn.execute('CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY,name TEXT,updated TEXT,status TEXT,details TEXT)')
        if 'source_path' not in {r[1] for r in conn.execute('PRAGMA table_info(flows)')}:
            conn.execute("ALTER TABLE flows ADD COLUMN source_path TEXT DEFAULT ''")
        with conn: yield conn
    finally: conn.close()

def save(graph,project='Geral',path=''):
    flow.validate(graph)
    raw=json.dumps(graph,ensure_ascii=False,allow_nan=False)
    if len(raw.encode())>512000: raise ValueError('Fluxo acima do limite.')
    if not isinstance(project,str) or len(project)>80: raise ValueError('Projeto inválido.')
    name=str(graph.get('name','Fluxo'))[:100];ident=secrets.token_hex(12)
    with db() as c:
        if c.execute('SELECT COUNT(*) FROM flows').fetchone()[0]>=200: raise ValueError('Limite de 200 fluxos; exclua um antigo.')
        c.execute('INSERT INTO flows(id,name,project,updated,graph,source_path) VALUES(?,?,?,?,?,?)',(ident,name,project.strip() or 'Geral',now(),raw,path))
    return ident

def list_flows():
    with db() as c: return [dict(zip(('id','name','project','updated'),r)) for r in c.execute('SELECT id,name,project,updated FROM flows ORDER BY updated DESC')]
def load(ident):
    with db() as c: row=c.execute('SELECT graph FROM flows WHERE id=?',(ident,)).fetchone()
    if not row: raise ValueError('Fluxo não encontrado.')
    return json.loads(row[0])
def delete(ident):
    with db() as c:c.execute('DELETE FROM flows WHERE id=?',(ident,))
def record(job,status,details=None):
    # No spreadsheets, audit samples, provider credentials or raw error text.
    with db() as c:
        c.execute('INSERT OR REPLACE INTO runs VALUES(?,?,?,?,?)',(job['id'],str(job.get('name','Fluxo'))[:100],now(),status,json.dumps(details or {},ensure_ascii=False)))
        c.execute('DELETE FROM runs WHERE id NOT IN (SELECT id FROM runs ORDER BY updated DESC LIMIT 200)')
def history():
    with db() as c: return [{'id':r[0],'name':r[1],'updated':r[2],'status':r[3],'details':json.loads(r[4])} for r in c.execute('SELECT * FROM runs ORDER BY updated DESC')]

def source_path(ident):
    with db() as c: row=c.execute('SELECT source_path FROM flows WHERE id=?',(ident,)).fetchone()
    return (row[0] or '') if row else ''
