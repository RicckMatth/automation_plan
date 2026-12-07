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
doc=document_ocr.analyze(buf.getvalue(),'digitalizado-ficticio.pdf','tesseract')
assert doc['summary']['words']>0, 'OCR não retornou palavras'
assert any(a['value'].replace(' ','').endswith('1.234,56') for a in doc['amounts']), 'Valor fictício não reconhecido'
print('PDFCraft OCR real: valor fictício identificado, '+str(doc['summary']['words'])+' palavras.')
