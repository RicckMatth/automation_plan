"""Bounded local workbook structure discovery. No external calls or writes."""
import json,re,unicodedata
from collections import Counter,defaultdict
from datetime import date,datetime
from openpyxl.utils.cell import get_column_letter,range_boundaries
import engine

MAX_FILES=40
MAX_SHEETS=100
MAX_CELLS=300000
MAX_CONTEXT=240000
MAX_COLS=40

def normalized(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(s).strip().casefold()) if not unicodedata.combining(c))

def present(c):
    return c.value is not None and (not isinstance(c.value,str) or bool(c.value.strip()))

def kind(c):
    if not present(c): return 'empty'
    if c.data_type=='f': return 'formula'
    if c.data_type=='e': return 'error'
    if isinstance(c.value,bool): return 'boolean'
    if isinstance(c.value,(date,datetime)): return 'date'
    if type(c.value) in (int,float): return 'number'
    return 'text'

# Recognize lexical shapes without parsing, changing, or exposing source values.
# Invalid calendar dates are intentionally date-shaped candidates for cleaning.
def text_shape(cell):
    if cell.data_type!='s' or not isinstance(cell.value,str):return None
    v=cell.value.strip()
    if not v or len(v)>160:return None
    if re.fullmatch(r'[0-9]{2}/[0-9]{2}/[0-9]{4}',v):return 'text_date_dmy'
    if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',v):return 'text_date_iso'
    if re.fullmatch(r'0[0-9]+',v):return 'text_leading_zero'
    if re.fullmatch(r'-?\s*(?:R\$\s*)?(?:0|[1-9][0-9]*|[1-9][0-9]{0,2}(?:\.[0-9]{3})+)(?:,[0-9]+)?',v):return 'text_number_ptbr'
    if re.fullmatch(r'[+-]?[0-9]+(?:[.,][0-9]+)?',v):return 'text_numeric_other'
    return None

def strong_record(cell):
    return kind(cell) in ('number','date','formula') or text_shape(cell) in ('text_date_dmy','text_date_iso','text_number_ptbr','text_numeric_other')

def record_like(cell):
    return strong_record(cell) or text_shape(cell)=='text_leading_zero'

def address(a,b,c,d):
    return f'{get_column_letter(a)}{b}:{get_column_letter(c)}{d}'

def total_row(row):
    first=next((c for c in row if present(c)),None)
    return first is not None and kind(first)=='text' and bool(re.fullmatch(r'(?:sub\s*total|total(?:\s+(?:geral|anual|mensal|do periodo|de receitas|de despesas))?|grand total|totals?)\s*:?',normalized(first.value)))

def block(sheet,a,h,c,end,method,notes):
    headers=[sheet.cell(h,k) for k in range(a,c+1)]
    cols=[]
    for i,cell in enumerate(headers,a):
        counts=Counter(kind(sheet.cell(r,i)) for r in range(h+1,end+1))
        shapes=Counter(shape for r in range(h+1,end+1) if (shape:=text_shape(sheet.cell(r,i))) is not None)
        cols.append({'header_cell':cell.coordinate,'label':str(cell.value)[:160] if present(cell) else None,'column':get_column_letter(i),'data_range':address(i,h+1,i,end) if end>h else None,'types':dict(counts),'text_hints':dict(shapes)})
    return {'method':method,'header_row':h,'header_range':address(a,h,c,h),'data_range':address(a,h+1,c,end) if end>h else None,'data_rows':max(0,end-h),'columns':cols,'notes':notes}

def profile(sheet):
    warnings=[]; tables=[]
    if sheet.max_column>MAX_COLS:
        return {'sheet':sheet.title,'rows':sheet.max_row,'columns':sheet.max_column,'tables':[],'warnings':['Aba com mais de 40 colunas: descoberta automática não aplicada.']}
    if sheet.merged_cells.ranges: warnings.append('Há células mescladas. Confira os cabeçalhos e intervalos.')
    for table in sheet.tables.values():
        a,h,c,end=range_boundaries(table.ref)
        if table.headerRowCount==0:
            warnings.append('Tabela Excel sem cabeçalho: '+table.name);continue
        total=int(table.totalsRowCount or (1 if table.totalsRowShown else 0))
        if end-total<h: continue
        notes=['Linha de total declarada excluída.'] if total else []
        tables.append(block(sheet,a,h,c,end-total,'excel_table',notes))
    if not tables:
        candidates=[]
        for h in range(1,min(sheet.max_row,80)):
            row=[sheet.cell(h,k) for k in range(1,sheet.max_column+1)]
            occupied=[i for i,x in enumerate(row,1) if present(x)]
            if len(occupied)<2 or occupied[-1]-occupied[0]+1!=len(occupied):continue
            a,c=occupied[0],occupied[-1]
            labels=[row[k-1] for k in occupied]
            if total_row(labels) or any(kind(x)!='text' or record_like(x) for x in labels):continue
            if any(len(str(x.value))>160 for x in labels) or len({normalized(x.value) for x in labels})!=len(labels):continue
            next_row=[sheet.cell(h+1,k) for k in range(a,c+1)]
            if total_row(next_row) or sum(present(x) for x in next_row)<2 or not any(strong_record(x) for x in next_row):continue
            end=h; notes=[]
            if not any(kind(x) in ('number','date','formula') for x in next_row):
                notes.append('Primeira linha de dados reconhecida por formatos textuais de números/datas; confirme a estrutura.')
            for r in range(h+1,sheet.max_row+1):
                body=[sheet.cell(r,k) for k in range(a,c+1)]
                if not any(present(x) for x in body) or total_row(body):
                    notes.append('Intervalo encerrado antes de linha vazia ou total, na linha '+str(r)+'.')
                    break
                if all(kind(x)=='text' for x in body if present(x)) and not any(record_like(x) for x in body):
                    notes.append('Intervalo encerrado antes de possível cabeçalho ou nota na linha '+str(r)+'.')
                    break
                end=r
            if end>h:
                if end-h==1: notes.append('Apenas uma linha de dados: confirme a identificação.')
                if end<sheet.max_row and any(present(sheet.cell(r,k)) for r in range(end+1,sheet.max_row+1) for k in range(a,c+1)):
                    notes.append('Há conteúdo após o bloco detectado; pode haver totais, notas ou outras tabelas.')
                candidates.append((end-h,h,a,c,end,notes))
        # No silent choice between distinct plausible blocks.
        candidates.sort(key=lambda x:(-x[0],x[1]))
        selected=[]
        for item in candidates:
            _,h,a,c,end,notes=item
            if any(not (end<x[1] or h>x[4]) for x in selected):continue
            selected.append(item)
        if len(selected)>1: warnings.append('Mais de um bloco provável. Confirme qual representa os dados desejados.')
        if len(selected)>3: warnings.append('Somente os três maiores blocos prováveis são apresentados.')
        for _,h,a,c,end,notes in sorted(selected[:3],key=lambda x:x[1]):
            tables.append(block(sheet,a,h,c,end,'heuristic',notes))
        if not tables: warnings.append('Nenhum cabeçalho tabular reconhecido com segurança. Informe os intervalos ou confira a estrutura manualmente.')
    if len(tables)>1 and not any('Mais de um' in w for w in warnings): warnings.append('Aba contém múltiplas tabelas: selecione o bloco correto.')
    return {'sheet':sheet.title,'rows':sheet.max_row,'columns':sheet.max_column,'tables':tables,'warnings':warnings}

def discover(root,inventory):
    usable=[i for i in inventory if not i.get('error')]
    if not usable: raise ValueError('Nenhum XLSX utilizável.')
    if len(usable)>MAX_FILES or sum(len(x['sheets']) for x in usable)>MAX_SHEETS:
        raise ValueError('Auto Discovery: use uma pasta com até 40 arquivos e 100 abas.')
    result=[]; groups=defaultdict(list); budget=0
    for item in usable:
        w=engine.load(engine.within(root,item['file']))
        try:
            sheets=[]
            for s in w.worksheets:
                budget+=s.max_row*s.max_column
                if budget>MAX_CELLS: raise ValueError('Auto Discovery: limite de 300 mil células. Divida a pasta em lotes menores.')
                p=profile(s);sheets.append(p)
                if len(p['tables'])==1:
                    t=p['tables'][0]
                    signature=(s.title,t['header_range'],t['data_range'],tuple(normalized(c['label']) for c in t['columns']))
                    groups[signature].append({'file':item['file'],'sheet':s.title})
            result.append({'file':item['file'],'sheets':sheets})
        finally:w.close()
    report={'files':result,'skipped':[i['file'] for i in inventory if i.get('error')],'similar_groups':[{'members':members,'header_range':sig[1],'data_range':sig[2]} for sig,members in groups.items() if len(members)>1],'scope':'Rótulos prováveis de cabeçalho, endereços, contagens por tipo e indícios de formatos textuais (não confirmam validade nem autorizam conversão). Não inclui valores das linhas de dados; cabeçalhos candidatos podem conter dados. Heurísticas não garantem significado semântico.'}
    if len(json.dumps(report,ensure_ascii=False).encode())>MAX_CONTEXT: raise ValueError('Auto Discovery: relatório extenso demais. Selecione uma subpasta.')
    return report
