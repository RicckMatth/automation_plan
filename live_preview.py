"""Read-only paired spreadsheet windows from the approved simulation."""
import hashlib
from io import BytesIO
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
import engine

def original(root,result,file):
    if file in result.get('created',[]): return None
    p=engine.within(root,file)
    raw=p.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=result['hashes'].get(file): raise ValueError('Origem mudou depois da simulação. Simule novamente.')
    return raw

def catalog(result):
    items=[]
    for file,data in result['outputs'].items():
        w=load_workbook(BytesIO(data),read_only=True,keep_links=False)
        try: items.append({'file':file,'new':file in result.get('created',[]),'sheets':w.sheetnames})
        finally: w.close()
    return items

def rgb(color):
    return color.rgb[-6:] if color is not None and color.type=='rgb' and isinstance(color.rgb,str) else None

def grid(raw,sheet_name,start_row,start_col):
    if raw is None: return None
    w=load_workbook(BytesIO(raw),keep_links=False)
    cached=load_workbook(BytesIO(raw),data_only=True,keep_links=False)
    try:
        if sheet_name not in w.sheetnames: return None
        s=w[sheet_name]; v=cached[sheet_name]
        rows=[]
        for row in range(start_row,start_row+40):
            line=[]
            for col in range(start_col,start_col+16):
                cell=s.cell(row,col); value=v.cell(row,col).value if cell.data_type=='f' else cell.value
                line.append({'value':engine.serial(value),'formula':cell.value if cell.data_type=='f' and isinstance(cell.value,str) else None,'bold':bool(cell.font.bold),'fill':rgb(cell.fill.fgColor) if cell.fill.patternType=='solid' else None,'color':rgb(cell.font.color),'format':cell.number_format})
            rows.append(line)
        return {'rows':rows,'max_row':max(s.max_row,start_row),'max_column':max(s.max_column,start_col)}
    finally: w.close(); cached.close()

def compare(root,result,file,sheet_name,row=1,col=1):
    if file not in result['outputs']: raise ValueError('Arquivo não pertence à simulação.')
    if type(row)!=int or type(col)!=int or not 1<=row<=1048537 or not 1<=col<=16369: raise ValueError('Janela inválida.')
    raw=original(root,result,file)
    after=grid(result['outputs'][file],sheet_name,row,col)
    if after is None: raise ValueError('Aba inexistente no resultado.')
    before=grid(raw,sheet_name,row,col)
    return {'before':before,'after':after,'row':row,'col':col,'columns':[get_column_letter(c) for c in range(col,col+16)]}
