"""Bounded table ports for visual workflows. Reads originals; writes stay in the plan."""
from copy import deepcopy
from decimal import Decimal
import hashlib
import math
import engine
from openpyxl.utils import get_column_letter

TYPES = {'read_rows', 'filter_rows', 'sum_rows', 'write_rows'}
MAX_ROWS = 1000

def require_table(incoming):
    if len(incoming) != 1:
        raise ValueError('Conecte exatamente uma tabela de entrada; use Reunir linhas para combinar tabelas.')
    return deepcopy(incoming[0])

def numeric(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError('A coluna deve conter números reais do Excel. Corrija textos, vazios ou fórmulas antes de somar/comparar.')
    return Decimal(str(value))

def column(table, key):
    if key not in table['columns']:
        raise ValueError('Coluna não encontrada: '+str(key)+'. Confira a saída da etapa anterior.')
    return table['columns'].index(key)

def run(kind, cfg, incoming, root, inventory, hashes, check):
    operations=[]
    if kind == 'read_rows':
        if root is None: raise ValueError('Conecte uma pasta para ler os dados.')
        file=cfg.get('file'); name=cfg.get('sheet')
        if file not in {i['file'] for i in inventory if not i.get('error')}:
            raise ValueError('Selecione um arquivo da pasta conectada.')
        path=engine.within(root,file)
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        if file in hashes and hashes[file] != digest: raise ValueError('Arquivo mudou durante a leitura; teste novamente.')
        hashes[file]=digest
        w=engine.load(path)
        try:
            s=engine.sheet(w,name)
            a,b,c,d=engine.bounds(cfg.get('range',''))
            if d-b > MAX_ROWS: raise ValueError('Leia até 1.000 linhas por etapa.')
            headers=[s.cell(b,col).value for col in range(a,c+1)]
            if any(not isinstance(h,str) or not h.strip() for h in headers):
                raise ValueError('A primeira linha do intervalo deve ter um nome de coluna em cada célula.')
            headers=[h.strip() for h in headers]
            if len(set(headers))!=len(headers): raise ValueError('Os nomes das colunas precisam ser diferentes.')
            rows=[]
            for row in range(b+1,d+1):
                check(); values=[]
                for col in range(a,c+1):
                    cell=s.cell(row,col)
                    if cell.data_type in ('f','e'):
                        raise ValueError('A leitura de linhas exige valores, sem fórmulas ou erros: '+cell.coordinate)
                    values.append(engine.serial(cell.value))
                if any(v is not None for v in values): rows.append(values)
            table={'columns':headers,'rows':rows}
        finally: w.close()
        if hashlib.sha256(path.read_bytes()).hexdigest()!=digest: raise ValueError('Arquivo mudou durante a leitura.')
    elif kind == 'filter_rows':
        table=require_table(incoming); idx=column(table,cfg.get('column')); rule=cfg.get('operator','equals'); value=cfg.get('value')
        if rule not in ('equals','not_equals','contains','gt','gte','lt','lte','not_empty'):
            raise ValueError('Escolha uma condição de filtro válida.')
        def match(row):
            check(); v=row[idx]
            if rule=='not_empty': return v is not None and v!=''
            if rule=='contains': return isinstance(v,str) and str(value).casefold() in v.casefold()
            if rule in ('equals','not_equals'):
                same=(type(v)==type(value) or type(v) in (int,float) and type(value) in (int,float)) and v==value
                return same if rule=='equals' else not same
            a,b=numeric(v),numeric(value)
            return {'gt':a>b,'gte':a>=b,'lt':a<b,'lte':a<=b}[rule]
        table['rows']=[r for r in table['rows'] if match(r)]
    elif kind == 'sum_rows':
        table=require_table(incoming); idx=column(table,cfg.get('column'))
        label=cfg.get('label','Total')
        if not isinstance(label,str) or not label.strip() or len(label)>100: raise ValueError('Dê um nome ao total.')
        total=Decimal(0)
        for r in table['rows']: check(); total+=numeric(r[idx])
        total=float(total)
        if not math.isfinite(total): raise ValueError('Total fora do limite numérico.')
        table={'columns':[label.strip()],'rows':[[total]]}
    elif kind == 'write_rows':
        table=require_table(incoming)
        file=cfg.get('file'); name=cfg.get('sheet')
        item=next((i for i in inventory if i['file']==file and not i.get('error')),None)
        if not item or name not in [s['name'] for s in item['sheets']]: raise ValueError('Selecione arquivo e aba de destino existentes.')
        a,b,c,d=engine.bounds(cfg.get('cell',''))
        if (a,b)!=(c,d): raise ValueError('Informe uma célula inicial, por exemplo A1.')
        if type(cfg.get('headers',True)) is not bool: raise ValueError('Cabeçalhos deve ser verdadeiro ou falso.')
        rows=([table['columns']]+table['rows']) if cfg.get('headers',True) else table['rows']
        if a+len(table['columns'])-1>16384 or b+len(rows)-1>1048576: raise ValueError('Destino fora da planilha.')
        if len(rows)*len(table['columns'])>100: raise ValueError('Esta escrita aceita até 100 células por fluxo. Reduza a seleção ou use as operações em lote.')
        for i,row in enumerate(rows):
            check()
            for j,value in enumerate(row): operations.append({'op':'set','file':file,'sheet':name,'cell':get_column_letter(a+j)+str(b+i),'value':value})
    else: raise ValueError('Etapa de dados desconhecida.')
    return table,operations

def merge(tables):
    if not tables: return None
    if any(t['columns']!=tables[0]['columns'] for t in tables): raise ValueError('Para reunir linhas, as tabelas devem ter as mesmas colunas e ordem.')
    rows=[r for t in tables for r in t['rows']]
    if len(rows)>MAX_ROWS or len(rows)*len(tables[0]['columns'])>10000: raise ValueError('Junção excede o limite de dados.')
    return {'columns':tables[0]['columns'][:],'rows':deepcopy(rows)}

def summary(table):
    return {'columns':table['columns'],'rows':table['rows'][:20],'count':len(table['rows']),'truncated':len(table['rows'])>20}
