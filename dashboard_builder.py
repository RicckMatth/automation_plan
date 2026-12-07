"""Auditable dashboards from explicit, original literal sources, never expanded joins."""
import re,math
from decimal import Decimal
from datetime import date,datetime
from collections import defaultdict
from openpyxl import Workbook
from openpyxl.chart import BarChart,LineChart,PieChart,DoughnutChart,Reference
from openpyxl.styles import Font,PatternFill,Alignment
from openpyxl.utils.cell import column_index_from_string,get_column_letter
from openpyxl.cell.cell import MergedCell

def validate(op):
    required={'op','file','sheet','series','group','chart'}
    if not isinstance(op,dict) or not required.issubset(op) or set(op)-required-{'workflow_node','difference'} or op['op']!='dashboard':
        raise ValueError('Dashboard: campos inválidos.')
    if not isinstance(op['file'],str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 _.-]{0,90}\.xlsx',op['file'],re.I) or '..' in op['file']:
        raise ValueError('Dashboard exige nome de arquivo XLSX novo e simples.')
    if not isinstance(op['sheet'],str) or not 1<=len(op['sheet'])<=31 or re.search(r'[:\\/?*\[\]]',op['sheet']) or op['sheet'].casefold() in ('dados agrupados','fontes'):
        raise ValueError('Nome de aba inválido ou reservado.')
    if op['group'] not in ('text','month','year') or op['chart'] not in ('bar','line','pie','doughnut'):raise ValueError('Agrupamento ou gráfico inválido.')
    series=op['series']
    if not isinstance(series,list) or not 1<=len(series)<=4:raise ValueError('Selecione de uma a quatro séries.')
    if op['chart'] in ('pie','doughnut') and len(series)!=1:raise ValueError('Pizza e rosca exigem uma única série.')
    if type(op.get('difference',False)) is not bool or op.get('difference') and len(series)!=2:raise ValueError('Diferença exige duas séries.')
    labels=set()
    for spec in series:
        if not isinstance(spec,dict) or set(spec)!={'label','file','sheet','range','group_column','value_column'}:raise ValueError('Série inválida.')
        if any(not isinstance(v,str) or not 1<=len(v)<=250 or not v.strip() for v in spec.values()):raise ValueError('Campos da série precisam ser textos não vazios.')
        if len(spec['label'])>60 or spec['label'].strip().casefold() in labels:raise ValueError('Rótulos de série precisam ser distintos e ter até 60 caracteres.')
        labels.add(spec['label'].strip().casefold())
        for k in ('group_column','value_column'):
            if not re.fullmatch('[A-Za-z]{1,3}',spec[k]):raise ValueError('Use letras de colunas.')
        if spec['group_column'].upper()==spec['value_column'].upper():raise ValueError('Grupo e valor exigem colunas distintas.')
    return op

def group_key(cell,mode):
    v=cell.value
    if cell.data_type in ('f','e') or isinstance(cell,MergedCell) or cell.coordinate in cell.parent.merged_cells:raise ValueError('Grupo inválido: '+cell.coordinate)
    if mode=='text':
        if not isinstance(v,str) or not v.strip() or len(v)>120:raise ValueError('Grupo textual literal obrigatório: '+cell.coordinate)
        if re.match(r'(?i)^\s*(?:sub\s*total|total|grand total)(?:\s|:|$)',v):raise ValueError('Possível linha de total: '+cell.coordinate+'; exclua totais do intervalo.')
        return v
    if isinstance(v,(date,datetime)):return v.strftime('%Y-%m' if mode=='month' else '%Y')
    if isinstance(v,str):
        if re.fullmatch(r'[0-9]{4}-(?:0[1-9]|1[0-2])',v) and int(v[:4])>=1:return v if mode=='month' else v[:4]
        if mode=='year' and re.fullmatch(r'[0-9]{4}',v) and int(v)>=1:return v
    raise ValueError('Período exige data Excel ou texto AAAA-MM (AAAA para ano): '+cell.coordinate)

def prepare(op,inventory,get_book,bounds,check=lambda:None):
    validate(op)
    valid={i['file'] for i in inventory if not i.get('error')}
    all_groups=set();summaries=[];details=[]
    for spec in op['series']:
        if spec['file'] not in valid:raise ValueError('Use somente arquivos de origem inventariados.')
        w=get_book(spec['file'])
        if spec['sheet'] not in w.sheetnames:raise ValueError('Aba não encontrada: '+spec['sheet'])
        s=w[spec['sheet']];a,b,c,d=bounds(spec['range'])
        g=column_index_from_string(spec['group_column'].upper());v=column_index_from_string(spec['value_column'].upper())
        if c>s.max_column or d>s.max_row or not a<=g<=c or not a<=v<=c:raise ValueError('Intervalo ou coluna fora da origem: '+spec['file'])
        values=defaultdict(Decimal);coords=defaultdict(list)
        for r in range(b,d+1):
            check();gc,vc=s.cell(r,g),s.cell(r,v)
            if gc.value is None and vc.value is None:continue
            group=group_key(gc,op['group'])
            x=vc.value
            if vc.data_type in ('f','e','d') or isinstance(vc,MergedCell) or vc.coordinate in s.merged_cells or type(x) not in (int,float) or not math.isfinite(x):
                raise ValueError('Valor numérico literal obrigatório: '+spec['file']+'!'+vc.coordinate)
            amount=Decimal(str(x))
            if abs(amount)>Decimal('100000000000') or amount!=amount.quantize(Decimal('.01')):raise ValueError('Valor fora do limite ou mais de duas casas: '+vc.coordinate)
            values[group]+=amount;coords[group].append(vc.coordinate)
        if not values:raise ValueError('Série sem dados: '+spec['label'])
        all_groups.update(values)
        summaries.append({'label':spec['label'],'total':float(sum(values.values(),Decimal(0))),'records':sum(map(len,coords.values())),'source':dict(spec)})
        details.append((values,coords))
    groups=sorted(all_groups)
    if len(groups)>120:raise ValueError('Dashboard: até 120 grupos; reduza o intervalo.')
    rows=[{'group':g,'values':[float(values.get(g,Decimal(0))) for values,_ in details]} for g in groups]
    if op['chart'] in ('pie','doughnut') and (any(r['values'][0]<0 for r in rows) or not any(r['values'][0]>0 for r in rows)):
        raise ValueError('Pizza e rosca exigem valores não negativos e total positivo.')
    report={'series':summaries,'rows':rows,'group':op['group'],'chart':op['chart'],'difference':float(sum(details[1][0].values(),Decimal(0))-sum(details[0][0].values(),Decimal(0))) if op.get('difference') else None,'scope':'Somas de cada origem literal, sem expansão de relacionamentos. Grupos ausentes em uma série recebem zero.'}
    return report,details

def preview(root,inventory,op):
    import engine
    validate(op)
    if any(op['file'].casefold()==x['file'].casefold() for x in inventory) or (root/op['file']).exists() or (root/op['file']).is_symlink():raise ValueError('Escolha um arquivo de saída novo.')
    books={}
    def book(f):
        if f not in books:books[f]=engine.load(engine.within(root,f))
        return books[f]
    try:return prepare(op,inventory,book,engine.bounds)[0]
    finally:
        for w in books.values():w.close()

def make(op,inventory,get_book,bounds,state,log,step,max_cells):
    report,details=prepare(op,inventory,get_book,bounds)
    w=Workbook();s=w.active;s.title=op['sheet'];data=w.create_sheet('Dados agrupados');sources=w.create_sheet('Fontes')
    def put(tab,r,k,value,source=None,header=False,money=False):
        if len(log)>=max_cells:raise ValueError('Limite de alterações excedido.')
        c=tab.cell(r,k);before=state(c);c.value=value
        if isinstance(value,str):c.data_type='s'
        if header:c.fill=PatternFill('solid',fgColor='FF5654D9');c.font=Font(bold=True,color='FFFFFFFF')
        if money:c.number_format='#,##0.00'
        log.append({'step':step,'op':'dashboard','file':op['file'],'sheet':tab.title,'cell':c.coordinate,'before':before,'after':state(c),'source':source,'workflow_node':op.get('workflow_node')})
    try:
        put(s,1,1,'Dashboard gerencial',header=True)
        put(s,2,1,'Somas das bases de origem — sem expansão de join')
        for k,v in enumerate(['Indicador','Valor','Registros'],1):put(s,4,k,v,header=True)
        for r,info in enumerate(report['series'],5):
            spec=info['source'];src={'file':spec['file'],'sheet':spec['sheet'],'cell':spec['range'],'cells':[coord for items in details[r-5][1].values() for coord in items]}
            put(s,r,1,info['label']);put(s,r,2,info['total'],src,money=True);put(s,r,3,info['records'],src)
        if report['difference'] is not None:
            r=5+len(report['series']);put(s,r,1,'Diferença (2ª − 1ª série)');put(s,r,2,report['difference'],money=True)
        for k,v in enumerate(['Grupo']+[i['label'] for i in report['series']],1):put(data,1,k,v,header=True)
        for r,row in enumerate(report['rows'],2):
            g=row['group'];put(data,r,1,g)
            for k,value in enumerate(row['values'],2):
                spec=op['series'][k-2];coords=details[k-2][1].get(g,[])
                src={'file':spec['file'],'sheet':spec['sheet'],'cell':spec['range'],'cells':coords}
                put(data,r,k,value,src,money=True)
        for k,v in enumerate(['Série','Arquivo','Aba','Intervalo','Grupo','Valor','Registros'],1):put(sources,1,k,v,header=True)
        for r,info in enumerate(report['series'],2):
            spec=info['source']
            for k,v in enumerate([info['label'],spec['file'],spec['sheet'],spec['range'],spec['group_column'],spec['value_column'],info['records']],1):put(sources,r,k,v)
        chart={'bar':BarChart,'line':LineChart,'pie':PieChart,'doughnut':DoughnutChart}[op['chart']]()
        if op['chart']=='bar':chart.type='col';chart.grouping='clustered';chart.overlap=0
        chart.title='Comparativo por grupo';chart.width=24;chart.height=12
        chart.add_data(Reference(data,min_col=2,max_col=len(op['series'])+1,min_row=1,max_row=len(report['rows'])+1),titles_from_data=True)
        chart.set_categories(Reference(data,min_col=1,min_row=2,max_row=len(report['rows'])+1))
        s.add_chart(chart,'A11')
        for tab in (s,data,sources):
            tab.sheet_view.showGridLines=False
            for col in range(1,tab.max_column+1):tab.column_dimensions[get_column_letter(col)].width=34 if col==1 else 24
        s.column_dimensions['A'].width=43
        data.freeze_panes='B2';data.auto_filter.ref=data.dimensions
        sources.freeze_panes='A2';sources.auto_filter.ref=sources.dimensions
        return w,report
    except Exception:w.close();raise
