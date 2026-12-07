from pathlib import Path
from datetime import datetime
from openpyxl import Workbook

def create(folder):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    p=folder/'Dados_Sujos.xlsx'
    if p.exists():return folder
    w=Workbook();s=w.active;s.title='Dados'
    s.append(['Código','Categoria','Valor','Data'])
    for row in [
        ('001',' Taxa A ','R$ 1.234,56','31/01/2026'),
        ('002',' Taxa B','250,00','01/02/2026'),
        ('002','Taxa B ','1.000,00','28/02/2026'),
        ('003','Taxa C','0007','31/02/2026'),
        ('004','   ','valor pendente','2026-03-01'),
        ('005',None,80.5,datetime(2026,3,2)),
        ('006','Taxa D','=10+5',None)
    ]:s.append(row)
    for col in 'ABCD':s.column_dimensions[col].width=23
    w.save(p);w.close();return folder

if __name__=='__main__':
    print('Limpeza: '+str(create(Path(__file__).resolve().parents[1]/'workspace_data'/'demo_limpeza')))
