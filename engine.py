from pathlib import Path
from copy import copy
from datetime import date, datetime
from io import BytesIO
import hashlib, json, re, zipfile, os
from openpyxl import load_workbook
from openpyxl.utils.cell import range_boundaries, get_column_letter
from openpyxl.formula.translate import Translator
from openpyxl.styles import PatternFill
from openpyxl.cell.cell import MergedCell
from formula_cache import write_cache
import consolidation, reconciliation, cleaning, smart_join, dashboard_builder, pdf_transfer

MAX_FILE = 20 * 1024 * 1024
MAX_CELLS = 10000
MAX_WORKBOOK_CELLS = 60000
MAX_TOTAL = 80 * 1024 * 1024

def serial(value):
    return value.isoformat() if isinstance(value, (date, datetime)) else value

def within(root, rel):
    p = (root / rel).resolve()
    if not p.is_relative_to(root) or p.suffix.lower() != '.xlsx' or not p.is_file():
        raise ValueError('Arquivo inválido ou fora da pasta autorizada.')
    return p

def load(p):
    if p.stat().st_size > MAX_FILE:
        raise ValueError('Arquivo excede 20 MB: ' + p.name)
    data = p.read_bytes()
    with zipfile.ZipFile(BytesIO(data)) as z:
        if sum(i.file_size for i in z.infolist()) > 100 * 1024 * 1024:
            raise ValueError('Arquivo descompactado excede o limite.')
    w = load_workbook(BytesIO(data), keep_links=False)
    if sum(s.max_row * s.max_column for s in w.worksheets) > MAX_WORKBOOK_CELLS:
        w.close()
        raise ValueError('Planilha excede o limite de células.')
    return w

def scan(path):
    root = Path(path).expanduser().resolve(strict=True)
    if os.getenv('CODESPACES','').lower()=='true' and not root.is_relative_to((Path(__file__).resolve().parent/'workspace_data').resolve()):
        raise ValueError('No Codespaces, use somente pastas dentro de workspace_data.')
    if not root.is_dir():
        raise ValueError('Informe uma pasta existente.')
    items = []
    for p in root.rglob('*'):
        if p.suffix.lower() != '.xlsx' or p.name.startswith('~$') or p.is_symlink() or not p.is_file():
            continue
        if not p.resolve().is_relative_to(root):
            continue
        if len(items) >= 200:
            raise ValueError('Mais de 200 arquivos; selecione uma subpasta.')
        rel = p.relative_to(root).as_posix()
        item = {'file': rel, 'bytes': p.stat().st_size}
        try:
            w = load(p)
            item['sheets'] = [{'name': s.title, 'rows': s.max_row, 'columns': s.max_column} for s in w.worksheets]
            w.close()
        except Exception as e:
            item['error'] = str(e)
        items.append(item)
    return root, sorted(items, key=lambda i: i['file'])

def bounds(address):
    if not isinstance(address, str) or not re.fullmatch(r'[A-Za-z]{1,3}[1-9][0-9]{0,6}(?::[A-Za-z]{1,3}[1-9][0-9]{0,6})?', address):
        raise ValueError('Use um endereço A1 ou intervalo A1:B10.')
    a,b,c,d = range_boundaries(address.upper())
    if a>c or b>d or c>16384 or d>1048576 or (c-a+1)*(d-b+1)>MAX_CELLS:
        raise ValueError('Intervalo inválido ou muito grande.')
    return a,b,c,d

def sheet(w, name):
    if name not in w.sheetnames:
        raise ValueError('Aba não encontrada: ' + str(name))
    return w[name]

def cells(s, addr):
    a,b,c,d = bounds(addr)
    return [s.cell(r,k) for r in range(b,d+1) for k in range(a,c+1)]

def preview(root, file, name):
    w = load(within(root,file))
    try:
        s = sheet(w,name)
        cols = min(s.max_column, 20)
        return {'columns':[get_column_letter(i) for i in range(1,cols+1)], 'rows':[[serial(s.cell(r,c).value) for c in range(1,cols+1)] for r in range(1,min(s.max_row,40)+1)], 'truncated':s.max_row>40 or s.max_column>20}
    finally:
        w.close()

def cell_picker(root, file, name, row=1, col=1):
    """Bounded, read-only grid, including blank cells beyond the used range."""
    if type(row) is not int or type(col) is not int or not 1<=row<=1048576 or not 1<=col<=16384:
        raise ValueError('Posição fora dos limites do Excel.')
    w=load(within(root,file))
    try:
        s=sheet(w,name)
        max_row,max_col=s.max_row,s.max_column
        columns=[get_column_letter(k) for k in range(col,min(col+8,16385))]
        rows=[]
        for n in range(row,min(row+20,1048577)):
            entries=[]
            for k in range(col,min(col+8,16385)):
                cell=s.cell(n,k)
                merged=cell.coordinate in s.merged_cells
                value=serial(cell.value)
                display='' if value is None else str(value)[:240]
                entries.append({'address':cell.coordinate,'text':display,'occupied':cell.value is not None,'merged':merged})
            rows.append({'number':n,'cells':entries})
        return {'row':row,'col':col,'columns':columns,'rows':rows,'used_rows':max_row,'used_columns':max_col}
    finally:
        w.close()

def state(c):
    fill = c.fill.fgColor
    return {'value':serial(c.value), 'type':c.data_type, 'bold':bool(c.font.bold), 'fill':str(fill.value), 'font_color':str(c.font.color.value) if c.font.color else None, 'number_format':c.number_format}

def formula_ok(f):
    if not isinstance(f,str) or not f.startswith('=') or len(f)>8192:
        raise ValueError('Fórmula deve começar com = e ter até 8192 caracteres.')
    # Reject obvious external/active formulas; not a complete Excel sandbox.
    if re.search(r'\[|\]|\||https?://|\\|\b(?:WEBSERVICE|HYPERLINK|RTD|CALL|REGISTER|DDE|IMAGE|STOCKHISTORY)\s*\(', f, re.I):
        raise ValueError('Referência externa ou fórmula ativa não permitida.')
    return f

def simulate(root, inventory, plan, emit=lambda *a,**k:None, check=lambda:None):
    if not isinstance(plan,dict) or not isinstance(plan.get('operations'),list) or not 1<=len(plan['operations'])<=100:
        raise ValueError('Informe de 1 a 100 operações.')
    allowed = {i['file'] for i in inventory if 'error' not in i}
    for rel,digest in plan.get('data_hashes',{}).items():
        if rel not in allowed or hashlib.sha256(within(root,rel).read_bytes()).hexdigest()!=digest:
            raise ValueError('Origem dos dados mudou; simule novamente: '+rel)
    class ObservedLog(list):
        def append(self,entry):
            check()
            super().append(entry)
            def short(value):
                if isinstance(value,str):return value[:250]
                if value is None or type(value) in (int,float,bool):return value
                return str(value)[:250]
            emit('cell',step=entry['step'],file=entry['file'],sheet=entry['sheet'],cell=entry['cell'],op=entry['op'],node=entry.get('workflow_node'),before=short(entry['before']['value']),after=short(entry['after']['value']),formula=entry['after']['type']=='f',value_type=entry['after']['type'],number_format=entry['after']['number_format'],fill=entry['after']['fill'],bold=entry['after']['bold'],font_color=entry['after']['font_color'])
    books, hashes, touched, log = {}, dict(plan.get('data_hashes',{})), set(), ObservedLog()
    created=set()
    quality=[]
    joins=[]
    dashboards=[]
    pdf_cache={}
    pdf_hashes={}
    total = 0
    emit('plan',total=len(plan['operations']))
    def book(rel):
        nonlocal total
        check()
        if not isinstance(rel,str) or rel not in allowed:
            raise ValueError('Arquivo não inventariado: '+str(rel))
        if rel not in books:
            p = within(root,rel)
            total += p.stat().st_size
            if total>MAX_TOTAL:
                raise ValueError('Limite total de arquivos excedido.')
            current_hash = hashlib.sha256(p.read_bytes()).hexdigest()
            if rel in hashes and hashes[rel]!=current_hash: raise ValueError('Origem dos dados mudou; simule novamente: '+rel)
            hashes[rel] = current_hash
            books[rel] = load(p)
            if hashlib.sha256(p.read_bytes()).hexdigest()!=hashes[rel]:
                raise ValueError('Arquivo mudou durante leitura.')
        return books[rel]
    def record(c, action, step, rel, s, mutate, source=None):
        check()
        if isinstance(c,MergedCell):
            raise ValueError('Não é possível editar célula mesclada: '+c.coordinate)
        if len(log)>=MAX_CELLS:
            raise ValueError('Limite de 10 mil alterações atingido.')
        before=state(c)
        mutate()
        after=state(c)
        if before!=after:
            touched.add(rel)
            log.append({'step':step,'op':action,'file':rel,'sheet':s.title,'cell':c.coordinate,'before':before,'after':after,'source':source,'workflow_node':op.get('workflow_node')})
    def set_value(c,v):
        if v is not None and not isinstance(v,(str,int,float,bool)):
            raise ValueError('Valor deve ser escalar.')
        if isinstance(v,str) and len(v)>32767:
            raise ValueError('Texto excede limite do Excel.')
        c.value=v
        if isinstance(v,str):
            c.data_type='s'
    try:
        for step,op in enumerate(plan['operations'],1):
            check()
            if not isinstance(op,dict):
                raise ValueError('Operação inválida.')
            rel, name, action = op['file'], op['sheet'], op['op']
            emit('operation_start',step=step,file=rel,sheet=name,op=action,node=op.get('workflow_node'))
            if action in ('consolidate','reconcile','join','dashboard'):
                creator={'consolidate':consolidation,'reconcile':reconciliation,'join':smart_join,'dashboard':dashboard_builder}[action]
                creator.validate(op)
                if any(rel.casefold()==x.casefold() for x in allowed|created) or (root/rel).exists() or (root/rel).is_symlink():
                    raise ValueError('A consolidação exige um arquivo novo: '+rel)
                if action=='join':
                    books[rel],report=creator.make(op,inventory,book,bounds,state,log,step,MAX_CELLS)
                    joins.append({'file':rel,'sheet':name,'step':step,**report})
                elif action=='dashboard':
                    if any(spec['file'] in touched or spec['file'] in created for spec in op['series']):raise ValueError('Dashboard exige origens não modificadas neste fluxo; use as bases originais em uma execução separada.')
                    books[rel],report=creator.make(op,inventory,book,bounds,state,log,step,MAX_CELLS)
                    dashboards.append({'file':rel,'sheet':name,'step':step,**report})
                else:books[rel]=creator.make(op,inventory,book,bounds,state,log,step,MAX_CELLS)
                created.add(rel); allowed.add(rel); touched.add(rel)
                emit('operation_done',step=step)
                continue
            w=book(rel)
            if 'batch_input_sha256' in op and hashes.get(rel)!=op['batch_input_sha256']:raise ValueError('Arquivo mudou após a prévia do lote: '+rel+'. Prepare novamente.')
            s = sheet(w,name)
            def one(addr):
                result=cells(s,addr)
                if len(result)!=1:
                    raise ValueError('Esperada uma célula única.')
                return result[0]
            def apply(c,fn,source=None):
                record(c,action,step,rel,s,fn,source)
            if action=='pdf_transfer':
                value,fmt,source=pdf_transfer.prepare(root,op,pdf_cache)
                c=one(op['cell'])
                if 'expected_header' in op:
                    header=s.cell(1,c.column)
                    if c.row<2 or header.data_type!='s' or header.value!=op['expected_header'] or header.coordinate in s.merged_cells:raise ValueError('Cabeçalho de destino mudou: '+rel+'/'+name+'!'+header.coordinate)
                if c.value is not None or c.coordinate in s.merged_cells:raise ValueError('Destino PDF ocupado ou mesclado: '+rel+'/'+name+'!'+c.coordinate)
                mapping=pdf_transfer.mapping_check(s,c,source,op['selection']['type'])
                if mapping['errors']:raise ValueError('Mapeamento incompatível: '+rel+'/'+name+'!'+c.coordinate+' — '+ ' '.join(mapping['errors']))
                source['mapping']=mapping
                def transfer():
                    c.value=value
                    if isinstance(value,str):c.data_type='s'
                    if fmt:c.number_format=fmt
                apply(c,transfer,source)
                pdf_hashes[op['pdf']]=op['sha256']
            elif action=='clean':
                cleaning.validate({k:v for k,v in op.items() if k!='batch_input_sha256'})
                report=cleaning.inspect(s,op['range'],op['rule'],bounds,apply=apply,check=check)
                quality.append({'file':rel,'step':step,**report})
            elif action=='set':
                c=one(op['cell'])
                apply(c,lambda:set_value(c,op['value']))
            elif action in ('formula','sum'):
                c=one(op['cell'])
                if action=='sum':
                    addr=op['source_range']; bounds(addr)
                    f='=SUM('+addr.upper()+')'
                else: f=op['formula']
                apply(c,lambda:setattr(c,'value',formula_ok(f)))
            elif action=='fill_formula':
                dest=cells(s,op['range'])
                f=formula_ok(op['formula'])
                for c in dest:
                    result=formula_ok(Translator(f,origin=dest[0].coordinate).translate_formula(c.coordinate))
                    apply(c,lambda:setattr(c,'value',result))
            elif action=='copy':
                source=sheet(book(op['source_file']),op['source_sheet'])
                a,b,c,d=bounds(op['source_range'])
                x,y,xx,yy=bounds(op['cell'])
                if (x,y)!=(xx,yy) or x+c-a>16384 or y+d-b>1048576:
                    raise ValueError('Destino fora dos limites.')
                snapshot=[(r,k,source.cell(r,k).coordinate,source.cell(r,k).value,source.cell(r,k).data_type) for r in range(b,d+1) for k in range(a,c+1)]
                for r,k,coord,val,typ in snapshot:
                    target=s.cell(y+r-b,x+k-a)
                    def change():
                        if typ=='f':
                            target.value=formula_ok(Translator(val,origin=coord).translate_formula(target.coordinate))
                        else:
                            target.value=val
                            if typ=='s': target.data_type='s'
                    apply(target,change,{'file':op['source_file'],'sheet':source.title,'cell':coord})
            elif action=='format':
                for key in ('fill','font_color'):
                    if key in op and not re.fullmatch(r'[0-9A-Fa-f]{6}',str(op[key])):
                        raise ValueError('Cor deve ser RGB de seis dígitos.')
                if 'bold' in op and not isinstance(op['bold'],bool): raise ValueError('bold deve ser booleano.')
                for c in cells(s,op['range']):
                    def format_cell():
                        if 'fill' in op: c.fill=PatternFill('solid',fgColor='FF'+op['fill'])
                        if 'bold' in op or 'font_color' in op:
                            font=copy(c.font)
                            if 'bold' in op: font.bold=op['bold']
                            if 'font_color' in op: font.color='FF'+op['font_color']
                            c.font=font
                        if 'number_format' in op:
                            if not isinstance(op['number_format'],str) or len(op['number_format'])>100:
                                raise ValueError('Formato numérico inválido.')
                            c.number_format=op['number_format']
                    apply(c,format_cell)
            else: raise ValueError('Operação não suportada: '+str(action))
            emit('operation_done',step=step)
        outputs={}
        emit('phase',label='Calculando fórmulas e preparando XLSX')
        for rel in sorted(touched):
            check()
            buf=BytesIO()
            books[rel].save(buf)
            final_changes={(x['sheet'],x['cell']):x for x in log if x['file']==rel}
            targets=[key for key,x in final_changes.items() if x['after']['type']=='f']
            outputs[rel],cached=write_cache(buf.getvalue(),books[rel],targets)
            for (sheet_name,cell),value in cached.items():
                check()
                emit('calculated',file=rel,sheet=sheet_name,cell=cell,value=value)
            for change in log:
                key=(change['sheet'],change['cell'])
                if change['file']==rel and key in cached and change['after']['type']=='f' and change['after']['value']==final_changes[key]['after']['value']:
                    change['computed_value']=cached[key]
        check()
        return {'log':list(log),'outputs':outputs,'hashes':hashes,'plan':plan,'created':sorted(created),'cleaning':quality,'joins':joins,'dashboards':dashboards,'pdf_hashes':pdf_hashes}
    finally:
        for w in books.values(): w.close()

def export(root, result):
    import export_report
    if result.get('ai_status')=='running': raise ValueError('Aguarde o término da auditoria de IA antes de exportar.')
    for rel,digest in result.get('pdf_hashes',{}).items():
        if hashlib.sha256(pdf_transfer.locate(root,rel).read_bytes()).hexdigest()!=digest:raise ValueError('PDF de origem alterado após simulação: '+rel)
    for rel, digest in result['hashes'].items():
        if hashlib.sha256(within(root,rel).read_bytes()).hexdigest()!=digest:
            raise ValueError('Origem alterada após simulação: '+rel+'; simule novamente.')
    for rel in result.get('created',[]):
        if (root/rel).exists() or (root/rel).is_symlink(): raise ValueError('Nome de saída passou a existir; simule novamente: '+rel)
    buffer=BytesIO()
    audit={'pdf_sha256':result.get('pdf_hashes',{}),'source_sha256':result['hashes'],'plan':result['plan'],'changes':result['log'],'created_files':result.get('created',[]),'validation':result.get('validation'),'cleaning':result.get('cleaning',[]),'joins':result.get('joins',[]),'dashboards':result.get('dashboards',[]),'ai_audit':result.get('ai_audit'),'ai_status':result.get('ai_status','done' if result.get('ai_audit') else 'idle')}
    with zipfile.ZipFile(buffer,'w',zipfile.ZIP_DEFLATED) as z:
        for rel,data in result['outputs'].items(): z.writestr('planilhas/'+rel,data)
        z.writestr('auditoria.json',json.dumps(audit,ensure_ascii=False,indent=2,default=str))
        export_report.package(z,result)
    buffer.seek(0)
    return buffer
