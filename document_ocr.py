"""Standalone, read-only financial OCR using PDFCraft's native ocr_words tool."""
import hashlib, json, math, os, re, shutil, subprocess, tempfile
from pathlib import Path
from io import BytesIO
from threading import BoundedSemaphore
from pypdf import PdfReader
import pdf_transfer

BASE=Path(__file__).resolve().parent/'workspace_data'/'pdfcraft'
MAX_PAGES=10
MAX_WORDS=20000
MAX_REPORT=12*1024*1024
BUSY=BoundedSemaphore(1)

def binary():
    cached=BASE/'bin'/'pdfcraft-cli'
    return str(cached) if cached.is_file() and os.access(cached,os.X_OK) else shutil.which('pdfcraft-cli')

def environment():
    env=dict(os.environ)
    # Never pass provider keys or application secrets into an external document parser.
    env={k:v for k,v in env.items() if not any(word in k.upper() for word in ('KEY','TOKEN','SECRET','PASSWORD','CREDENTIAL','AUTH'))}
    if (BASE/'models').is_dir():env['PDFCRAFT_MODELS']=str(BASE/'models')
    return env

def run_cli(args,timeout=20):
    cli=binary()
    if not cli:raise ValueError('PDFCraft não instalado. Execute bash scripts/install-pdfcraft.sh no terminal.')
    try:
        with tempfile.TemporaryFile() as output:
            result=subprocess.run([cli,*args],stdout=output,stderr=subprocess.DEVNULL,env=environment(),timeout=timeout,check=False)
            if output.tell()>MAX_REPORT:raise ValueError('Resposta OCR acima do limite.')
            output.seek(0);raw=output.read(MAX_REPORT+1)
        data=json.loads(raw)
        if result.returncode or not isinstance(data,dict):
            raise ValueError('PDFCraft não concluiu a operação. Verifique o motor, modelos e idioma instalados.')
        return data
    except (OSError,subprocess.TimeoutExpired,json.JSONDecodeError,UnicodeError):
        raise ValueError('Falha ao executar PDFCraft ou tempo limite excedido. Confira a instalação.') from None

def status():
    if not binary():return {'installed':False,'ready':False,'detail':'Execute bash scripts/install-pdfcraft.sh.'}
    try:
        data=run_cli(['run','ocr_status'])
        return {'installed':True,'ready':data.get('available') is True,'detail':'Motor OCR disponível.' if data.get('available') is True else 'CLI instalada, mas nenhum motor OCR disponível. Confira os modelos ou instale Tesseract.','engine_status':data}
    except ValueError as exc:return {'installed':True,'ready':False,'detail':str(exc)}

def valid_pdf(raw):
    if not raw or len(raw)>pdf_transfer.MAX_BYTES or not raw.startswith(b'%PDF-'):
        raise ValueError('Envie um PDF válido de até 20 MB.')
    try:
        reader=PdfReader(BytesIO(raw),strict=False)
        if reader.is_encrypted:raise ValueError('PDF protegido. Use uma cópia autorizada e desbloqueada.')
        if not 1<=len(reader.pages)<=MAX_PAGES:raise ValueError('OCR: máximo de 10 páginas por documento.')
        return len(reader.pages)
    except ValueError:raise
    except Exception:raise ValueError('Não foi possível abrir o PDF.') from None

def parse_words(data,page_count):
    if not isinstance(data,dict) or data.get('ok') is not True:raise ValueError('PDFCraft não concluiu o OCR.')
    steps=data.get('steps')
    if not isinstance(steps,list) or len(steps)!=3 or any(s.get('status')!='ok' for s in steps):raise ValueError('Relatório OCR incompleto.')
    result=steps[-1].get('result')
    if not isinstance(result,list) or len(result)!=1 or not isinstance(result[0],dict):raise ValueError('Formato OCR inesperado.')
    pages=result[0].get('pages')
    if not isinstance(pages,list) or len(pages)!=page_count:raise ValueError('OCR não retornou todas as páginas.')
    out=[];count=0
    for p in pages:
        if not isinstance(p,dict) or type(p.get('page')) is not int or not isinstance(p.get('words'),list):raise ValueError('Página OCR inválida.')
        words=[]
        for w in p['words']:
            count+=1
            if count>MAX_WORDS:raise ValueError('OCR acima de 20 mil palavras.')
            text=w.get('text');box=w.get('box');conf=w.get('confidence')
            if not isinstance(text,str) or not text.strip() or len(text)>1000 or not isinstance(box,list) or len(box)!=4 or any(type(v) not in (float,int) or not math.isfinite(v) or abs(v)>100000 for v in box) or box[2]<=0 or box[3]<=0:raise ValueError('Palavra OCR inválida.')
            if conf is not None and (type(conf) not in (float,int) or not math.isfinite(conf) or not 0<=conf<=100):raise ValueError('Confiança OCR inválida.')
            words.append({'text':text,'box':box,'confidence':conf,'source':str(w.get('source',''))[:30]})
        # Reading rows by vertical center. Multi-column layouts remain approximate.
        rows=[]
        for w in sorted(words,key=lambda w:(w['box'][1]+w['box'][3]/2,w['box'][0])):
            center=w['box'][1]+w['box'][3]/2
            row=next((r for r in reversed(rows[-4:]) if abs(r['y']-center)<=max(2,min(r['h'],w['box'][3])*.45)),None)
            if row is None:rows.append({'y':center,'h':w['box'][3],'words':[w]})
            else:row['words'].append(w)
        lines=[]
        for n,row in enumerate(sorted(rows,key=lambda r:r['y']),1):
            ws=sorted(row['words'],key=lambda w:w['box'][0])
            text=' '.join(w['text'] for w in ws)
            confidence=min(w['confidence'] for w in ws) if all(w['confidence'] is not None for w in ws) else None
            lines.append({'line':n,'text':text,'confidence':confidence,'words':ws})
        out.append({'page':p['page'],'method':'pdfcraft-ocr','lines':lines,'skipped':str(p.get('skipped',''))[:200],'word_count':len(words)})
    if sorted(p['page'] for p in out)!=list(range(1,page_count+1)):raise ValueError('Numeração OCR inválida.')
    return sorted(out,key=lambda p:p['page'])

def analyze(raw,name,engine='auto'):
    if engine not in ('auto','ocrs','tesseract'):raise ValueError('Motor inválido.')
    count=valid_pdf(raw)
    if not BUSY.acquire(blocking=False):raise ValueError('Já existe um OCR em execução; tente novamente quando terminar.')
    try:
        with tempfile.TemporaryDirectory(prefix='studio-ocr-') as tmp:
            root=Path(tmp)
            (root/'source.pdf').write_bytes(raw)
            steps=[{'tool':'js_enabled','args':{'enabled':False}},{'tool':'doc_open','args':{'path':'source.pdf'}},{'tool':'ocr_words','args':{'doc':1,'pages':list(range(1,count+1)),'force_ocr':True,'skip_text_pages':False,'language':'pt','dpi':250,'engine':engine}}]
            (root/'steps.json').write_text(json.dumps(steps),encoding='utf-8')
            result=run_cli(['run','--script',str(root/'steps.json'),'--root',str(root),'--report'],timeout=240)
            pages=parse_words(result,count)
        doc={'file':name,'sha256':hashlib.sha256(raw).hexdigest(),'pages':pages,'engine':engine,'method':'pdfcraft-ocr'}
        doc['fields']=pdf_transfer.detect(doc)
        # Surface currency-looking literals even when their semantic label is unknown.
        currency=re.compile(r'(?<![\w.,])(?:R\$\s*)?-?(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2}(?![\w.,])')
        amounts=[]
        for p in pages:
            for line in p['lines']:
                for m in currency.finditer(line['text']):
                    amounts.append({'page':p['page'],'line':line['line'],'value':m.group(),'evidence':line['text'],'confidence':line['confidence'],'currency_explicit':m.group().startswith('R$')})
                    if len(amounts)>500:raise ValueError('Mais de 500 candidatos monetários; divida o documento.')
        lookup={(p['page'],l['line']):l for p in pages for l in p['lines']}
        for f in doc['fields']:f['confidence']=lookup[(f['page'],f['line'])]['confidence']
        doc['amounts']=amounts
        doc['summary']={'pages':count,'words':sum(p['word_count'] for p in pages),'fields':len(doc['fields']),'amounts':len(amounts),'empty_pages':[p['page'] for p in pages if not p['lines']],'suspect_lines':sum(l['confidence'] is not None and l['confidence']<70 for p in pages for l in p['lines'])}
        return doc
    finally:BUSY.release()
