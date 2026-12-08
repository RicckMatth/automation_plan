"""Document scanner: PDFCraft rendering, local OpenCV cleanup, bounded PDF exports."""
import json, math, shutil, subprocess, tempfile
from pathlib import Path
from io import BytesIO
from threading import BoundedSemaphore
import cv2
import numpy as np
from PIL import Image, ImageOps
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
import document_ocr

MAX_BYTES=20*1024*1024
MAX_SIDE=2600
MAX_PIXELS=25_000_000
MAX_PAGES=10
BUSY=BoundedSemaphore(1)

def image_from(raw):
    if not raw or len(raw)>MAX_BYTES:raise ValueError('Imagem acima de 20 MB ou vazia.')
    try:
        with Image.open(BytesIO(raw)) as im:
            if im.format not in ('JPEG','PNG'):raise ValueError('Use JPG ou PNG.')
            if im.width*im.height>MAX_PIXELS:raise ValueError('Imagem acima de 25 megapixels.')
            if im.width<40 or im.height<40:raise ValueError('Imagem pequena demais.')
            im=ImageOps.exif_transpose(im)
            im.thumbnail((MAX_SIDE,MAX_SIDE))
            # Flatten transparency to white instead of black.
            rgba=im.convert('RGBA')
            bg=Image.new('RGBA',rgba.size,'white');bg.alpha_composite(rgba)
            return cv2.cvtColor(np.array(bg.convert('RGB')),cv2.COLOR_RGB2BGR)
    except ValueError:raise
    except Exception:raise ValueError('Não foi possível abrir a imagem.') from None

def png(img):
    ok,out=cv2.imencode('.png',img,[cv2.IMWRITE_PNG_COMPRESSION,3])
    if not ok or len(out)>MAX_BYTES:raise ValueError('Imagem resultante acima do limite.')
    return out.tobytes()

def source(raw,page=1):
    if len(raw)>MAX_BYTES:raise ValueError('Documento acima de 20 MB.')
    if not raw.startswith(b'%PDF-'):
        if page!=1:raise ValueError('Imagens possuem apenas uma página.')
        return png(image_from(raw)),1
    count=document_ocr.valid_pdf(raw)
    if not 1<=page<=count:raise ValueError('Página fora do PDF.')
    with tempfile.TemporaryDirectory(prefix='studio-scan-') as tmp:
        root=Path(tmp);(root/'source.pdf').write_bytes(raw)
        steps=[{'tool':'js_enabled','args':{'enabled':False}},{'tool':'doc_open','args':{'path':'source.pdf'}},{'tool':'page_render','args':{'doc':1,'page':page,'dpi':250},'out':'page.png'}]
        report=document_ocr.script_report(root,steps,60)
        if report.get('ok') is not True or len(report.get('steps',[]))!=3 or any(s.get('status')!='ok' for s in report['steps']):raise ValueError('PDFCraft não concluiu a renderização.')
        results=report['steps'][-1].get('result',[])
        if any(isinstance(x,dict) and x.get('warnings') for x in results):raise ValueError('PDFCraft sinalizou renderização incompleta; confira o original.')
        p=root/'page.png'
        if not p.is_file() or p.stat().st_size>MAX_BYTES:raise ValueError('Página não renderizada ou acima do limite.')
        return png(image_from(p.read_bytes())),count

def ordered(points):
    pts=np.array(points,dtype=np.float32)
    center=pts.mean(axis=0)
    pts=pts[np.argsort(np.arctan2(pts[:,1]-center[1],pts[:,0]-center[0]))]
    return np.roll(pts,-int(np.argmin(pts.sum(axis=1))),axis=0)

def detect(img):
    h,w=img.shape[:2];scale=min(1,1000/max(h,w))
    small=cv2.resize(img,None,fx=scale,fy=scale) if scale<1 else img
    gray=cv2.cvtColor(small,cv2.COLOR_BGR2GRAY)
    edges=cv2.Canny(cv2.GaussianBlur(gray,(5,5),0),50,150)
    edges=cv2.morphologyEx(edges,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8))
    contours,_=cv2.findContours(edges,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    for contour in sorted(contours,key=cv2.contourArea,reverse=True)[:12]:
        if cv2.contourArea(contour)<small.shape[0]*small.shape[1]*.25:break
        quad=cv2.approxPolyDP(contour,.02*cv2.arcLength(contour,True),True)
        if len(quad)==4 and cv2.isContourConvex(quad):
            return (ordered(quad.reshape(4,2))/scale/np.array([w-1,h-1])).clip(0,1).tolist()
    return []

def crop(img,points):
    if not isinstance(points,list) or len(points)!=4 or any(not isinstance(p,list) or len(p)!=2 or any(type(v) not in (float,int) or not math.isfinite(v) or not 0<=v<=1 for v in p) for p in points):raise ValueError('Marque quatro cantos válidos.')
    h,w=img.shape[:2];pts=ordered(np.array(points)*[w-1,h-1])
    if not cv2.isContourConvex(pts) or cv2.contourArea(pts)<w*h*.05:raise ValueError('Recorte muito pequeno ou inválido.')
    a,b,c,d=pts
    width=int(max(np.linalg.norm(b-a),np.linalg.norm(c-d)))
    height=int(max(np.linalg.norm(d-a),np.linalg.norm(c-b)))
    if min(width,height)<40:raise ValueError('Recorte pequeno demais.')
    scale=min(1,MAX_SIDE/max(width,height));width=int(width*scale);height=int(height*scale)
    dst=np.array([[0,0],[width-1,0],[width-1,height-1],[0,height-1]],dtype=np.float32)
    return cv2.warpPerspective(img,cv2.getPerspectiveTransform(pts,dst),(width,height),borderValue=(255,255,255))

def deskew(img):
    gray=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
    edges=cv2.Canny(gray,50,150)
    lines=cv2.HoughLinesP(edges,1,np.pi/180,70,minLineLength=max(45,img.shape[1]//12),maxLineGap=15)
    angles=[]
    if lines is not None:
        for x,y,x2,y2 in lines[:,0]:
            angle=math.degrees(math.atan2(int(y2)-int(y),int(x2)-int(x)))
            angle=(angle+90)%180-90
            if abs(angle)<=12:angles.append(angle)
    if len(angles)<3:return img,0
    angle=float(np.median(angles))
    if abs(angle)<.3 or np.median(np.abs(np.array(angles)-angle))>3:return img,0
    h,w=img.shape[:2];m=cv2.getRotationMatrix2D((w/2,h/2),angle,1)
    nw=int(h*abs(m[0,1])+w*abs(m[0,0]));nh=int(h*abs(m[0,0])+w*abs(m[0,1]))
    m[0,2]+=(nw-w)/2;m[1,2]+=(nh-h)/2
    return cv2.warpAffine(img,m,(nw,nh),borderValue=(255,255,255)),round(angle,2)

def treat(raw,settings):
    if not isinstance(settings,dict) or set(settings)!={'crop','points','rotate','deskew','denoise','mode','contrast','sharpness'}:raise ValueError('Configuração inválida.')
    if settings['crop'] not in ('none','auto','manual') or settings['mode'] not in ('color','gray','bw') or type(settings['rotate']) is not int or settings['rotate'] not in (0,90,180,270):raise ValueError('Modo de tratamento inválido.')
    if any(type(settings[k]) is not bool for k in ('deskew','denoise')) or any(type(settings[k]) is not int or not 0<=settings[k]<=100 for k in ('contrast','sharpness')):raise ValueError('Ajustes inválidos.')
    img=image_from(raw);points=[];warnings=[]
    if settings['crop']=='auto':
        points=detect(img)
        if not points:warnings.append('Bordas não identificadas com segurança; imagem inteira preservada.')
    elif settings['crop']=='manual':points=settings['points']
    if points or settings['crop']=='manual':img=crop(img,points)
    if settings['rotate']:img=cv2.rotate(img,{90:cv2.ROTATE_90_CLOCKWISE,180:cv2.ROTATE_180,270:cv2.ROTATE_90_COUNTERCLOCKWISE}[settings['rotate']])
    angle=0
    if settings['deskew']:img,angle=deskew(img)
    if settings['denoise']:img=cv2.medianBlur(img,3)
    if settings['contrast']:
        lab=cv2.cvtColor(img,cv2.COLOR_BGR2LAB);l,a,b=cv2.split(lab)
        l=cv2.createCLAHE(clipLimit=1+settings['contrast']/25,tileGridSize=(8,8)).apply(l)
        img=cv2.cvtColor(cv2.merge((l,a,b)),cv2.COLOR_LAB2BGR)
    if settings['sharpness']:
        factor=settings['sharpness']/100
        img=cv2.addWeighted(img,1+factor,cv2.GaussianBlur(img,(0,0),1.2),-factor,0)
    if settings['mode']!='color':
        img=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
        if settings['mode']=='bw':img=cv2.adaptiveThreshold(img,255,cv2.ADAPTIVE_THRESH_GAUSSIAN_C,cv2.THRESH_BINARY,31,12)
    return png(img),{'points':points,'angle':angle,'warnings':warnings,'width':img.shape[1],'height':img.shape[0]}

def export_pdf(images,searchable=False):
    if not 1<=len(images)<=MAX_PAGES or sum(map(len,images))>60*1024*1024:raise ValueError('Exporte de 1 a 10 páginas, até 60 MB no total.')
    if searchable and not document_ocr.portuguese_available():raise ValueError('PDF pesquisável requer Tesseract português instalado.')
    writer=PdfWriter()
    with tempfile.TemporaryDirectory(prefix='studio-scan-export-') as tmp:
        for i,raw in enumerate(images,1):
            img=image_from(raw);h,w=img.shape[:2]
            if searchable:
                p=Path(tmp)/'page.png';p.write_bytes(png(img))
                try:
                    with tempfile.TemporaryFile() as out:
                        result=subprocess.run([shutil.which('tesseract'),str(p),'stdout','-l','por','--dpi','250','--psm','3','pdf'],stdout=out,stderr=subprocess.DEVNULL,env=document_ocr.environment(),timeout=60,check=False)
                        if result.returncode or out.tell()>MAX_BYTES:raise ValueError('Tesseract não gerou PDF pesquisável na página '+str(i)+'.')
                        out.seek(0);data=out.read(MAX_BYTES+1)
                except (OSError,subprocess.TimeoutExpired):raise ValueError('Falha ao gerar PDF pesquisável na página '+str(i)+'.') from None
                reader=PdfReader(BytesIO(data))
                if len(reader.pages)!=1 or not (reader.pages[0].extract_text() or '').strip():raise ValueError('Nenhum texto reconhecido na página '+str(i)+'. Exporte PDF de imagem ou ajuste o tratamento.')
            else:
                buf=BytesIO();scale=min(842/max(w,h),72/150)
                c=canvas.Canvas(buf,pagesize=(w*scale,h*scale))
                c.drawImage(ImageReader(Image.fromarray(cv2.cvtColor(img,cv2.COLOR_BGR2RGB))),0,0,width=w*scale,height=h*scale)
                c.save();reader=PdfReader(BytesIO(buf.getvalue()))
            writer.add_page(reader.pages[0])
        out=BytesIO();writer.write(out)
        if out.tell()>60*1024*1024:raise ValueError('PDF exportado acima de 60 MB.')
        return out.getvalue()
