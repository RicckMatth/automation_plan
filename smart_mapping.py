"""Local deterministic PDF mapping suggestions and read-only preflight."""
import engine,pdf_transfer
from openpyxl.utils.cell import get_column_letter

def book_for(root,inventory,books,file,sheet):
    if file not in {f['file'] for f in inventory if not f.get('error')}:raise ValueError('Arquivo não inventariado.')
    if file not in books:books[file]=engine.load(engine.within(root,file))
    return engine.sheet(books[file],sheet)

def suggest(root,inventory,file,sheet,row,fields,reserved):
    if type(row) is not int or not 2<=row<=1048576:raise ValueError('Escolha uma linha de destino a partir da linha 2.')
    if not isinstance(fields,list) or not 1<=len(fields)<=100 or any(not isinstance(f,str) for f in fields):raise ValueError('Selecione os campos.')
    if not isinstance(reserved,list) or len(reserved)>100 or any(not isinstance(v,str) for v in reserved):raise ValueError('Reservas inválidas.')
    books={}
    try:
        s=book_for(root,inventory,books,file,sheet)
        headers={}
        for col in range(1,s.max_column+1):
            c=s.cell(1,col)
            key=pdf_transfer.header_field(c.value) if c.data_type=='s' and c.coordinate not in s.merged_cells else None
            if key:headers.setdefault(key,[]).append(col)
        out=[];taken=set(reserved)
        for field in fields:
            cols=headers.get(field,[])
            if fields.count(field)!=1 or len(cols)!=1:
                out.append({'cell':None,'reason':'Campo ou cabeçalho ausente/ambíguo.'});continue
            col=cols[0];c=s.cell(row,col)
            if c.value is not None or c.coordinate in s.merged_cells or c.coordinate in taken:
                out.append({'cell':None,'reason':'Destino ocupado, mesclado ou reservado.'});continue
            taken.add(c.coordinate)
            out.append({'cell':c.coordinate,'header':s.cell(1,col).value,'type':pdf_transfer.EXPECTED_TYPES[field]})
        return {'suggestions':out}
    finally:
        for w in books.values():w.close()

def preview(root,inventory,ops):
    if not isinstance(ops,list) or not 1<=len(ops)<=100:raise ValueError('Selecione de 1 a 100 campos.')
    if any(not isinstance(op,dict) for op in ops):raise ValueError('Operação inválida.')
    for op in ops:pdf_transfer.validate(op)
    if len({op['file'] for op in ops})>2:raise ValueError('Use até dois arquivos Excel.')
    books={};cache={};rows=[];seen=set()
    try:
        for op in ops:
            item={'pdf':op['pdf'],'file':op['file'],'sheet':op['sheet'],'cell':op['cell'],'value':op['selection'].get('value'),'field':None,'header':None,'status':'blocked','errors':[],'warnings':[]}
            try:
                s=book_for(root,inventory,books,op['file'],op['sheet'])
                x,y,x2,y2=engine.bounds(op['cell'])
                if x!=x2 or y!=y2:raise ValueError('Selecione uma célula.')
                c=s.cell(y,x)
                dest=(op['file'],op['sheet'],c.coordinate)
                if dest in seen:raise ValueError('Destino repetido.')
                seen.add(dest)
                if c.value is not None or c.coordinate in s.merged_cells:raise ValueError('Destino ocupado ou mesclado.')
                value,fmt,source=pdf_transfer.prepare(root,op,cache)
                item.update(pdf_transfer.mapping_check(s,c,source,op['selection']['type']))
                item['evidence']=source['evidence'];item['page']=source['page'];item['line']=source['line']
            except ValueError as err:item['errors'].append(str(err));item['status']='blocked'
            rows.append(item)
        return {'rows':rows,'blocked':sum(x['status']=='blocked' for x in rows),'review':sum(x['status']=='review' for x in rows),'documents':len({x['pdf'] for x in rows}),'files':len({x['file'] for x in rows})}
    finally:
        for w in books.values():w.close()
