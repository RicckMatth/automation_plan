from pathlib import Path
from reportlab.pdfgen import canvas
from openpyxl import Workbook

def create(folder):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    for name,lines in [('Nota_000123.pdf',['NOTA FISCAL - DEMONSTRACAO FICTICIA','Numero da nota: 000123','Fornecedor: Empresa Exemplo Ltda','CNPJ: 00.000.000/0001-00','Data de emissao: 03/12/2026','Valor total: R$ 12.345,67','Empenho: 000045','Descricao: Equipamentos de informatica']),('Pagamento_000123.pdf',['PAGAMENTO - DEMONSTRACAO FICTICIA','Numero da nota: 000123','Data de pagamento: 04/12/2026','Valor pago: R$ 12.000,00','Processo: 000987'])]:
        p=folder/name
        if not p.exists():
            c=canvas.Canvas(str(p))
            for i,line in enumerate(lines):c.drawString(60,790-i*24,line)
            c.save()
    for name,tab,headers in [('Controle_Notas.xlsx','Notas',['Nota','Fornecedor','CNPJ','Emissao','Valor total','Empenho']),('Controle_Pagamentos.xlsx','Pagamentos',['Nota','Data pagamento','Valor pago','Processo'])]:
        p=folder/name
        if not p.exists():
            w=Workbook();w.active.title=tab;w.active.append(headers);w.save(p);w.close()
    return folder
