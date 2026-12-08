"""Explicitly approved local recipes. Reuse rules, never train on or replay old PDF values."""
import json,secrets,re,hashlib
from openpyxl.utils.cell import get_column_letter,column_index_from_string
import engine,studio_store,pdf_transfer,ai_builder,flow

def table(c):
    c.execute('CREATE TABLE IF NOT EXISTS learned(id TEXT PRIMARY KEY,name TEXT,kind TEXT,updated TEXT,recipe TEXT)')

def save(name,recipe):
    if not isinstance(name,str) or not 1<=len(name.strip())<=100:raise ValueError('Informe um nome de até 100 caracteres.')
    raw=json.dumps(recipe,ensure_ascii=False,allow_nan=False)
    if len(raw.encode())>512000:raise ValueError('Procedimento acima do limite.')
    ident=secrets.token_hex(12)
    with studio_store.db() as c:
        table(c)
        if c.execute('SELECT count(*) FROM learned').fetchone()[0]>=100:raise ValueError('Limite de 100 procedimentos.')
        c.execute('INSERT INTO learned VALUES(?,?,?,?,?)',(ident,name.strip(),recipe['kind'],studio_store.now(),raw))
    return ident

def listing():
    with studio_store.db() as c:
        table(c)
        return [{'id':i,'name':n,'kind':k,'updated':u,'operations':len(json.loads(r).get('rules',json.loads(r).get('operations',[])))} for i,n,k,u,r in c.execute('SELECT * FROM learned ORDER BY updated DESC')]

def load(ident):
    with studio_store.db() as c:
        table(c);row=c.execute('SELECT name,recipe FROM learned WHERE id=?',(ident,)).fetchone()
    if not row:raise ValueError('Procedimento não encontrado.')
    return row[0],json.loads(row[1])

def delete(ident):
    with studio_store.db() as c:table(c);c.execute('DELETE FROM learned WHERE id=?',(ident,))

def clean_ops(plan):
    return [{k:v for k,v in op.items() if k not in ('workflow_node','batch_input_sha256')} for op in plan['operations']]

def graph(name,ops):
    g={'version':1,'name':name,'nodes':[{'id':'start','type':'trigger','label':'Início','x':60,'y':260,'config':{}},{'id':'learned','type':'operation','label':'Procedimento aprendido','x':350,'y':260,'config':{'operations':ops}},{'id':'review','type':'review','label':'Revisão','x':640,'y':260,'config':{}}],'edges':[{'from':'start','to':'learned','port':'out'},{'from':'learned','to':'review','port':'out'}]}
    flow.validate(g);return g

def from_approved(root,inventory,result):
    if not result.get('validation',{}).get('passed'):raise ValueError('Auditoria técnica obrigatória.')
    ops=clean_ops(result['plan'])
    if not 1<=len(ops)<=100:raise ValueError('Quantidade de operações inválida.')
    # Check that the approved input snapshots still match the current source.
    for f,digest in result['hashes'].items():
        if hashlib.sha256(engine.within(root,f).read_bytes()).hexdigest()!=digest:raise ValueError('Origem mudou após aprovação. Simule novamente.')
    if any(op['op']=='pdf_transfer' for op in ops):
        if any(op['op']!='pdf_transfer' for op in ops):raise ValueError('Aprenda a transferência PDF em um fluxo separado das demais operações.')
        return pdf_recipe(root,ops)
    # Keep only known validated operation fields, not graph prompts or credentials.
    ops=[ai_builder.clean_operation(op,True) for op in ops]
    used=set(result['hashes'])
    structure=[{'file':f['file'],'sheets':f['sheets']} for f in inventory if f['file'] in used and not f.get('error')]
    if not structure or len(structure)!=len(used):raise ValueError('Estrutura de origem indisponível.')
    return {'kind':'excel','operations':ops,'structure':structure}

def header(s,col):
    c=s.cell(1,col)
    if c.data_type!='s' or not isinstance(c.value,str) or not c.value.strip() or len(c.value)>250 or c.coordinate in s.merged_cells:
        raise ValueError('Aprendizagem PDF exige cabeçalho textual não mesclado na linha 1: '+s.title+'!'+c.coordinate)
    return c.value

def pdf_recipe(root,ops):
    docs={};books={};roles={};rules=[];targets={};destinations=set()
    try:
        for op in ops:
            pdf_transfer.validate(op)
            key=(op['pdf'],op['backend'])
            if key not in docs:
                docs[key]=pdf_transfer.analyze(root,*key)
                roles[key]='Documento '+str(len(roles)+1)
            doc=docs[key]
            if doc['sha256']!=op['sha256']:raise ValueError('PDF mudou após aprovação.')
            selection=op['selection']
            candidates=[f for f in doc['fields'] if all(f[k]==selection[k] for k in ('page','line','value'))]
            if len(candidates)!=1:raise ValueError('Aprendizagem exige campo local reconhecido por rótulo, não trecho livre ou campo exclusivo da IA.')
            field=candidates[0]['field']
            if sum(f['field']==field for f in doc['fields'])!=1:raise ValueError('Campo ambíguo no PDF de exemplo: '+field)
            a,b,c,d=engine.bounds(op['cell'])
            if b<2 or a!=c or b!=d:raise ValueError('Destino deve estar abaixo do cabeçalho.')
            target=(op['file'],op['sheet'])
            if target in targets and targets[target]!=b:raise ValueError('Aprenda uma linha de registro por aba de destino.')
            targets[target]=b
            if (target,a) in destinations:raise ValueError('Coluna de destino repetida.')
            destinations.add((target,a))
            if op['file'] not in books:books[op['file']]=engine.load(engine.within(root,op['file']))
            s=engine.sheet(books[op['file']],op['sheet'])
            semantic=pdf_transfer.mapping_check(s,s.cell(b,a),{'field':field},selection['type'])
            if semantic['errors']:raise ValueError('Aprendizagem bloqueada: '+ ' '.join(semantic['errors']))
            rules.append({'role':roles[key],'field':field,'type':selection['type'],'file':op['file'],'sheet':op['sheet'],'column':get_column_letter(a),'header':header(s,a)})
        if len({r['file'] for r in rules})>2:raise ValueError('Use até dois arquivos Excel.')
        return {'kind':'pdf','rules':rules,'roles':[{'id':role,'backend':key[1]} for key,role in roles.items()],'targets':[{'file':f,'sheet':s,'id':str(i),'example_row':row} for i,((f,s),row) in enumerate(targets.items())]}
    finally:
        for w in books.values():w.close()

def describe(ident):
    name,r=load(ident)
    if r['kind']=='pdf':return {'name':name,**r}
    return {'name':name,'kind':'excel','structure':r['structure'],'operations':len(r['operations'])}

def prepare(ident,root,inventory,bindings=None,rows=None):
    name,r=load(ident)
    valid={i['file']:i for i in inventory if not i.get('error')}
    if r['kind']=='excel':
        for f in r['structure']:
            item=valid.get(f['file'])
            if not item or item['sheets']!=f['sheets']:raise ValueError('Estrutura diferente do exemplo aprovado: '+f['file']+'. Adapte o fluxo manualmente.')
        return {'graph':graph(name,r['operations']),'count':len(r['operations']),'preview':[],'note':'Mesmos nomes, abas e dimensões. Cabeçalhos e significado dos dados não são verificados; revise a simulação e os valores fixos.'}
    if not isinstance(bindings,dict) or set(bindings)!={x['id'] for x in r['roles']} or any(not isinstance(v,str) for v in bindings.values()) or len(set(bindings.values()))!=len(bindings):raise ValueError('Escolha um PDF distinto por papel.')
    if not isinstance(rows,dict) or set(rows)!={x['id'] for x in r['targets']} or any(type(v) is not int or not 2<=v<=1048576 for v in rows.values()):raise ValueError('Informe uma linha de destino válida por aba.')
    docs={};books={};ops=[];preview=[]
    try:
        for role in r['roles']:
            docs[role['id']]=pdf_transfer.analyze(root,bindings[role['id']],role['backend'])
        target_rows={(t['file'],t['sheet']):rows[t['id']] for t in r['targets']}
        for rule in r['rules']:
            doc=docs[rule['role']]
            candidates=[f for f in doc['fields'] if f['field']==rule['field']]
            if len(candidates)!=1:raise ValueError(rule['role']+' / '+rule['field']+': campo ausente ou repetido. Corrija pelo PDF → Excel.')
            f=candidates[0]
            selection={k:f[k] for k in ('page','line','value')}|{'type':rule['type']}
            pdf_transfer.value_from(doc,selection)
            rel,tab=rule['file'],rule['sheet']
            if rel not in valid:raise ValueError('Planilha não inventariada: '+rel)
            if rel not in books:books[rel]=engine.load(engine.within(root,rel))
            s=engine.sheet(books[rel],tab);col=column_index_from_string(rule['column'])
            if header(s,col)!=rule['header']:raise ValueError('Cabeçalho mudou: '+rel+' / '+tab+' / '+rule['column'])
            addr=rule['column']+str(target_rows[(rel,tab)])
            cell=s[addr]
            if cell.value is not None or addr in s.merged_cells:raise ValueError('Destino ocupado ou mesclado: '+rel+' / '+tab+'!'+addr)
            backend=next(x['backend'] for x in r['roles'] if x['id']==rule['role'])
            op={'op':'pdf_transfer','file':rel,'sheet':tab,'cell':addr,'pdf':doc['file'],'sha256':doc['sha256'],'backend':backend,'selection':selection,'expected_header':rule['header']}
            ops.append(op);preview.append({'field':rule['field'],'value':f['value'],'pdf':doc['file'],'page':f['page'],'line':f['line'],'evidence':f['evidence'],'file':rel,'sheet':tab,'cell':addr})
        return {'graph':graph(name,ops),'count':len(ops),'preview':preview,'note':'Valores novos extraídos; confira os documentos e possíveis lançamentos duplicados. Nenhum original foi alterado.'}
    finally:
        for w in books.values():w.close()
