"""Readable export report; no active content or external resources."""
import json
from html import escape
from datetime import datetime, timezone

def package(z,result):
    tech=result.get('validation') or {}
    opinion=result.get('ai_audit')
    status=result.get('ai_status','done' if opinion else 'idle')
    names={'done':'Concluída','idle':'Não solicitada','error':'Falhou','running':'Em andamento'}
    lines=['AUTOMATION STUDIO | RELATÓRIO DE EXECUÇÃO',
           'Gerado: '+datetime.now(timezone.utc).isoformat(),
           'Arquivos de saída: '+str(len(result['outputs'])),
           'Operações: '+str(len(result['plan']['operations'])),
           'Alterações: '+str(len(result['log'])),
           'Auditoria técnica: '+('Sem divergências detectadas' if tech.get('passed') is True else 'Divergências' if tech.get('passed') is False else 'Não executada'),
           'Células conferidas: '+str(tech.get('checked',0)),
           'Reconciliações independentes: '+str(tech.get('recomputed',0)),
           'Fórmulas pendentes: '+str(tech.get('pending',0)),
           'Substituições: '+str(tech.get('overwrites',0))]
    lines.extend('ERRO: '+str(x) for x in tech.get('errors',[]))
    lines.extend('AVISO: '+str(x) for x in tech.get('warnings',[]))
    if result.get('cleaning'):
        lines+=['','QUALIDADE E LIMPEZA DE DADOS']
        for q in result['cleaning']:
            lines.append(f"{q['file']} / {q['sheet']}!{q['range']} | {q['rule']} | {q['scanned']} células | {json.dumps(q['counts'],ensure_ascii=False)}")
            for item in q['sample']:
                if item['status']!='change':lines.append(f"  {item['cell']}: {item['status']} (preservado)")
            lines.append('Amostra limitada a 100 ocorrências por operação; contagens abrangem todo o intervalo.')
    if result.get('joins'):
        lines+=['','RELACIONAMENTOS / SMART JOIN']
        for q in result['joins']:
            lines.append(q['file']+' / '+q['sheet']+' | '+json.dumps(q,ensure_ascii=False))
    if result.get('dashboards'):
        lines+=['','DASHBOARD / INDICADORES']
        for q in result['dashboards']:
            lines.append(q['file']+' / '+q['sheet']+' | '+json.dumps(q,ensure_ascii=False))
    lines+=['','AUDITORIA DE IA: '+names.get(status,'Desconhecida')]
    if opinion and status=='done':
        lines+=['Parecer consultivo; amostra de '+str(opinion.get('sample_size',0))+' alterações.',str(opinion.get('summary',''))]
        lines.extend(str(x.get('severity',''))+': '+str(x.get('message','')) for x in opinion.get('findings',[]))
    elif status=='error': lines.append('A consulta falhou. Nenhum parecer válido foi incluído.')
    elif status=='idle': lines.append('O auditor de IA é opcional; não foi solicitado.')
    lines+=['','ARQUIVOS EXPORTADOS']+['planilhas/'+x for x in sorted(result['outputs'])]
    if result['plan'].get('workflow'): 
        z.writestr('automacao.json',json.dumps(result['plan']['workflow'],ensure_ascii=False,indent=2,default=str))
        lines.append('automacao.json — fluxo reutilizável no Studio')
    z.writestr('plano-executado.json',json.dumps(result['plan'],ensure_ascii=False,indent=2,default=str))
    lines+=['','ALTERAÇÕES DETALHADAS']
    for c in result['log']:
        lines.append(f"{c['file']} / {c['sheet']}!{c['cell']} | {c['op']} | {c['before'].get('value')} → {c['after'].get('value')} | calculado: {c.get('computed_value','—')} | origem: {c.get('source')}")
    full='\n'.join(lines)
    z.writestr('auditoria.txt',full.encode('utf-8-sig'))
    z.writestr('LEIA-ME.txt','Abra relatorio-auditoria.html ou auditoria.txt para consultar a auditoria. automacao.json é o fluxo importável quando disponível. Os arquivos XLSX estão em planilhas/. O parecer IA é incluído quando concluído.\n'.encode('utf-8-sig'))
    z.writestr('relatorio-auditoria.html','<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Relatório de auditoria</title><style>body{font:15px/1.55 Arial,sans-serif;max-width:1100px;margin:36px auto;padding:0 20px;color:#20382c}h1{border-bottom:2px solid #254d38;padding-bottom:15px}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f2f5f2;padding:22px;border:1px solid #dce3dc;font:14px/1.65 Arial,sans-serif}</style><h1>Automation Studio — Auditoria</h1><pre>'+escape(full)+'</pre></html>')
