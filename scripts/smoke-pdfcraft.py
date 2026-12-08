"""Manual/CI integration smoke: image-only PDF, real PDFCraft Tesseract backend."""
import sys
from pathlib import Path
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import document_ocr

font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',56)
image=Image.new('RGB',(1300,500),'white')
draw=ImageDraw.Draw(image)
for y,text in [(60,'Nota fiscal: 000123'),(170,'Valor total: R$ 1.234,56'),(280,'Empenho: 000045')]:
    draw.text((60,y),text,font=font,fill='black')
buf=BytesIO()
c=canvas.Canvas(buf,pagesize=(650,250))
c.drawImage(ImageReader(image),0,0,width=650,height=250)
c.save()
status=document_ocr.status()
assert all(x['available'] for x in status['engine_status']['studio_engines']), 'Motores indisponíveis'
for engine in ('tesseract','ocrs','auto'):
    doc=document_ocr.analyze(buf.getvalue(),'digitalizado-ficticio.pdf',engine)
    assert doc['summary']['words']>0, engine+': OCR não retornou palavras'
    if engine!='ocrs':
        assert any(a['value'].replace(' ','').endswith('1.234,56') for a in doc['amounts']), engine+': valor fictício não reconhecido'
    else:
        assert any('123' in l['text'] or '045' in l['text'] for p in doc['pages'] for l in p['lines']), 'OCRS não reconheceu identificador fictício'
    print(engine+': '+str(doc['summary']['words'])+' palavras; pipeline '+doc['method'])

# Multi-column digital invoice: original text layer and labels on separate rows.
digital=BytesIO()
c=canvas.Canvas(digital)
c.drawString(40,790,'Fatura ficticia de energia - demonstracao de layout')
c.drawString(40,740,'VENCIMENTO')
c.drawString(300,740,'TOTAL A PAGAR')
c.drawString(40,725,'10/12/2026')
c.drawString(300,725,'R$ 987,65')
c.drawString(40,680,'Valor pago: R$ 100,00')
c.save()
doc=document_ocr.analyze(digital.getvalue(),'fatura-ficticia.pdf','auto')
assert doc['engine']=='text'
assert any(a['value']=='R$ 987,65' for a in doc['amounts'])
assert any(f['field']=='valor_pago' and f['value']=='R$ 100,00' for f in doc['fields'])
print('Fatura digital: '+str(doc['summary']['fields'])+' campos candidatos, '+str(doc['summary']['amounts'])+' valores candidatos')

# Exercise the real PDFCraft rasterizer, scanner enhancement and searchable export.
import document_scanner
from pypdf import PdfReader
src,count=document_scanner.source(buf.getvalue(),1)
assert count==1
out,meta=document_scanner.treat(src,{'crop':'none','points':[],'rotate':0,'deskew':False,'denoise':False,'mode':'gray','contrast':0,'sharpness':0})
assert meta['width']>100 and meta['height']>100
searchable=document_scanner.export_pdf([out],True)
reader=PdfReader(BytesIO(searchable))
assert len(reader.pages)==1
assert '1.234,56' in (reader.pages[0].extract_text() or '').replace(' ','')
print('Scanner PDFCraft: renderização, tratamento e PDF pesquisável verificados.')
