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
        words=[];discarded=0;unlocated=[];unknown=0
        for w in p['words']:
            count+=1
            if count>MAX_WORDS:raise ValueError('OCR acima de 20 mil palavras.')
            if not isinstance(w,dict):discarded+=1;continue
            text=w.get('text');box=w.get('box');conf=w.get('confidence')
            if not isinstance(text,str) or not text.strip() or len(text)>1000:
                discarded+=1;continue
            if not isinstance(box,list) or len(box)!=4 or any(type(v) not in (float,int) or not math.isfinite(v) or abs(v)>100000 for v in box) or box[2]<=0 or box[3]<=0:
                unlocated.append(text.strip());continue
            if conf is not None and (type(conf) not in (float,int) or not math.isfinite(conf) or not 0<=conf<=100):
                conf=None;unknown+=1
            words.append({'text':text.strip(),'box':box,'confidence':conf,'source':str(w.get('source',''))[:30]})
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
            pieces=[];previous=None;segments=[]
            for w in ws:
                if previous:
                    gap=w['box'][0]-(previous['box'][0]+previous['box'][2]);split=gap>max(8,min(w['box'][3],previous['box'][3])*1.5)
                    pieces.append('   ' if split else ' ')
                else:split=True
                if split:segments.append({'text':w['text'],'x':w['box'][0],'right':w['box'][0]+w['box'][2]})
                else:
                    segments[-1]['text']+=' '+w['text'];segments[-1]['right']=max(segments[-1]['right'],w['box'][0]+w['box'][2])
                pieces.append(w['text']);previous=w
            text=''.join(pieces)
            confidence=min(w['confidence'] for w in ws) if all(w['confidence'] is not None for w in ws) else None
            lines.append({'line':n,'text':text,'confidence':confidence,'words':ws,'segments':segments,'y':row['y'],'height':row['h']})
        out.append({'page':p['page'],'method':'pdfcraft-ocr','lines':lines,'skipped':str(p.get('skipped',''))[:200],'word_count':len(words),'discarded_words':discarded,'unlocated_words':unlocated,'invalid_confidences':unknown})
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
                try:conf=float(row['conf'])
                except (TypeError,ValueError,KeyError):conf=None
                try:box=[float(row[k])*72/dpi for k in ('left','top','width','height')]
                except (TypeError,ValueError,KeyError):box=None
                words.append({'text':text,'confidence':conf if conf is not None and 0<=conf<=100 else None,'box':box,'source':'tesseract-por'})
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

# A decimal candidate may be split into adjacent OCR tokens. Never replace characters
# (O -> 0, period -> comma, etc.). Preserve the exact evidence and flag spacing.
MONEY=re.compile(r'(?<![\w.,])(?:R\s*\$\s*)?-?\s*(?:[0-9]{1,3}(?:[ \t]?\.[ \t]?[0-9]{3})+|[0-9]+)[ \t]?,[ \t]?[0-9]{2}(?![\w.,])',re.I)
DATE=re.compile(r'(?<!\d)\d{2}/\d{2}/\d{4}(?!\d)')
LABELS={**pdf_transfer.FIELDS,'referencia':['referencia','mes de referencia','mes de consumo'],'unidade_consumidora':['unidade consumidora','numero da unidade consumidora','uc'],'valor_a_pagar':pdf_transfer.FIELDS['valor_a_pagar']+['valor a pagar (r$)','total a pagar (r$)','valor do documento','total do documento']}
def digital_pages(raw):
    """Prefer the PDF text layer in automatic mode when every page has readable text.
    Layout whitespace is retained; there are no fabricated word boxes or OCR confidence.
    """
    reader=PdfReader(BytesIO(raw),strict=False)
    # Respect copy restrictions instead of silently taking another extraction route.
    if reader.is_encrypted:return None
    pages=[];total=0
    for n,p in enumerate(reader.pages,1):
        try:text=p.extract_text(extraction_mode='layout') or ''
        except Exception:return None
        total+=len(text)
        if total>pdf_transfer.MAX_TEXT:return None
        if len(re.findall(r'\w+',text))<8 or '\ufffd' in text:return None
        lines=[{'line':i,'text':line.rstrip(),'confidence':None,'words':[],'segments':[{'text':m.group().strip(),'x':m.start(),'right':m.end()} for m in re.finditer(r'\S(?:.*?\S)?(?=[ \t]{2,}|$)',line.rstrip())]} for i,line in enumerate(text.splitlines(),1) if line.strip()]
        pages.append({'page':n,'method':'pdf-text-layer','lines':lines,'word_count':len(re.findall(r'\S+',text)),'discarded_words':0,'unlocated_words':[],'invalid_confidences':0})
    return pages

def analyze_fields(doc):
    """Candidate extraction, not verified semantic classification."""
    fields=[];amounts=[];seen=set()
    labels=sorted(((pdf_transfer.norm(a),key) for key,aliases in LABELS.items() for a in aliases),key=lambda p:-len(p[0]))
    money_fields={'valor_total','valor_pago','valor_a_pagar'}
    date_fields={'data_emissao','data_pagamento','vencimento'}
    def add_field(key,value,p,l,evidence,association):
        value=value.strip()
        if not value or len(value)>1000:return
        ident=(key,p['page'],l['line'],value)
        if ident in seen:return
        seen.add(ident)
        fields.append({'field':key,'value':value,'page':p['page'],'line':l['line'],'evidence':evidence,'method':p['method'],'confidence':l['confidence'],'association':association})
    def match_label(segment):
        # Normalization is only used for label recognition, never for returned values.
        for i in range(1,min(len(segment),110)+1):
            if i<len(segment) and segment[i] not in ' :\t(':continue
            label=pdf_transfer.norm(segment[:i].strip(' :\t'))
            matches=[key for a,key in labels if a==label]
            if matches:
                yield i,matches[0]
    def extract_value(key,tail):
        tail=tail.strip(' :\t')
        if key in money_fields:
            matches=list(MONEY.finditer(tail))
            return matches[0].group().strip() if len(matches)==1 else None
        if key in date_fields:
            matches=list(DATE.finditer(tail))
            return matches[0].group() if len(matches)==1 else None
        return tail if tail and not any(True for _ in match_label(tail)) else None
    def segments_of(line):
        return line.get('segments') or [{'text':m.group().strip(),'x':m.start(),'right':m.end()} for m in re.finditer(r'\S(?:.*?\S)?(?=[ \t]{2,}|$)',line['text'].rstrip())]
    for p in doc['pages']:
        lines=p['lines']
        for i,l in enumerate(lines):
            # Do not join monetary tokens across detected column gaps.
            positioned=segments_of(l)
            segments=[s['text'] for s in positioned]
            for segment in segments:
                for m in MONEY.finditer(segment):
                    value=m.group().strip()
                    # Explicitly exclude percentages.
                    if segment[m.end():].lstrip().startswith('%'):continue
                    amounts.append({'page':p['page'],'line':l['line'],'value':value,'evidence':l['text'],'confidence':l['confidence'],'currency_explicit':bool(re.match(r'R\s*\$',value,re.I)),'spacing_review':bool(re.search(r'(?<=\d)\s*[.,]\s+(?=\d)|(?<=\d)\s+[.,](?=\d)',value))})
                    if len(amounts)>500:raise ValueError('Mais de 500 candidatos monetários; divida o documento.')
            for j,segment in enumerate(segments):
                matches=list(match_label(segment))
                if not matches:continue
                end,key=max(matches,key=lambda x:x[0]);tail=segment[end:].strip(' :\t')
                value=extract_value(key,tail)
                if value:
                    add_field(key,value,p,l,l['text'],'mesma linha')
                    continue
                if tail:continue
                # Adjacent columns: only typed amounts/dates, never arbitrary text from another column.
                if j+1<len(segments) and key in money_fields|date_fields:
                    candidate=segments[j+1]
                    value=extract_value(key,candidate)
                    if value and re.fullmatch(MONEY if key in money_fields else DATE,candidate):
                        add_field(key,value,p,l,l['text'],'coluna adjacente — conferir')
                # Header above a value: only a unique typed candidate in the same column,
                # with bounded vertical distance. Never infer from a distant unrelated row.
                if i+1<len(lines) and key in money_fields|date_fields:
                    nxt=lines[i+1]
                    close=nxt['line']==l['line']+1
                    if 'y' in l and 'y' in nxt:close=close and 0<nxt['y']-l['y']<=max(24,l['height']*3)
                    if not close:continue
                    anchor=positioned[j];following=segments_of(nxt)
                    pattern=MONEY if key in money_fields else DATE
                    tolerance=8 if 'y' in l else 3
                    aligned=[s for s in following if re.fullmatch(pattern,s['text']) and anchor['x']-tolerance<=s['x']<=anchor['right']+tolerance and (j+1==len(positioned) or s['x']<positioned[j+1]['x']-tolerance)]
                    # Do not claim the same value belongs to two neighboring headers.
                    if len(aligned)==1:
                        candidate=aligned[0]
                        overlaps=sum(other['x']-tolerance<=candidate['x']<=other['right']+tolerance for other in positioned)
                        if overlaps==1:add_field(key,candidate['text'],p,nxt,l['text']+'\n'+nxt['text'],'abaixo do cabeçalho — conferir')
    doc['fields']=fields;doc['amounts']=amounts
    return doc

def analyze(raw,name,engine='auto'):
    if engine not in ('auto','ocrs','tesseract'):raise ValueError('Motor inválido.')
    count=valid_pdf(raw)
    if not BUSY.acquire(blocking=False):raise ValueError('Já existe um OCR em execução; tente novamente quando terminar.')
    try:
        with tempfile.TemporaryDirectory(prefix='studio-ocr-') as tmp:
            root=Path(tmp)
            (root/'source.pdf').write_bytes(raw)
            requested=engine
            digital=digital_pages(raw) if engine=='auto' else None
            if engine=='auto':
                engine='text' if digital is not None else 'tesseract' if portuguese_available() else 'ocrs'
            if engine=='text':
                pages=digital;method='pdf-text-layer'
            elif engine=='tesseract':
                pages=portuguese_words(root,count)
                method='pdfcraft-render+tesseract-por'
            else:
                steps=[{'tool':'js_enabled','args':{'enabled':False}},{'tool':'doc_open','args':{'path':'source.pdf'}},{'tool':'ocr_words','args':{'doc':1,'pages':list(range(1,count+1)),'force_ocr':True,'skip_text_pages':False,'language':'en','dpi':250,'engine':'ocrs'}}]
                pages=parse_words(script_report(root,steps,240),count)
                method='pdfcraft-ocr'
        doc={'file':name,'sha256':hashlib.sha256(raw).hexdigest(),'pages':pages,'requested_engine':requested,'engine':engine,'method':method,'language':'por' if engine=='tesseract' else 'en' if engine=='ocrs' else None}
        analyze_fields(doc)
        amounts=doc['amounts']
        doc['summary']={'pages':count,'words':sum(p['word_count'] for p in pages),'fields':len(doc['fields']),'amounts':len(amounts),'empty_pages':[p['page'] for p in pages if not p['lines']],'suspect_lines':sum(l['confidence'] is not None and l['confidence']<70 for p in pages for l in p['lines']),'unknown_lines':sum(l['confidence'] is None for p in pages for l in p['lines']),'unlocated_words':sum(len(p.get('unlocated_words',[])) for p in pages),'discarded_words':sum(p.get('discarded_words',0) for p in pages)}
        return doc
    finally:BUSY.release()
