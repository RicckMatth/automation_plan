"""Synthetic reconciliation fixtures. Never overwrite existing files."""
from pathlib import Path
from openpyxl import Workbook
from openpyxl.worksheet.table import Table

def create(folder):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    def write(name,tab,header,row,records):
        path=folder/name
        if path.exists():return
        w=Workbook();s=w.active;s.title=tab
        if row>1:s['A1']='DEMONSTRAÇÃO — dados fictícios'
        for c,v in enumerate(header,1):s.cell(row,c,v)
        for r,values in enumerate(records,row+1):
            for c,v in enumerate(values,1):s.cell(r,c,v)
        if name=='Cadastro.xlsx':s.add_table(Table(displayName='CadastroCategorias',ref='A'+str(row)+':B'+str(row+len(records))))
        w.save(path);w.close()
    write('Previsao.xlsx','Previsao',['Código','Valor previsto'],1,[('001',1000),('002',2000),('003',1500),('004',800),('005',500),('005',250),('007',300)])
    write('Pagamentos.xlsx','Pagamentos',['Lote','Código','Valor pago'],4,[(1,'001',1000),(1,'002',1200),(2,'003',1600),(2,'005',500),(3,'005',250),(3,'006',400),(4,'007',300)])
    write('Cadastro.xlsx','Cadastro',['Código','Categoria'],2,[('001','Taxa A'),('002','Taxa A'),('003','Taxa B'),('004','Taxa B'),('005','Taxa C'),('005','Taxa D'),('006','Taxa C')])
    return folder

if __name__=='__main__':
    print('Conciliação: '+str(create(Path(__file__).resolve().parents[1]/'workspace_data'/'demo_conciliacao')))
