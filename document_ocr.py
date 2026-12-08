"""Standalone, read-only financial OCR using PDFCraft's native ocr_words tool."""
import csv, hashlib, json, math, os, re, shutil, subprocess, tempfile, time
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
            steps=data.get('steps',[]) if isinstance(data,dict) else []
            failed=next((s for s in steps if isinstance(s,dict) and s.get('status')=='error'),{})
            stage=failed.get('tool')
            stage=stage if stage in ('js_enabled','doc_open','ocr_words','page_render') else 'CLI'
            error=str(failed.get('error','')).lower()
            if 'unsupported language' in error or 'enum' in error:
                detail='Idioma não aceito pela versão instalada.'
            elif 'model' in error:detail='Modelos de reconhecimento indisponíveis ou incompatíveis.'
            elif 'permission' in error or 'copy' in error:detail='Documento com restrição de acesso ou cópia.'
            elif 'root' in error:detail='Falha de acesso à pasta temporária.'
            else:detail='A etapa retornou erro; confira a instalação e as restrições do documento.'
            raise ValueError('PDFCraft — '+stage+': '+detail+' (código '+str(result.returncode)+').')
        return data
    except (OSError,subprocess.TimeoutExpired,json.JSONDecodeError,UnicodeError):
        raise ValueError('Falha ao executar PDFCraft ou tempo limite excedido. Confira a instalação.') from None

def portuguese_available():
    exe=shutil.which('tesseract')
    if not exe:return False
    try:
        p=subprocess.run([exe,'--list-langs'],capture_output=True,text=True,timeout=10,env=environment(),check=False)
        return p.returncode==0 and 'por' in (p.stdout+'\n'+p.stderr).splitlines()
    except (OSError,subprocess.SubprocessError):return False

def status():
    if not binary():return {'installed':False,'ready':False,'detail':'Execute bash scripts/install-pdfcraft.sh.'}
    try:
        data=run_cli(['run','ocr_status'])
        native=any(e.get('id')=='ocrs' and e.get('available') is True for e in data.get('engines',[]))
        pt=portuguese_available()
        ready=native or pt
        data['studio_engines']=[{'id':'ocrs','available':native,'language':'en'},{'id':'tesseract','available':pt,'language':'por','pipeline':'PDFCraft render + Tesseract TSV'}]
        return {'installed':True,'ready':ready,'detail':('OCR disponível: '+('Rust (latino sem acentos)' if native else '')+(' · ' if native and pt else '')+('Tesseract português' if pt else '')) if ready else 'CLI instalada, mas sem modelos Rust ou Tesseract português. Execute o instalador e instale tesseract-ocr-por.','engine_status':data}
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

def script_report(root,steps,timeout):
    (root/'steps.json').write_text(json.dumps(steps),encoding='utf-8')
    return run_cli(['run','--script',str(root/'steps.json'),'--root',str(root),'--report'],timeout=timeout)

def portuguese_words(root,count):
    """Rasterize with PDFCraft and recognize Portuguese with installed Tesseract.
    This is deliberately separate from PDFCraft ocr_words (which accepts only en in 0.23.2).
    """
    exe=shutil.which('tesseract')
    if not exe or not portuguese_available():raise ValueError('Tesseract português indisponível. Instale tesseract-ocr e tesseract-ocr-por.')
    deadline=time.monotonic()+240
    pages=[];dpi=250
    for page in range(1,count+1):
        remaining=deadline-time.monotonic()
        if remaining<=0:raise ValueError('Tempo limite do OCR excedido.')
        steps=[{'tool':'js_enabled','args':{'enabled':False}},{'tool':'doc_open','args':{'path':'source.pdf'}},{'tool':'page_render','args':{'doc':1,'page':page,'dpi':dpi},'out':'page.png'}]
        report=script_report(root,steps,min(60,remaining))
        if report.get('ok') is not True or len(report.get('steps',[]))!=3:raise ValueError('PDFCraft: renderização incompleta.')
        results=report['steps'][-1].get('result',[])
        if any(isinstance(x,dict) and x.get('warnings') for x in results):raise ValueError('PDFCraft sinalizou renderização incompleta; revise o PDF original.')
        image=root/'page.png'
        if not image.is_file():raise ValueError('PDFCraft não retornou a imagem da página.')
        try:
            with tempfile.TemporaryFile() as out:
                remaining=deadline-time.monotonic()
                if remaining<=0:raise ValueError('Tempo limite do OCR excedido.')
                p=subprocess.run([exe,str(image),'stdout','-l','por','--psm','3','tsv'],stdout=out,stderr=subprocess.DEVNULL,env=environment(),timeout=min(60,remaining),check=False)
                if p.returncode:raise ValueError('Tesseract falhou na página '+str(page)+'. Confira o idioma por.')
                if out.tell()>MAX_REPORT:raise ValueError('Resposta Tesseract acima do limite.')
                out.seek(0);raw=out.read(MAX_REPORT+1).decode('utf-8')
            words=[]
            for row in csv.DictReader(raw.splitlines(),delimiter='\t'):
                text=(row.get('text') or '').strip()
                if row.get('level')!='5' or not text:continue
                conf=float(row['conf'])
                box=[float(row[k])*72/dpi for k in ('left','top','width','height')]
                words.append({'text':text,'confidence':conf if 0<=conf<=100 else None,'box':box,'source':'tesseract-por'})
                if len(words)>MAX_WORDS:raise ValueError('OCR acima de 20 mil palavras.')
            pages.append({'page':page,'words':words})
        except (OSError,subprocess.SubprocessError,UnicodeError,KeyError,TypeError):
            raise ValueError('Tesseract não conseguiu reconhecer a página '+str(page)+'.') from None
        finally:image.unlink(missing_ok=True)
    # Reuse the word validator/row builder with an explicitly identified hybrid pipeline.
    result={'ok':True,'steps':[{'status':'ok'},{'status':'ok'},{'status':'ok','result':[{'pages':pages}]}]}
    parsed=parse_words(result,count)
    for p in parsed:p['method']='pdfcraft-render+tesseract-por'
    return parsed

def analyze(raw,name,engine='auto'):
    if engine not in ('auto','ocrs','tesseract'):raise ValueError('Motor inválido.')
    count=valid_pdf(raw)
    if not BUSY.acquire(blocking=False):raise ValueError('Já existe um OCR em execução; tente novamente quando terminar.')
    try:
        with tempfile.TemporaryDirectory(prefix='studio-ocr-') as tmp:
            root=Path(tmp)
            (root/'source.pdf').write_bytes(raw)
            requested=engine
            if engine=='auto':
                engine='tesseract' if portuguese_available() else 'ocrs'
            if engine=='tesseract':
                pages=portuguese_words(root,count)
                method='pdfcraft-render+tesseract-por'
            else:
                steps=[{'tool':'js_enabled','args':{'enabled':False}},{'tool':'doc_open','args':{'path':'source.pdf'}},{'tool':'ocr_words','args':{'doc':1,'pages':list(range(1,count+1)),'force_ocr':True,'skip_text_pages':False,'language':'en','dpi':250,'engine':'ocrs'}}]
                pages=parse_words(script_report(root,steps,240),count)
                method='pdfcraft-ocr'
        doc={'file':name,'sha256':hashlib.sha256(raw).hexdigest(),'pages':pages,'requested_engine':requested,'engine':engine,'method':method,'language':'por' if engine=='tesseract' else 'en'}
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
