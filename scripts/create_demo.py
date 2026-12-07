from pathlib import Path
from openpyxl import Workbook

folder=Path(__file__).resolve().parents[1]/'workspace_data'/'demo'
folder.mkdir(parents=True,exist_ok=True)
for year in range(2022,2027):
    path=folder/f'Receitas_{year}.xlsx'
    if path.exists(): continue
    w=Workbook()
    s=w.active
    s.title='Receitas'
    s.append(['Mês','Receita','Despesa'])
    for month in range(1,13): s.append([month,10000*month,2500*month])
    w.save(path)
    w.close()
print('Demonstração: '+str(folder))

from create_reconciliation_demo import create
print('Conciliação: '+str(create(folder.parent/'demo_conciliacao')))

from create_cleaning_demo import create as create_cleaning
print('Limpeza: '+str(create_cleaning(folder.parent/'demo_limpeza')))

from create_join_demo import create as create_join
print('Smart Join: '+str(create_join(folder.parent/'demo_join')))

from create_pdf_demo import create as create_pdf
print('PDF: '+str(create_pdf(folder.parent/'demo_pdf')))
