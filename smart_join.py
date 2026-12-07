"""Bounded exact, type-aware two-source relational join. No implicit coercion."""
import math,re,unicodedata
from collections import defaultdict,Counter
from datetime import date,datetime
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill
from openpyxl.utils.cell import column_index_from_string,get_column_letter
from openpyxl.cell.cell import MergedCell

MODES=('inner','left','full')
POLICIES=('reject','expand')

def validate(op):
    required={'op','file','sheet','left','right','mode','duplicates'}
    if not isinstance(op,dict) or not required.issubset(op) or set(op)-required-{'workflow_node'} or op['op']!='join':
        raise ValueError('Join exige duas origens, modo e política de repetição explícitos.')
    if not isinstance(op['file'],str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 _.-]{0,90}\.xlsx',op['file'],re.I) or '..' in op['file']:
        raise ValueError('Informe um novo nome XLSX simples.')
    if not isinstance(op['sheet'],str) or not 1<=len(op['sheet'])<=31 or re.search(r'[:\\/?*\[\]]',op['sheet']):
        raise ValueError('Nome de aba inválido.')
    if op['mode'] not in MODES or op['duplicates'] not in POLICIES:raise ValueError('Modo ou política de repetição inválido.')
    for side in ('left','right'):
        spec=op[side]
        if not isinstance(spec,dict) or set(spec)!={'file','sheet','range','keys'}:raise ValueError('Origem inválida: '+side)
        if any(not isinstance(spec[k],str) or not 1<=len(spec[k])<=250 for k in ('file','sheet','range')):raise ValueError('Origem inválida: '+side)
        keys=spec['keys']
        if not isinstance(keys,list) or not 1<=len(keys)<=5 or any(not isinstance(k,str) or not re.fullmatch('[A-Za-z]{1,3}',k) for k in keys) or len({k.upper() for k in keys})!=len(keys):
            raise ValueError('Informe de uma a cinco colunas de chave distintas.')
    if len(op['left']['keys'])!=len(op['right']['keys']):raise ValueError('As duas listas de chaves devem ter o mesmo tamanho e ordem.')
    if (op['left']['file'],op['left']['sheet'])==(op['right']['file'],op['right']['sheet']):raise ValueError('Selecione duas abas ou arquivos distintos.')
    return op

def key_value(c):
    v=c.value
    if c.data_type in ('f','e') or isinstance(c,MergedCell) or c.coordinate in c.parent.merged_cells:
        raise ValueError('Chave com fórmula, erro ou mesclagem: '+c.coordinate)
    if v is None or (isinstance(v,str) and not v.strip()):return None
    if type(v) is str:return ('text',v)
    if type(v) is bool:return ('boolean',v)
    if type(v) in (int,float) and math.isfinite(v):return ('number',v)
    if isinstance(v,(datetime,date)):return ('date',v.isoformat())
    raise ValueError('Tipo de chave não suportado: '+c.coordinate)

def read(spec,get_book,bounds,check=lambda:None):
    w=get_book(spec['file'])
    if spec['sheet'] not in w.sheetnames:raise ValueError('Aba não encontrada: '+spec['sheet'])
    s=w[spec['sheet']];a,b,c,d=bounds(spec['range']);keys=[column_index_from_string(k.upper()) for k in spec['keys']]
    if c>s.max_column or d>s.max_row or any(not a<=k<=c for k in keys):
        raise ValueError('Intervalo ou chave fora da origem: '+spec['file'])
    if c-a+1>40:raise ValueError('Join: máximo de 40 colunas por origem.')
    headers=[]
    for k in range(a,c+1):
        v=s.cell(b-1,k).value if b>1 else None
        headers.append((get_column_letter(k),v[:100] if isinstance(v,str) and s.cell(b-1,k).data_type=='s' else ''))
    records=[];groups=defaultdict(list)
    for r in range(b,d+1):
        check()
        cells=[s.cell(r,k) for k in range(a,c+1)]
        if all(x.value is None for x in cells):continue
        if any(x.data_type in ('f','e') or isinstance(x,MergedCell) or x.coordinate in s.merged_cells or not isinstance(x.value,(str,int,float,bool,date,datetime,type(None))) or (type(x.value) is float and not math.isfinite(x.value)) for x in cells):
            raise ValueError('Join aceita apenas valores literais, sem fórmulas, erros ou mesclagens no intervalo: '+spec['file']+' linha '+str(r))
        parts=tuple(key_value(s.cell(r,k)) for k in keys)
        key=None if None in parts else parts
        record=(r,key,cells);records.append(record)
        if key is not None:groups[key].append(record)
    return headers,records,groups

def normal(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',s.casefold()) if c.isalnum() and not unicodedata.combining(c))

def prepare(op,inventory,get_book,bounds,check=lambda:None):
    validate(op)
    valid={x['file'] for x in inventory if not x.get('error')}
    for side in ('left','right'):
        if op[side]['file'] not in valid:raise ValueError('Origem não inventariada: '+side)
    lh,l,lg=read(op['left'],get_book,bounds,check);rh,r,rg=read(op['right'],get_book,bounds,check)
    common=lg.keys()&rg.keys()
    pairs=sum(len(lg[k])*len(rg[k]) for k in common)
    lm=sum(len(lg[k]) for k in common);rm=sum(len(rg[k]) for k in common)
    lo=len(l)-lm;ro=len(r)-rm
    repeat_l=sum(len(v)>1 for v in lg.values());repeat_r=sum(len(v)>1 for v in rg.values())
    repeat_match=sum(len(lg[k])>1 or len(rg[k])>1 for k in common)
    many=sum(len(lg[k])>1 and len(rg[k])>1 for k in common)
    rows=pairs+(lo if op['mode'] in ('left','full') else 0)+(ro if op['mode']=='full' else 0)
    width=3+len(lh)+len(rh)
    a=Counter(normal(v) for _,v in lh if normal(v));b=Counter(normal(v) for _,v in rh if normal(v))
    suggestions=[{'left':lc,'right':rc,'label':lv} for lc,lv in lh for rc,rv in rh if normal(lv) and normal(lv)==normal(rv) and a[normal(lv)]==b[normal(rv)]==1]
    report={'left_rows':len(l),'right_rows':len(r),'matched_left':lm,'matched_right':rm,'matched_pairs':pairs,
            'left_only':lo,'right_only':ro,'left_missing_key':sum(x[1] is None for x in l),'right_missing_key':sum(x[1] is None for x in r),
            'left_duplicate_keys':repeat_l,'right_duplicate_keys':repeat_r,'repeated_matched_keys':repeat_match,'many_to_many_keys':many,
            'output_rows':rows,'output_cells':(rows+1)*width,'mode':op['mode'],'duplicates':op['duplicates'],'suggestions':suggestions,
            'blocked':bool(op['duplicates']=='reject' and (repeat_l or repeat_r)) or (rows+1)*width>10000}
    return lh,rh,l,r,lg,rg,report

def pairs_for(op,l,r,rg):
    used=set()
    for left in l:
        matches=rg.get(left[1],[]) if left[1] is not None else []
        if matches:
            for right in matches:
                used.add(right[0]);yield left,right
        elif op['mode'] in ('left','full'):yield left,None
    if op['mode']=='full':
        for right in r:
            if right[0] not in used:yield None,right

def preview(root,inventory,op):
    import engine
    validate(op)
    if any(op['file'].casefold()==x['file'].casefold() for x in inventory) or (root/op['file']).exists() or (root/op['file']).is_symlink():
        raise ValueError('O cruzamento exige um arquivo novo: '+op['file'])
    books={}
    def get_book(name):
        if name not in books:books[name]=engine.load(engine.within(root,name))
        return books[name]
    try:return prepare(op,inventory,get_book,engine.bounds)[-1]
    finally:
        for w in books.values():w.close()

def make(op,inventory,get_book,bounds,state,log,step,max_cells):
    lh,rh,l,r,lg,rg,report=prepare(op,inventory,get_book,bounds)
    if op['duplicates']=='reject' and (report['left_duplicate_keys'] or report['right_duplicate_keys']):
        raise ValueError('Chaves repetidas detectadas. Revise a prévia ou autorize explicitamente expand para multiplicar correspondências.')
    if report['output_cells']+len(log)>max_cells:raise ValueError('Join excederia o limite de 10 mil alterações. Reduza o intervalo.')
    w=Workbook();s=w.active;s.title=op['sheet']
    def put(row,col,value,source=None,fmt=None,header=False):
        c=s.cell(row,col);before=state(c);c.value=value
        if isinstance(value,str):c.data_type='s'
        if fmt:c.number_format=fmt
        if header:c.fill=PatternFill('solid',fgColor='FF5654D9');c.font=Font(bold=True,color='FFFFFFFF')
        log.append({'step':step,'op':'join','file':op['file'],'sheet':s.title,'cell':c.coordinate,'before':before,'after':state(c),'source':source,'workflow_node':op.get('workflow_node')})
    try:
        headers=['Situação','Linha esquerda','Linha direita']+['E '+col+(' — '+label if label else '') for col,label in lh]+['D '+col+(' — '+label if label else '') for col,label in rh]
        for k,v in enumerate(headers,1):put(1,k,v,header=True)
        for row,(left,right) in enumerate(pairs_for(op,l,r,rg),2):
            status='CORRESPONDENTE' if left and right else 'SOMENTE ESQUERDA' if left else 'SOMENTE DIREITA'
            put(row,1,status);put(row,2,left[0] if left else None);put(row,3,right[0] if right else None)
            pos=4
            for side,record,headers_side in [('left',left,lh),('right',right,rh)]:
                spec=op[side]
                for i in range(len(headers_side)):
                    src=record[2][i] if record else None
                    put(row,pos,src.value if src else None,{'file':spec['file'],'sheet':spec['sheet'],'cell':src.coordinate} if src else None,src.number_format if src else None)
                    pos+=1
        s.freeze_panes='D2';s.auto_filter.ref='A1:'+get_column_letter(len(headers))+str(report['output_rows']+1)
        for k,header in enumerate(headers,1):s.column_dimensions[get_column_letter(k)].width=min(42,max(18,len(header)+3))
        return w,report
    except Exception:w.close();raise
