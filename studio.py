"""Local, in-memory single-run workflow service."""
import secrets
from threading import RLock, Thread, Event
from flask import Blueprint, jsonify, request, send_file
import engine, flow, ai_builder, live_preview

bp=Blueprint('studio',__name__)
lock=RLock()
job=None

class Cancelled(Exception): pass

def check(cancel):
    if cancel.is_set(): raise Cancelled('Execução cancelada.')

def worker(j,path,graph):
    try:
        def emit(node,status,message):
            with lock: j['nodes'][node]={'status':status,'message':message}
        root,inventory=engine.scan(path)
        check(j['cancel'])
        with lock: j['phase']='planejando'; j['inventory']=inventory
        plan=flow.compile_graph(graph,inventory,emit,lambda:check(j['cancel']))
        check(j['cancel'])
        with lock: j['phase']='simulando'; j['plan']=plan
        result=engine.simulate(root,inventory,plan)
        check(j['cancel'])
        with lock:
            j.update(status='review',phase='aguardando aprovação',result=result,root=root)
    except Cancelled:
        with lock: j.update(status='cancelled',phase='cancelado',result=None)
    except Exception as e:
        with lock: j.update(status='cancelled' if j['cancel'].is_set() else 'error',phase='cancelado' if j['cancel'].is_set() else 'falhou',error=str(e),result=None)

@bp.get('/studio')
def page():
    from flask import current_app
    return current_app.send_static_file('studio.html')

@bp.post('/api/studio')
def action():
    global job
    try:
        d=request.get_json(); op=d.get('action')
        if op=='ai_build':
            return jsonify(ai_builder.generate(d))
        if op=='scan':
            root,items=engine.scan(d['path'])
            return jsonify(files=items)
        if op=='preview':
            root,items=engine.scan(d['path'])
            if d['file'] not in {i['file'] for i in items if not i.get('error')}: raise ValueError('Arquivo não inventariado.')
            return jsonify(engine.preview(root,d['file'],d['sheet']))
        with lock:
            if op=='run':
                if job and job['status']=='running': raise ValueError('Já existe uma execução em andamento.')
                graph=d['graph']; flow.validate(graph)
                path=d['path']
                if not isinstance(path,str) or not path.strip(): raise ValueError('Informe a pasta autorizada.')
                job={'id':secrets.token_urlsafe(24),'status':'running','phase':'inventariando','nodes':{},'cancel':Event(),'result':None}
                Thread(target=worker,args=(job,path,graph),daemon=True).start()
                return jsonify(id=job['id'])
            if not job or d.get('id')!=job['id']: raise ValueError('Execução inexistente ou substituída.')
            if op=='stop':
                if job['status']=='running': job['cancel'].set()
                return jsonify(ok=True)
            if op=='status':
                data={k:job[k] for k in ('id','status','phase','nodes')}
                if 'error' in job: data['error']=job['error']
                if job['status']=='review':
                    result=job['result']; data.update(changes=result['log'],files=list(result['outputs']),plan=job['plan'],catalog=live_preview.catalog(result))
                return jsonify(data)
            if op=='preview_result':
                if job['status']!='review': raise ValueError('Simule o fluxo primeiro.')
                return jsonify(live_preview.compare(job['root'],job['result'],d['file'],d['sheet'],d.get('row',1),d.get('col',1)))
            if op=='export':
                if job['status']!='review' or d.get('approved') is not True: raise ValueError('Revise e aprove a execução primeiro.')
                return send_file(engine.export(job['root'],job['result']),mimetype='application/zip',as_attachment=True,download_name='automation-studio.zip')
            raise ValueError('Ação desconhecida.')
    except Exception as e:
        return jsonify(error=str(e)),400
