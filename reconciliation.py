"""Exact-key financial reconciliation. Preserve all records, never deduplicate."""
import re,math
from collections import defaultdict
from decimal import Decimal
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill
from openpyxl.utils import column_index_from_string,get_column_letter

HEADERS=['Código','Categoria','Previsto','Pago','Diferença (pago - previsto)','Registros previstos','Registros pagos','Registros cadastro','Situação']

def validate(op):
    allowed={'op','file','sheet','expected','paid','catalog','workflow_node'}
    if not isinstance(op,dict) or set(op)-allowed or not {'op','file','sheet','expected','paid'}.issubset(op):
        raise ValueError('Conciliação: campos inválidos.')
    if not isinstance(op['file'],str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 _.-]{0,90}\.xlsx',op['file'],re.I) or '..' in op['file']:
        raise ValueError('Informe um novo nome XLSX simples.')
    if not isinstance(op['sheet'],str) or not 1<=len(op['sheet'])<=31 or re.search(r'[:\\/?*\[\]]',op['sheet']):
        raise ValueError('Nome da aba inválido.')
    for name in ('expected','paid','catalog'):
        if name not in op:continue
        spec=op[name]; field='label_column' if name=='catalog' else 'amount_column'
        if not isinstance(spec,dict) or set(spec)!={'file','sheet','range','key_column',field} or any(not isinstance(v,str) or not 1<=len(v)<=250 for v in spec.values()):
            raise ValueError('Origem inválida: '+name)
        for k in ('key_column',field):
            if not re.fullmatch(r'[A-Za-z]{1,3}',spec[k]):raise ValueError('Use letras de coluna em '+name)
        if spec['key_column'].upper()==spec[field].upper():raise ValueError('Chave e valor precisam de colunas distintas.')
    if (op['expected']['file'],op['expected']['sheet'])==(op['paid']['file'],op['paid']['sheet']):
        raise ValueError('Selecione duas origens financeiras distintas.')
    return op

def coordinates(spec,s,bounds):
    a,b,c,d=bounds(spec['range'])
    key=column_index_from_string(spec['key_column'].upper())
    value=column_index_from_string(spec.get('amount_column',spec.get('label_column')).upper())
    if not a<=key<=c or not a<=value<=c or c>s.max_column or d>s.max_row:
        raise ValueError('Intervalo ou colunas fora da origem: '+spec['file'])
    return b,d,key,value

def key_of(cell):
    v=cell.value
    if cell.data_type in ('f','e','d') or not isinstance(v,str) or not v.strip() or len(v)>120:
        raise ValueError('Chave deve ser texto literal não vazio: '+cell.coordinate+' (preserve zeros à esquerda).')
    # Explicitly exact: no casefold, trimming or numeric coercion.
    return v

def money(cell):
    v=cell.value
    if cell.data_type in ('f','e','d') or type(v) not in (int,float) or not math.isfinite(v):
        raise ValueError('Valor financeiro deve ser numérico literal: '+cell.coordinate)
    d=Decimal(str(v))
    if abs(d)>Decimal('100000000000') or d!=d.quantize(Decimal('.01')):
        raise ValueError('Valor fora do limite monetário ou com mais de duas casas: '+cell.coordinate)
    return d

def read(spec,get_book,bounds,catalog=False):
    w=get_book(spec['file'])
    if spec['sheet'] not in w.sheetnames:raise ValueError('Aba de origem não encontrada: '+spec['sheet'])
    s=w[spec['sheet']];b,d,k,v=coordinates(spec,s,bounds);records=defaultdict(list)
    for r in range(b,d+1):
        kc,vc=s.cell(r,k),s.cell(r,v)
        if kc.value is None and vc.value is None:continue
        key=key_of(kc)
        if catalog:
            if vc.data_type in ('f','e','d') or not isinstance(vc.value,str) or not vc.value.strip() or len(vc.value)>250:
                raise ValueError('Categoria deve ser texto literal: '+vc.coordinate)
            value=vc.value
        else:value=money(vc)
        records[key].append((value,kc.coordinate,vc.coordinate))
    if not records:raise ValueError('Origem sem registros: '+spec['file'])
    return records

def reference(spec,records,which):
    if not records:return None
    # Full coordinates are retained in JSON, with the source range in the preview.
    return {'file':spec['file'],'sheet':spec['sheet'],'cell':spec['range'],'cells':[x[which] for x in records]}

def make(op,inventory,get_book,bounds,state,log,step,max_cells):
    validate(op)
    valid={i['file'] for i in inventory if not i.get('error')}
    for spec in (op['expected'],op['paid'],op.get('catalog')):
        if spec and spec['file'] not in valid:raise ValueError('Origem não inventariada.')
    left=read(op['expected'],get_book,bounds);right=read(op['paid'],get_book,bounds)
    cat=read(op['catalog'],get_book,bounds,True) if 'catalog' in op else {}
    keys=sorted(set(left)|set(right))
    if len(log)+(len(keys)+2)*len(HEADERS)>max_cells:raise ValueError('Limite de alterações excedido.')
    w=Workbook();s=w.active;s.title=op['sheet']
    def put(r,k,value,source=None,header=False,alert=False,formula=False):
        c=s.cell(r,k);before=state(c);c.value=value
        if isinstance(value,str) and not formula:c.data_type='s'
        if header:
            c.fill=PatternFill('solid',fgColor='FF173D31');c.font=Font(bold=True,color='FFFFFFFF')
        elif alert:
            c.fill=PatternFill('solid',fgColor='FFFFE7BD');c.font=Font(color='FF784B00')
        if k in (3,4,5) and r>1:c.number_format='#,##0.00'
        log.append({'step':step,'op':'reconcile','file':op['file'],'sheet':s.title,'cell':c.coordinate,'before':before,'after':state(c),'source':source,'workflow_node':op.get('workflow_node')})
    try:
        for c,h in enumerate(HEADERS,1):put(1,c,h,header=True)
        for r,key in enumerate(keys,2):
            l=left.get(key,[]);p=right.get(key,[]);a=cat.get(key,[])
            expected=sum((x[0] for x in l),Decimal(0));paid=sum((x[0] for x in p),Decimal(0))
            labels=sorted({x[0] for x in a})
            flags=[]
            if not l:flags.append('SEM PREVISÃO')
            if not p:flags.append('SEM PAGAMENTO')
            if l and p and expected!=paid:flags.append('PAGAMENTO PARCIAL' if paid<expected else 'PAGAMENTO EXCEDENTE')
            if len(l)>1:flags.append('MÚLTIPLAS PREVISÕES')
            if len(p)>1:flags.append('MÚLTIPLOS PAGAMENTOS')
            if 'catalog' in op:
                if not a:flags.append('SEM CADASTRO')
                if len(a)>1:flags.append('CADASTRO DUPLICADO')
                if len(labels)>1:flags.append('CATEGORIA CONFLITANTE')
            ls=reference(op['expected'],l,2);ps=reference(op['paid'],p,2);cs=reference(op['catalog'],a,2) if 'catalog' in op else None
            values=[(key,reference(op['expected'],l,1) or reference(op['paid'],p,1)),(labels[0] if len(labels)==1 else None,cs),(float(expected),ls),(float(paid),ps),('=D'+str(r)+'-C'+str(r),None),(len(l),ls),(len(p),ps),(len(a),cs),(' | '.join(flags) if flags else 'CONCILIADO',None)]
            for k,(value,src) in enumerate(values,1):put(r,k,value,src,alert=(k==9 and bool(flags)),formula=k==5)
        last=len(keys)+2
        for k in range(1,10):
            letter=get_column_letter(k)
            value='TOTAL GERAL' if k==1 else '=SUM('+letter+'2:'+letter+str(last-1)+')' if 3<=k<=8 else None
            put(last,k,value,header=True,formula=3<=k<=8)
        s.freeze_panes='C2';s.auto_filter.ref='A1:I'+str(last-1)
        for k,width in enumerate([18,25,19,19,26,21,21,21,85],1):s.column_dimensions[get_column_letter(k)].width=width
        return w
    except Exception:w.close();raise
