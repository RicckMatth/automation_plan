"""Explicit, conservative transformations and local quality diagnostics."""
import re, math
from datetime import datetime,date
from decimal import Decimal
from collections import Counter,defaultdict
from openpyxl.cell.cell import MergedCell
from openpyxl.utils.cell import column_index_from_string

RULES=('trim','number_ptbr','date_dmy','date_iso')
NUMBER=r'(?:0|[1-9]\d*)(?:,\d{1,2})?|[1-9]\d{0,2}(?:\.\d{3})+,\d{1,2}'
LIMIT=10000

def validate(op,explicit=True):
    required={'op','range','rule'}|({'file','sheet'} if explicit else set())
    if not isinstance(op,dict) or not required.issubset(op) or set(op)-required-({'workflow_node'} if explicit else set()):
        raise ValueError('Limpeza exige intervalo e regra explícitos.')
    if op['rule'] not in RULES:raise ValueError('Regra de limpeza desconhecida.')
    if not isinstance(op['range'],str):raise ValueError('Intervalo inválido.')
    for key in ('file','sheet') if explicit else ():
        if not isinstance(op[key],str) or not op[key]:raise ValueError('Origem inválida.')
    return op

def candidate(c,rule):
    v=c.value
    if isinstance(c,MergedCell) or c.coordinate in c.parent.merged_cells:return 'merged',None,None
    if v is None:return 'blank',None,None
    if c.data_type in ('f','e'):return 'protected',None,None
    if rule=='trim':
        if not isinstance(v,str):return 'unchanged',None,None
        if not v.strip():return 'whitespace_only',None,None
        if v.strip()!=v:return 'change',v.strip(),None
        return 'unchanged',None,None
    if rule=='number_ptbr':
        if type(v) in (int,float) and not c.is_date:return 'unchanged',None,None
        if not isinstance(v,str):return 'invalid_number',None,None
        s=v.strip()
        if re.fullmatch(r'0\d+.*',s):return 'leading_zero',None,None
        m=re.fullmatch(r'(-?)\s*(?:R\$\s*)?('+NUMBER+r')',s,flags=re.ASCII)
        if not m:return 'invalid_number',None,None
        value=Decimal(m[1]+m[2].replace('.','').replace(',','.'))
        if abs(value)>Decimal('100000000000') or not math.isfinite(float(value)):return 'invalid_number',None,None
        return 'change',float(value),'#,##0.00'
    if isinstance(v,(date,datetime)) and c.data_type=='d':
        # Do not remove time information or rewrite the format of existing dates.
        return 'unchanged',None,None
    if not isinstance(v,str):return 'invalid_date',None,None
    s=v.strip();fmt='%d/%m/%Y' if rule=='date_dmy' else '%Y-%m-%d'
    pattern=r'\d{2}/\d{2}/\d{4}' if rule=='date_dmy' else r'\d{4}-\d{2}-\d{2}'
    if not re.fullmatch(pattern,s,flags=re.ASCII):return 'invalid_date',None,None
    try:
        value=datetime.strptime(s,fmt)
        if value<datetime(1904,1,2):return 'invalid_date',None,None
    except ValueError:return 'invalid_date',None,None
    return 'change',value,'dd/mm/yyyy'

def display(v):
    if isinstance(v,(datetime,date)):return v.isoformat()
    if isinstance(v,str):return v[:250]
    if v is None or type(v) in (int,float,bool):return v
    return str(v)[:250]

def inspect(sheet,address,rule,bounds,apply=None,check=lambda:None,key_column=None):
    if rule not in RULES:raise ValueError('Regra de limpeza desconhecida.')
    a,b,c,d=bounds(address)
    if c>sheet.max_column or d>sheet.max_row:raise ValueError('Intervalo fora da área utilizada.')
    counts=Counter();sample=[];keys=defaultdict(list)
    k=None
    if key_column:
        if not isinstance(key_column,str) or not re.fullmatch(r'[A-Za-z]{1,3}',key_column):raise ValueError('Informe a letra da coluna de chave.')
        k=column_index_from_string(key_column.upper())
        if not a<=k<=c:raise ValueError('Chave fora do intervalo selecionado.')
    for r in range(b,d+1):
        check()
        if k:
            cell=sheet.cell(r,k);v=cell.value
            if cell.data_type not in ('f','e','d') and not isinstance(cell,MergedCell) and cell.coordinate not in sheet.merged_cells and type(v) in (str,int,float) and (not isinstance(v,str) or v.strip()):
                # Exact and type-sensitive: "001", "1" and 1 are distinct.
                keys[(type(v).__name__,v)].append(cell.coordinate)
        for col in range(a,c+1):
            check()
            cell=sheet.cell(r,col);status,value,fmt=candidate(cell,rule);counts[status]+=1
            if status!='unchanged' and len(sample)<100:
                sample.append({'cell':cell.coordinate,'status':status,'before':display(cell.value),'after':display(value) if status=='change' else None})
            if status=='change' and apply is not None:
                def change():
                    cell.value=value
                    if isinstance(value,str):cell.data_type='s'
                    if fmt:cell.number_format=fmt
                apply(cell,change)
    repeated=[coords for coords in keys.values() if len(coords)>1]
    return {'sheet':sheet.title,'range':address,'rule':rule,'scanned':(c-a+1)*(d-b+1),'counts':dict(counts),'sample':sample,'sample_limit':100,'duplicate_groups':len(repeated),'duplicate_cells':sum(map(len,repeated)),'duplicate_sample':[x[:30] for x in repeated[:30]]}

def diagnostic(root,inventory,file,name,address,rule,key_column=None):
    import engine
    if file not in {i['file'] for i in inventory if not i.get('error')}:raise ValueError('Arquivo não inventariado.')
    w=engine.load(engine.within(root,file))
    try:return inspect(engine.sheet(w,name),address,rule,engine.bounds,key_column=key_column)
    finally:w.close()
