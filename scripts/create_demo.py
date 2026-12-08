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

learning_folder=create_pdf(folder.parent/'demo_learning')
from reportlab.pdfgen import canvas
for name,lines in [
    ('Nota_000999.pdf',['NOTA FISCAL - DEMONSTRACAO FICTICIA','Numero da nota: 000999','Fornecedor: Empresa Nova Ltda','CNPJ: 00.000.000/0002-00','Data de emissao: 07/12/2026','Valor total: R$ 321,45','Empenho: 000078','Descricao: Material de demonstracao']),
    ('Pagamento_000999.pdf',['PAGAMENTO - DEMONSTRACAO FICTICIA','Numero da nota: 000999','Data de pagamento: 08/12/2026','Valor pago: R$ 300,00','Processo: 000654'])
]:
    target=learning_folder/name
    if not target.exists():
        c=canvas.Canvas(str(target))
        for i,line in enumerate(lines):c.drawString(60,790-i*24,line)
        c.save()
print('Aprendizagem: '+str(learning_folder))
