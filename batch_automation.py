"""Bounded batch planner: explicit selections, approved recipes and immutable input snapshots."""
import hashlib, math
from pathlib import PurePosixPath
from openpyxl.utils.cell import column_index_from_string
import engine, flow, ai_builder, process_learning, pdf_transfer, auditor

SAFE={'set','formula','fill_formula','sum','format','clean'}

def digest(root,rel):
    return hashlib.sha256(engine.within(root,rel).read_bytes()).hexdigest()

def inventory_map(items):
    return {i['file']:i for i in items if not i.get('error') and i.get('sheets')}

def targets(items,spec):
    valid=inventory_map(items)
    if not isinstance(spec,list) or not 1<=len(spec)<=100:raise ValueError('Selecione de 1 a 100 arquivos/abas.')
    result=[]
    for t in spec:
        if not isinstance(t,dict) or set(t)!={'file','sheet'} or not all(isinstance(v,str) for v in t.values()):raise ValueError('Destino inválido.')
        f,s=t['file'],t['sheet']
        if f not in valid or s not in [a['name'] for a in valid[f]['sheets']]:raise ValueError('Arquivo/aba não inventariado.')
        if (f,s) in result:raise ValueError('Destino repetido.')
        result.append((f,s))
    return result

def direct_rule(rule):
    if not isinstance(rule,dict) or rule.get('op') not in SAFE|{'replace'}:raise ValueError('Regra de lote inválida.')
    if rule['op']=='replace':
        if set(rule)!={'op','range','find','replacement'} or any(not isinstance(rule[k],str) for k in ('find','replacement')) or not 1<=len(rule['find'])<=500 or len(rule['replacement'])>500:raise ValueError('Informe texto de busca e substituição.')
        engine.bounds(rule['range']);return dict(rule)
    # Validate exactly the same operation contract as the existing builder.
    rule=ai_builder.clean_operation(rule,False)
    if rule['op']=='set' and type(rule['value']) is float and not math.isfinite(rule['value']):raise ValueError('Número não finito.')
    if 'cell' in rule:
        a,b,c,d=engine.bounds(rule['cell'])
        if (a,b)!=(c,d):raise ValueError('Selecione uma célula única.')
    if 'range' in rule:engine.bounds(rule['range'])
    return rule

def direct(root,items,spec):
    selected=targets(items,spec.get('targets'));rules=spec.get('rules')
    if not isinstance(rules,list) or not 1<=len(rules)<=10:raise ValueError('Use de 1 a 10 regras.')
    rules=[direct_rule(x) for x in rules]
    if any(x['op']=='replace' for x in rules) and len(rules)!=1:raise ValueError('Substituição de texto deve ser uma regra isolada para evitar conflitos entre etapas.')
    ops=[];notes=[];hashes={}
    for rel,tab in selected:
        if rel not in hashes:hashes[rel]=digest(root,rel)
        for rule in rules:
            if rule['op']!='replace':
                ops.append({**rule,'file':rel,'sheet':tab,'batch_input_sha256':hashes[rel]})
            else:
                w=engine.load(engine.within(root,rel))
                try:
                    s=engine.sheet(w,tab);n=0
                    for c in engine.cells(s,rule['range']):
                        if c.data_type=='s' and isinstance(c.value,str) and rule['find'] in c.value:
                            value=c.value.replace(rule['find'],rule['replacement'])
                            if value!=c.value:
                                n+=1;ops.append({'op':'set','file':rel,'sheet':tab,'cell':c.coordinate,'value':value,'batch_input_sha256':hashes[rel]})
                        if len(ops)>100:raise ValueError('Mais de 100 operações; divida o lote.')
                    if not n:notes.append(rel+'/'+tab+': nenhum texto correspondente.')
                finally:w.close()
    return ops,notes,[]

def excel_recipe(root,items,spec,recipe):
    structure=recipe['structure'];oldops=recipe['operations']
    if len(structure)!=1 or any(op['op'] not in SAFE or op['file']!=structure[0]['file'] for op in oldops):
        raise ValueError('Lote Excel aprendido exige uma receita de um único arquivo, com operações locais de valor, fórmula, soma, formatação ou limpeza.')
    valid=inventory_map(items);files=spec.get('files')
    if not isinstance(files,list) or not 1<=len(files)<=100 or any(not isinstance(f,str) for f in files) or len(set(files))!=len(files):raise ValueError('Selecione os arquivos Excel.')
    ops=[]
    for file in files:
        if file not in valid or valid[file]['sheets']!=structure[0]['sheets']:raise ValueError('Estrutura diferente do modelo aprovado: '+file)
        sha=digest(root,file)
        for op in oldops:ops.append({**op,'file':file,'batch_input_sha256':sha})
    return ops,['Receita Excel repete endereços, valores fixos e fórmulas do exemplo. Confira se o conteúdo possui o mesmo significado.'],[]

def pdf_groups(recipe,files,prefixes):
    roles=[r['id'] for r in recipe['roles']]
    if len(roles)==1:return [(f,{roles[0]:f}) for f in files]
    if not isinstance(prefixes,dict) or set(prefixes)!=set(roles) or any(not isinstance(x,str) or not 1<=len(x.strip())<=80 for x in prefixes.values()):raise ValueError('Informe um prefixo distinto para cada papel do PDF.')
    if len(set(x.casefold() for x in prefixes.values()))!=len(roles):raise ValueError('Prefixos repetidos.')
    groups={}
    for file in files:
        stem=PurePosixPath(file).stem
        matches=[role for role in roles if stem.casefold().startswith(prefixes[role].casefold())]
        if len(matches)!=1:raise ValueError('Prefixo ausente ou ambíguo: '+file)
        role=matches[0];key=stem[len(prefixes[role]):].casefold()
        if not key:raise ValueError('Nome sem identificador após prefixo: '+file)
        group=groups.setdefault(key,{})
        if role in group:raise ValueError('Documento repetido para o grupo '+key+' / '+role)
        group[role]=file
    for key,group in groups.items():
        if set(group)!=set(roles):raise ValueError('Grupo incompleto: '+key+'. Selecione todos os documentos correspondentes.')
    return sorted(groups.items())

def pdf_recipe(root,items,spec,recipe,ident):
    files=spec.get('files')
    available={f['file'] for f in pdf_transfer.inventory(root)}
    if not isinstance(files,list) or not 1<=len(files)<=100 or any(not isinstance(f,str) or f not in available for f in files) or len(set(files))!=len(files):raise ValueError('Selecione PDFs distintos da pasta.')
    groups=pdf_groups(recipe,sorted(files),spec.get('prefixes'))
    if len(groups)*len(recipe['rules'])>100:raise ValueError('O lote ultrapassa 100 operações; selecione menos documentos.')
    if sum(pdf_transfer.locate(root,f).stat().st_size for f in files)>80*1024*1024:raise ValueError('PDFs do lote excedem 80 MB.')
    books={};starts={};hashes={};keys={};seen_hashes=set();seen_keys={};ops=[];records=[];notes=[]
    try:
        for target in recipe['targets']:
            rel,tab=target['file'],target['sheet']
            if rel not in inventory_map(items):raise ValueError('Inclua a planilha de destino do procedimento: '+rel)
            if rel not in books:
                hashes[rel]=digest(root,rel);books[rel]=engine.load(engine.within(root,rel))
            sheet=engine.sheet(books[rel],tab)
            last=max((c.row for c in sheet._cells.values() if c.value is not None),default=1)
            starts[target['id']]=max(2,last+1)
            # Conservative business-key check: prefer note, then process, then empenho.
            rules=[x for x in recipe['rules'] if x['file']==rel and x['sheet']==tab]
            keyrule=next((x for field in ('nota','processo','empenho') for x in rules if x['field']==field),None)
            if keyrule:
                k=column_index_from_string(keyrule['column']);key=(rel,tab,keyrule['column'])
                keys[key]=keyrule
                seen_keys[key]={str(c.value).strip().casefold() for c in sheet._cells.values() if c.column==k and c.row>1 and c.value is not None}
            else:notes.append(rel+'/'+tab+': sem identificador aprendido; duplicidade de negócio não verificada.')
        for index,(key,bindings) in enumerate(groups):
            rows={tid:start+index for tid,start in starts.items()}
            if any(v>1048576 for v in rows.values()):raise ValueError('Lote ultrapassa o limite de linhas Excel.')
            prepared=process_learning.prepare(ident,root,items,bindings,rows)
            groupops=prepared['graph']['nodes'][1]['config']['operations']
            group_hashes={op['pdf']:op['sha256'] for op in groupops}
            if len(set(group_hashes.values()))!=len(group_hashes) or set(group_hashes.values())&seen_hashes:raise ValueError('PDF de conteúdo duplicado no grupo '+key)
            seen_hashes.update(group_hashes.values())
            # Check common invoice identifiers when the learned rules contain them.
            notes_in_group={x['value'].strip().casefold() for x in prepared['preview'] if x['field']=='nota'}
            if len(notes_in_group)>1:raise ValueError('Número de nota divergente entre PDFs do grupo '+key)
            for op,entry in zip(groupops,prepared['preview']):
                rel,tab=op['file'],op['sheet']
                col=op['cell'].rstrip('0123456789');k=(rel,tab,col)
                if k in keys:
                    val=str(entry['value']).strip().casefold()
                    if val in seen_keys[k]:raise ValueError('Possível registro duplicado: '+rel+'/'+tab+' / '+val)
                    seen_keys[k].add(val)
                op['batch_input_sha256']=hashes[rel]
                ops.append(op)
            records.append({'group':key,'documents':list(bindings.values()),'rows':rows,'operations':len(groupops)})
        notes.append('Linhas anexadas após a última célula preenchida de cada aba. Chaves aprendidas são comparadas como texto exato; não há deduplicação universal.')
        return ops,notes,records
    finally:
        for w in books.values():w.close()

def prepare(root,items,spec):
    if not isinstance(spec,dict):raise ValueError('Configuração inválida.')
    mode=spec.get('mode')
    if mode=='direct':ops,notes,records=direct(root,items,spec);name='Atualização Excel em lote'
    elif mode in ('excel','pdf'):
        name,recipe=process_learning.load(spec.get('procedure'))
        if recipe['kind']!=mode:raise ValueError('Procedimento incompatível com o lote.')
        if mode=='excel':ops,notes,records=excel_recipe(root,items,spec,recipe)
        else:ops,notes,records=pdf_recipe(root,items,spec,recipe,spec['procedure'])
        name='Lote: '+name
    else:raise ValueError('Escolha um modo de automação.')
    if not 1<=len(ops)<=100:raise ValueError('Nenhuma operação ou limite de 100 excedido.')
    g=process_learning.graph(name[:100],ops)
    result=engine.simulate(root,items,flow.compile_graph(g,items))
    audit=auditor.verify(root,result)
    if not audit['passed']:raise ValueError('Prévia bloqueada: '+ '; '.join(audit['errors'][:3]))
    if not result['log']:raise ValueError('Nenhuma célula seria modificada.')
    first={};changed_original=set()
    for x in result['log']:
        key=(x['file'],x['sheet'],x['cell']);first.setdefault(key,x['before']['value'])
        if first[key] is not None and x['op'] not in ('format','clean') and x['before']['value']!=x['after']['value']:changed_original.add(key)
    if changed_original and spec.get('allow_overwrite') is not True:
        sample=', '.join(f+'/'+s+'!'+c for f,s,c in sorted(changed_original)[:5])
        raise ValueError(f'{len(changed_original)} célula(s) já continham dados e seriam substituídas: {sample}. Confira o endereço das regras. Se realmente deseja atualizar dados existentes, autorize essa opção explicitamente.')
    changes=[{'file':x['file'],'sheet':x['sheet'],'cell':x['cell'],'before':x['before']['value'],'after':x['after']['value'],'op':x['op'],'computed':x.get('computed_value'),'original_overwrite':(x['file'],x['sheet'],x['cell']) in changed_original} for x in result['log'][:200]]
    return {'graph':g,'operations':len(ops),'files':len(result['outputs']),'changes':len(result['log']),'overwrites':audit['overwrites'],'original_overwrites':len(changed_original),'pending':audit['pending'],'preview':changes,'records':records,'notes':notes+audit['warnings'],'documents':len({o['pdf'] for o in ops if o['op']=='pdf_transfer'})}
