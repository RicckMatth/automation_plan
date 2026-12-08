"""Local, in-memory single-run workflow service."""
import secrets
from threading import RLock, Thread, Event
from flask import Blueprint, jsonify, request, send_file
import engine, flow, ai_builder, live_preview, upload_workspace, auditor, studio_store, discovery, cleaning, smart_join, dashboard_builder, pdf_transfer
from execution_live import Execution
import scheduler
import document_ocr
import document_scanner
import process_learning
import smart_mapping
import batch_automation
from io import BytesIO
import json
from time import sleep

bp=Blueprint('studio',__name__)
lock=RLock()
job=None

class Cancelled(Exception): pass

def check(cancel):
    if cancel.is_set(): raise Cancelled('Execução cancelada.')

def history_record(j,status,details=None):
    try: studio_store.record(j,status,details)
    except Exception: pass  # History failure must not invalidate an Excel simulation.

def audit_worker(j,data):
    try:
        report=auditor.review(data,j['result'],j['result']['validation'])
        with lock:
            j['result']['ai_audit']=report
            j['audit_state']={'status':'done','report':report}
            j['result']['ai_status']='done'
            history_record(j,'auditado',{'files':len(j['result']['outputs']),'changes':len(j['result'].get('log',[])),'ai_status':'done'})
    except Exception as e:
        with lock:
            j['audit_state']={'status':'error','error':str(e) if isinstance(e,ValueError) else 'Falha interna do auditor. Tente novamente.'}
            j['result']['ai_status']='error'
            history_record(j,'falha na IA',{'ai_status':'error'})
    finally:
        data.clear()

def worker(j,path,graph):
    try:
        def emit(node,status,message):
            with lock: j['nodes'][node]={'status':status,'message':message}
        j['live'].emit('phase',label='Inventariando arquivos')
        root,inventory=engine.scan(path)
        check(j['cancel'])
        with lock: j['phase']='planejando'; j['inventory']=inventory
        j['live'].emit('phase',label='Compilando fluxo')
        plan=flow.compile_graph(graph,inventory,emit,lambda:check(j['cancel']),root=root)
        check(j['cancel'])
        with lock: j['phase']='simulando'; j['plan']=plan
        j['live'].emit('phase',label='Executando operações em memória')
        result=engine.simulate(root,inventory,plan,emit=j['live'].emit,check=lambda:check(j['cancel']))
        check(j['cancel'])
        with lock:j['phase']='auditando'
        j['live'].emit('phase',label='Auditoria técnica')
        report=auditor.verify(root,result)
        result['validation']=report
        result['ai_status']='idle'
        check(j['cancel'])
        j['live'].emit('phase',label='Simulação concluída — revisão obrigatória')
        with lock:
            j.update(status='review',phase='aguardando aprovação',result=result,root=root)
            history_record(j,'revisão',{'files':len(result['outputs']),'changes':len(result['log']),'pending':report['pending'],'passed':report['passed']})
    except Cancelled:
        j['live'].emit('phase',label='Cancelado — nenhuma alteração aplicada')
        with lock: j.update(status='cancelled',phase='cancelado',result=None)
        history_record(j,'cancelado')
    except Exception as e:
        j['live'].emit('phase',label='Execução interrompida')
        with lock: j.update(status='cancelled' if j['cancel'].is_set() else 'error',phase='cancelado' if j['cancel'].is_set() else 'falhou',error=str(e),result=None)
        history_record(j,j['status'])

def start_job(path,graph,schedule_id=None):
    global job
    job={'id':secrets.token_urlsafe(24),'name':str(graph.get('name','Fluxo'))[:100],'status':'running','phase':'inventariando','nodes':{},'cancel':Event(),'result':None,'live':Execution(),'schedule_id':schedule_id,'graph':graph,'path':path,'released':False}
    history_record(job,'executando')
    Thread(target=worker,args=(job,path,graph),daemon=True).start()
    return job

def scheduler_loop():
    while True:
        try:
            with lock:
                if not job or (job['status']!='running' and job.get('audit_state',{}).get('status')!='running' and (job['status']!='review' or job.get('released'))):
                    item=scheduler.claim()
                    if item:start_job(item['path'],item['graph'],item['id'])
        except Exception:
            # Do not expose file paths or kill the application on scheduler errors.
            pass
        sleep(10)

def start_scheduler():
    Thread(target=scheduler_loop,daemon=True,name='studio-scheduler').start()

@bp.get('/studio')
def page():
    from flask import current_app
    return current_app.send_static_file('studio.html')

@bp.post('/api/studio')
def action():
    global job
    try:
        d=request.get_json(); op=d.get('action')
        if op=='test_node':
            root,items=engine.scan(d['path'])
            partial=flow.preview_graph(d['graph'],d['node'])
            plan=flow.compile_graph(partial,items,root=root,preview=True)
            simulated=engine.simulate(root,items,plan) if plan['operations'] else None
            return jsonify(trace=plan['trace'],outputs=plan['data_outputs'],changes=len(simulated['log']) if simulated else 0,node=d['node'])
        if op=='batch_inventory':
            root,items=engine.scan(d['path'])
            return jsonify(files=items,pdfs=pdf_transfer.inventory(root))
        if op=='batch_prepare':
            root,items=engine.scan(d['path'])
            return jsonify(batch_automation.prepare(root,items,d['spec']))
        if op=='learn_list':return jsonify(procedures=process_learning.listing())
        if op=='learn_detail':return jsonify(process_learning.describe(d['procedure']))
        if op=='learn_delete':
            process_learning.delete(d['procedure']);return jsonify(ok=True)
        if op=='learn_prepare':
            root,items=engine.scan(d['path'])
            return jsonify(process_learning.prepare(d['procedure'],root,items,d.get('bindings'),d.get('rows')))
        if op=='schedule_save':
            root,items=engine.scan(d['path'])
            graph=d['graph'];flow.validate(graph)
            if any(n['type']=='ai' for n in graph['nodes']):raise ValueError('Agende apenas fluxos determinísticos.')
            plan=flow.compile_graph(graph,items,root=root)
            if any(x['op']=='pdf_transfer' for x in plan['operations']):raise ValueError('Mapeamentos PDF atuais não são agendáveis.')
            return jsonify(id=scheduler.save(root,graph,d['spec']))
        if op=='schedule_toggle':
            scheduler.toggle(d['schedule'],d['enabled']);return jsonify(ok=True)
        if op=='schedule_delete':
            scheduler.delete(d['schedule']);return jsonify(ok=True)
        if op=='schedule_list':
            with lock:
                active={k:job[k] for k in ('id','name','status','phase','schedule_id')} if job and job.get('schedule_id') and not job.get('released') else None
            return jsonify(schedules=scheduler.listing(),active=active)
        if op=='schedule_attach':
            with lock:
                if not job or not job.get('schedule_id') or job.get('released') or d.get('id')!=job['id']:raise ValueError('Execução agendada indisponível.')
                return jsonify(graph=job['graph'],path=job['path'],id=job['id'],inventory=job.get('inventory',[]))
        if op=='schedule_discard':
            with lock:
                if not job or not job.get('schedule_id') or d.get('id')!=job['id'] or job['status']=='running' or job.get('audit_state',{}).get('status')=='running':raise ValueError('Execução não pode ser descartada agora.')
                job['released']=True
                history_record(job,'descartado')
                return jsonify(ok=True)
        if op=='library_list': return jsonify(flows=studio_store.list_flows(),history=studio_store.history())
        if op=='library_save':
            path=d.get('path','')
            if path: path=str(engine.scan(path)[0])
            return jsonify(id=studio_store.save(d['graph'],d.get('project','Geral'),path))
        if op=='library_load': return jsonify(graph=studio_store.load(d['id']),path=studio_store.source_path(d['id']))
        if op=='library_delete':
            studio_store.delete(d['id']); return jsonify(ok=True)
        if op=='ai_build':
            return jsonify(ai_builder.generate(d))
        if op=='ocr_status':return jsonify(document_ocr.status())
        if op in ('pdf_suggest','pdf_preflight'):
            root,items=engine.scan(d['path'])
            if op=='pdf_suggest':return jsonify(smart_mapping.suggest(root,items,d['file'],d['sheet'],d['row'],d['fields'],d['reserved']))
            return jsonify(smart_mapping.preview(root,items,d['operations']))
        if op=='pdf_list':
            root,items=engine.scan(d['path'])
            return jsonify(files=pdf_transfer.inventory(root))
        if op in ('pdf_analyze','pdf_ai'):
            root,items=engine.scan(d['path'])
            doc=pdf_transfer.analyze(root,d['file'],d.get('backend','auto'))
            if op=='pdf_ai':
                if d.get('consent') is not True:raise ValueError('Autorize o envio do texto do PDF ao provedor.')
                if d.get('sha256')!=doc['sha256']:raise ValueError('PDF mudou; analise novamente.')
                return jsonify(fields=pdf_transfer.ai_fields(doc,d.get('provider'),d.get('model'),d.get('key',''),d.get('prompt','')))
            return jsonify(doc)
        if op=='dashboard_preview':
            root,items=engine.scan(d['path'])
            return jsonify(dashboard_builder.preview(root,items,d['operation']))
        if op=='join_preview':
            root,items=engine.scan(d['path'])
            return jsonify(smart_join.preview(root,items,d['operation']))
        if op=='quality':
            root,items=engine.scan(d['path'])
            return jsonify(cleaning.diagnostic(root,items,d['file'],d['sheet'],d['range'],d['rule'],d.get('key_column')))
        if op=='discover':
            root,items=engine.scan(d['path'])
            return jsonify(discovery.discover(root,items))
        if op=='scan':
            root,items=engine.scan(d['path'])
            return jsonify(files=items)
        if op=='cell_picker':
            root,items=engine.scan(d['path'])
            if d['file'] not in {i['file'] for i in items if not i.get('error')}:raise ValueError('Arquivo não inventariado.')
            return jsonify(engine.cell_picker(root,d['file'],d['sheet'],d.get('row',1),d.get('col',1)))
        if op=='preview':
            root,items=engine.scan(d['path'])
            if d['file'] not in {i['file'] for i in items if not i.get('error')}: raise ValueError('Arquivo não inventariado.')
            return jsonify(engine.preview(root,d['file'],d['sheet']))
        with lock:
            if op=='run':
                if job and (job['status']=='running' or job.get('audit_state',{}).get('status')=='running'): raise ValueError('Já existe uma execução ou auditoria em andamento.')
                if job and job.get('schedule_id') and job['status']=='review' and not job.get('released'):raise ValueError('Revise ou descarte o resultado agendado na central de agendamentos.')
                graph=d['graph']; flow.validate(graph)
                path=d['path']
                if not isinstance(path,str) or not path.strip(): raise ValueError('Informe a pasta autorizada.')
                start_job(path,graph)
                return jsonify(id=job['id'])
            if not job or d.get('id')!=job['id']: raise ValueError('Execução inexistente ou substituída.')
            if op=='learn_save':
                if job['status']!='review' or not job.get('export_approved') or d.get('consent') is not True:raise ValueError('Exporte uma execução aprovada antes de ensinar o procedimento.')
                if job['result'].get('ai_status')=='running':raise ValueError('Aguarde a auditoria.')
                recipe=process_learning.from_approved(job['root'],job['inventory'],job['result'])
                return jsonify(id=process_learning.save(d['name'],recipe),kind=recipe['kind'])
            if op=='stop':
                if job['status']=='running': job['cancel'].set()
                return jsonify(ok=True)
            if op=='status':
                data={k:job[k] for k in ('id','status','phase','nodes')}
                data['live']=job['live'].snapshot()
                if 'error' in job: data['error']=job['error']
                if job['status']=='review':
                    result=job['result']; data.update(changes=result['log'],files=list(result['outputs']),plan=job['plan'],catalog=live_preview.catalog(result),validation=result['validation'],cleaning=result.get('cleaning',[]),dashboards=result.get('dashboards',[]),ai_audit=result.get('ai_audit'),ai_status=result.get('ai_status','idle'))
                return jsonify(data)
            if op=='preview_result':
                if job['status']!='review': raise ValueError('Simule o fluxo primeiro.')
                return jsonify(live_preview.compare(job['root'],job['result'],d['file'],d['sheet'],d.get('row',1),d.get('col',1)))
            if op=='ai_audit':
                if job['status']!='review': raise ValueError('Simule primeiro.')
                if d.get('consent') is not True: raise ValueError('Autorize envio do contexto ao auditor externo.')
                if job.get('audit_state',{}).get('status')=='running': raise ValueError('Auditoria de IA já em andamento.')
                job['audit_state']={'status':'running'}
                job['result']['ai_status']='running'
                job['result'].pop('ai_audit',None)
                Thread(target=audit_worker,args=(job,dict(d)),daemon=True).start()
                return jsonify(status='running'),202
            if op=='ai_audit_status':
                return jsonify(job.get('audit_state',{'status':'idle'}))
            if op=='export':
                if job['status']!='review' or d.get('approved') is not True: raise ValueError('Revise e aprove a execução primeiro.')
                if not job['result']['validation']['passed']: raise ValueError('Auditoria técnica detectou divergências; exportação bloqueada.')
                if job['result'].get('ai_status')=='running': raise ValueError('A auditoria IA está em andamento. Aguarde o parecer para baixar o pacote completo.')
                if job['result'].get('ai_status')=='error' and d.get('without_ai') is not True: raise ValueError('A auditoria IA falhou. Confirme a exportação sem parecer ou tente novamente.')
                package=engine.export(job['root'],job['result'])
                job['released']=True
                job['export_approved']=True
                history_record(job,'exportado',{'files':len(job['result']['outputs']),'changes':len(job['result']['log']),'ai_status':job['result'].get('ai_status')})
                return send_file(package,mimetype='application/zip',as_attachment=True,download_name='automation-studio-'+job['id'][:8]+'.zip')
            raise ValueError('Ação desconhecida.')
    except Exception as e:
        return jsonify(error=str(e)),400

@bp.post('/api/studio/scanner')
def scanner_upload():
    if not document_scanner.BUSY.acquire(blocking=False):return jsonify(error='Já existe uma digitalização em andamento.'),409
    try:
        request.max_content_length=65*1024*1024
        action=request.form.get('action')
        if action=='export':
            files=request.files.getlist('pages')
            if not 1<=len(files)<=document_scanner.MAX_PAGES:raise ValueError('Selecione de 1 a 10 páginas.')
            images=[f.stream.read(document_scanner.MAX_BYTES+1) for f in files]
            if any(len(x)>document_scanner.MAX_BYTES for x in images):raise ValueError('Página acima do limite.')
            searchable=request.form.get('searchable')=='true'
            data=document_scanner.export_pdf(images,searchable)
            return send_file(BytesIO(data),mimetype='application/pdf',as_attachment=True,download_name='documento-digitalizado.pdf')
        uploaded=request.files.get('file')
        if not uploaded:raise ValueError('Selecione um documento.')
        raw=uploaded.stream.read(document_scanner.MAX_BYTES+1)
        if action=='source':
            data,count=document_scanner.source(raw,int(request.form.get('page','1')))
            response=send_file(BytesIO(data),mimetype='image/png');response.headers['X-Page-Count']=str(count);return response
        if action=='treat':
            data,meta=document_scanner.treat(raw,json.loads(request.form.get('settings','{}')))
            response=send_file(BytesIO(data),mimetype='image/png')
            response.headers['X-Scan-Meta']=json.dumps(meta,ensure_ascii=True,separators=(',',':'))
            return response
        raise ValueError('Ação de digitalização inválida.')
    except Exception as e:
        return jsonify(error=str(e) if isinstance(e,ValueError) else 'Falha no processamento da digitalização. Confira o documento e os motores instalados.'),400
    finally:document_scanner.BUSY.release()

@bp.post('/api/studio/ocr')
def ocr_upload():
    try:
        request.max_content_length=22*1024*1024
        uploaded=request.files.get('file')
        if not uploaded:raise ValueError('Selecione um PDF.')
        name=(uploaded.filename or 'documento.pdf').replace('\\','/').split('/')[-1][:180]
        if not name.lower().endswith('.pdf'):raise ValueError('Selecione um arquivo PDF.')
        return jsonify(document_ocr.analyze(uploaded.stream.read(document_ocr.pdf_transfer.MAX_BYTES+1),name,request.form.get('engine','auto')))
    except Exception as e:
        return jsonify(error=str(e) if isinstance(e,ValueError) else 'Falha interna no reconhecimento. Confira o documento e o motor.'),400

@bp.post('/api/studio/upload')
def upload():
    try:
        request.max_content_length=82*1024*1024
        return jsonify(upload_workspace.import_files(request.files.getlist('files'),request.form.getlist('paths')))
    except Exception as e:
        return jsonify(error=str(e)),400
