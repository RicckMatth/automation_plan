"""Single-process, local recurring simulations; persistent definitions, volatile results."""
import json,secrets,re
from datetime import datetime,date,time,timedelta,timezone
from zoneinfo import ZoneInfo
import studio_store,flow

TZ=ZoneInfo('America/Sao_Paulo')
GRACE=600

def now():return datetime.now(timezone.utc)
def next_due(spec,after):
    local=after.astimezone(TZ)
    hh,mm=map(int,spec['time'].split(':'))
    for n in range(370):
        day=local.date()+timedelta(days=n)
        if spec['frequency']=='weekly' and day.weekday()!=spec['weekday']:continue
        if spec['frequency']=='monthly' and day.day!=spec['day']:continue
        stamp=datetime.combine(day,time(hh,mm),TZ).astimezone(timezone.utc)
        if stamp>after:return stamp
    raise ValueError('Não foi possível calcular próximo horário.')

def validate(spec):
    if not isinstance(spec,dict) or set(spec)!={'frequency','time','weekday','day'} or spec['frequency'] not in ('daily','weekly','monthly'):raise ValueError('Agendamento inválido.')
    if not isinstance(spec['time'],str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',spec['time']):raise ValueError('Informe horário HH:MM.')
    if type(spec['weekday']) is not int or not 0<=spec['weekday']<=6 or type(spec['day']) is not int or not 1<=spec['day']<=28:raise ValueError('Dia inválido; mês de 1 a 28.')
    return spec

def table(c):
    c.execute('CREATE TABLE IF NOT EXISTS schedules(id TEXT PRIMARY KEY,name TEXT,path TEXT,graph TEXT,spec TEXT,enabled INTEGER,due TEXT,last TEXT)')

def save(path,graph,spec,clock=None):
    validate(spec);flow.validate(graph)
    # Scheduled flows must be deterministic and not contain a captured PDF snapshot.
    for node in graph['nodes']:
        if node['type']=='ai':raise ValueError('Agende apenas fluxos determinísticos, sem nó de IA.')
        cfg=node.get('config',{})
        if any(isinstance(op,dict) and op.get('op')=='pdf_transfer' for op in cfg.get('operations',[]) if isinstance(cfg.get('operations'),list)):raise ValueError('Mapeamento PDF vinculado a um documento ainda não pode ser agendado.')
    raw=json.dumps(graph,ensure_ascii=False,allow_nan=False)
    if len(raw.encode())>512000:raise ValueError('Fluxo acima do limite.')
    ident=secrets.token_hex(12);due=next_due(spec,clock or now()).isoformat()
    with studio_store.db() as c:
        table(c)
        if c.execute('SELECT count(*) FROM schedules').fetchone()[0]>=50:raise ValueError('Limite de 50 agendamentos.')
        c.execute('INSERT INTO schedules VALUES(?,?,?,?,?,1,?,?)',(ident,str(graph.get('name','Fluxo'))[:100],str(path),raw,json.dumps(spec),due,''))
    return ident

def listing():
    with studio_store.db() as c:
        table(c)
        return [{'id':r[0],'name':r[1],'path':r[2],'spec':json.loads(r[3]),'enabled':bool(r[4]),'due':r[5],'last':r[6]} for r in c.execute('SELECT id,name,path,spec,enabled,due,last FROM schedules ORDER BY due')]

def toggle(ident,enabled):
    if type(enabled) is not bool:raise ValueError('Estado inválido.')
    with studio_store.db() as c:
        table(c);r=c.execute('SELECT spec FROM schedules WHERE id=?',(ident,)).fetchone()
        if not r:raise ValueError('Agendamento não encontrado.')
        c.execute('UPDATE schedules SET enabled=?,due=? WHERE id=?',(int(enabled),next_due(json.loads(r[0]),now()).isoformat(),ident))

def delete(ident):
    with studio_store.db() as c:table(c);c.execute('DELETE FROM schedules WHERE id=?',(ident,))

def claim(clock=None):
    clock=clock or now()
    with studio_store.db() as c:
        table(c);c.execute('BEGIN IMMEDIATE')
        for r in c.execute('SELECT id,name,path,graph,spec,due FROM schedules WHERE enabled=1 AND due<=? ORDER BY due',(clock.isoformat(),)).fetchall():
            ident,name,path,raw,spec,due=r
            missed=(clock-datetime.fromisoformat(due)).total_seconds()>GRACE
            c.execute('UPDATE schedules SET due=?,last=? WHERE id=?',(next_due(json.loads(spec),clock).isoformat(),'Horário perdido (servidor indisponível ou ocupado)' if missed else 'Iniciada '+clock.isoformat(),ident))
            if not missed:return {'id':ident,'name':name,'path':path,'graph':json.loads(raw)}
    return None
