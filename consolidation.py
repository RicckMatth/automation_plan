"""Deterministic, source-traceable consolidation into a new XLSX."""
import fnmatch, math, re
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from formula_cache import Evaluator

def validate(op):
    if not isinstance(op,dict): raise ValueError('Consolidação inválida.')
    allowed={'op','file','sheet','pattern','source_sheet','columns','include_total','chart','workflow_node'}
    if set(op)-allowed: raise ValueError('Campos extras na consolidação.')
    filename=op.get('file')
    if not isinstance(filename,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 _.-]{0,90}\.xlsx',filename,re.I) or '..' in filename:
        raise ValueError('Nome de saída deve ser um nome simples terminado em .xlsx.')
    tab=op.get('sheet')
    if not isinstance(tab,str) or not 1<=len(tab)<=31 or re.search(r'[:\\/?*\[\]]',tab):
        raise ValueError('Nome da aba de saída inválido.')
    for k in ('pattern','source_sheet'):
        if not isinstance(op.get(k),str) or not 1<=len(op[k])<=250: raise ValueError('Filtro ou aba de origem inválido.')
    if type(op.get('include_total',False)) is not bool: raise ValueError('include_total deve ser booleano.')
    if type(op.get('chart',False)) is not bool: raise ValueError('chart deve ser booleano.')
    cols=op.get('columns')
    if not isinstance(cols,list) or not 1<=len(cols)<=20: raise ValueError('Use 1 a 20 colunas.')
    headers=set(); numeric=set()
    for i,c in enumerate(cols,1):
        if not isinstance(c,dict) or not isinstance(c.get('header'),str) or not 1<=len(c['header'])<=100 or c['header'].casefold() in headers:
            raise ValueError('Cabeçalho inválido ou repetido.')
        headers.add(c['header'].casefold())
        kind=c.get('kind')
        keys={'header','kind'}
        if kind=='source_file': pass
        elif kind in ('sum','cell'):
            keys.add('range')
            if not isinstance(c.get('range'),str): raise ValueError('Informe o intervalo de origem.')
            if kind=='sum': numeric.add(i)
        elif kind=='difference':
            keys.update(('left','right'))
            if type(c.get('left'))!=int or type(c.get('right'))!=int or c['left'] not in numeric or c['right'] not in numeric:
                raise ValueError('Diferença exige duas colunas numéricas anteriores (índices a partir de 1).')
            numeric.add(i)
        else: raise ValueError('Tipo de coluna não suportado.')
        if set(c)!=keys: raise ValueError('Campos inválidos na coluna '+str(i))
    if op.get('include_total') and (not numeric or cols[0]['kind']!='source_file'):
        raise ValueError('Para total geral, a primeira coluna deve ser source_file e deve haver colunas numéricas.')
    return cols,numeric

def make(op, inventory, get_book, bounds, state, log, step, max_cells):
    cols,numeric=validate(op)
    items=sorted((x for x in inventory if not x.get('error') and fnmatch.fnmatchcase(x['file'].casefold(),op['pattern'].casefold())),key=lambda x:x['file'])
    if not items: raise ValueError('Nenhum arquivo corresponde à consolidação.')
    if len(log)+(len(items)+2)*len(cols)>max_cells: raise ValueError('Limite de alterações excedido.')
    wb=Workbook(); ws=wb.active; ws.title=op['sheet']
    def put(row,col,value,source=None,formula=False,header=False,total=False):
        c=ws.cell(row,col); before=state(c)
        c.value=value
        if isinstance(value,str) and not formula: c.data_type='s'
        if header or total:
            c.fill=PatternFill('solid',fgColor='FF173D31')
            c.font=Font(bold=True,color='FFFFFFFF')
        if col in numeric and not header: c.number_format='#,##0.00'
        log.append({'step':step,'op':'consolidate','file':op['file'],'sheet':ws.title,'cell':c.coordinate,'before':before,'after':state(c),'source':source,'workflow_node':op.get('workflow_node')})
    try:
        for i,c in enumerate(cols,1): put(1,i,c['header'],header=True)
        for row,item in enumerate(items,2):
            source_book=get_book(item['file'])
            if op['source_sheet'] not in source_book.sheetnames: raise ValueError('Aba de origem ausente em '+item['file'])
            source=source_book[op['source_sheet']]; evaluator=Evaluator(source)
            for col,spec in enumerate(cols,1):
                kind=spec['kind']
                if kind=='source_file':
                    put(row,col,item['file'],{'file':item['file'],'sheet':source.title,'cell':'(arquivo)'})
                elif kind=='difference':
                    formula='='+get_column_letter(spec['left'])+str(row)+'-'+get_column_letter(spec['right'])+str(row)
                    put(row,col,formula,formula=True)
                else:
                    a,b,c,d=bounds(spec['range'])
                    if c>source.max_column or d>source.max_row: raise ValueError('Intervalo fora dos dados de '+item['file']+': '+spec['range'])
                    if kind=='cell' and (a,b)!=(c,d): raise ValueError('Coluna cell exige uma única célula.')
                    values=[]
                    for rr in range(b,d+1):
                        for cc in range(a,c+1):
                            cell=source.cell(rr,cc); value=cell.value
                            if cell.data_type=='f':
                                value=evaluator.cell(cell.coordinate)
                                if value is None: raise ValueError('Fórmula de origem não calculável: '+item['file']+'!'+cell.coordinate)
                            if cell.data_type=='e': raise ValueError('Erro Excel na origem: '+item['file']+'!'+cell.coordinate)
                            if kind=='sum':
                                if value is None: continue
                                if type(value) not in (int,float) or not math.isfinite(value): raise ValueError('Valor não numérico em '+item['file']+'!'+cell.coordinate)
                            values.append(value)
                    if not values: raise ValueError('Origem sem valores: '+item['file']+'!'+spec['range'])
                    value=math.fsum(values) if kind=='sum' else values[0]
                    put(row,col,value,{'file':item['file'],'sheet':source.title,'cell':spec['range']})
        if op.get('include_total'):
            row=len(items)+2
            for col in range(1,len(cols)+1):
                letter=get_column_letter(col)
                if col==1: put(row,col,'TOTAL GERAL',total=True)
                elif col in numeric: put(row,col,'=SUM('+letter+'2:'+letter+str(row-1)+')',formula=True,total=True)
                else: put(row,col,None,total=True)
        ws.freeze_panes='B2'
        ws.auto_filter.ref='A1:'+get_column_letter(len(cols))+str(len(items)+1)
        for col in range(1,len(cols)+1):
            ws.column_dimensions[get_column_letter(col)].width=34 if cols[col-1]['kind']=='source_file' else max(18,min(40,len(cols[col-1]['header'])+4))
        if op.get('chart'):
            from openpyxl.chart import BarChart, Reference
            if not numeric or cols[0]['kind']!='source_file': raise ValueError('Gráfico exige fonte e colunas numéricas.')
            chart=BarChart();chart.title='Comparativo por arquivo';chart.y_axis.title='Valor';chart.x_axis.title='Arquivo';chart.width=26;chart.height=13
            for col in sorted(numeric): chart.add_data(Reference(ws,min_col=col,min_row=1,max_row=len(items)+1),titles_from_data=True)
            chart.set_categories(Reference(ws,min_col=1,min_row=2,max_row=len(items)+1));ws.add_chart(chart,'A'+str(len(items)+5))
        return wb
    except Exception:
        wb.close()
        raise
