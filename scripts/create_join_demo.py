from pathlib import Path
from openpyxl import Workbook

def create(folder):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    def write(name,tab,header,row,records):
        p=folder/name
        if p.exists():return
        w=Workbook();s=w.active;s.title=tab
        if row>1:s['A1']='Dados fictícios para teste'
        for c,v in enumerate(header,1):s.cell(row,c,v)
        for r,values in enumerate(records,row+1):
            for c,v in enumerate(values,1):s.cell(r,c,v)
        w.save(p);w.close()
    write('Receitas.xlsx','Receitas',['Código','Período','Categoria','Previsto'],1,[('001','2026-01','Taxa A',100),('001','2026-02','Taxa A',200),('002','2026-01','Taxa B',300),('003','2026-01','Taxa C',400),('004','2026-01','Taxa D',500),('004','2026-01','Taxa D',600)])
    write('Pagamentos.xlsx','Pagamentos',['Período','Código','Lote','Pago'],4,[('2026-01','001','P1',100),('2026-02','001','P2',180),('2026-01','002','P3',300),('2026-01','004','P4',200),('2026-01','004','P5',300),('2026-02','005','P6',50)])
    return folder

if __name__=='__main__':
    print(create(Path(__file__).resolve().parents[1]/'workspace_data'/'demo_join'))
