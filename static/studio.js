'use strict';
const $=id=>document.getElementById(id);
const defs={
 trigger:['Início','Leitura da pasta','↳',{}],
 operation:['Operações Excel','Uma ou mais operações','▦',{operations:[]}],
 batch:['Lote de arquivos','Repete por arquivo e aba','▤',{pattern:'*.xlsx',sheet:'*',operation:{op:'format',range:'A1:C1',bold:true,fill:'173D31',font_color:'FFFFFF'}}],
 condition:['Condição','Escolhe um ramo','◇',{mode:'file_exists',pattern:'*.xlsx',sheet:'*',threshold:1}],
 merge:['Junção','Reúne ramos ativos','⊕',{}],
 ai:['Agente de IA','Ollama local','✦',{model:'',prompt:''}],
 review:['Revisão','Aprovação e exportação','✓',{}]
};
let token='',graph,selected=null,pending=null,drag=null,view=[0,0,1100,680],runId=null,running=false,result=null,states={},inventory=[],scanning=false;
let executionState=null;
let refreshCopilot=()=>{},onFlowReset=()=>{},lastToast='',lastToastAt=0;
const clone=x=>JSON.parse(JSON.stringify(x));
const el=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
const svg=(tag,attrs={},text)=>{const e=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,v);if(text!==undefined)e.textContent=text;return e;};
const id=()=>crypto.randomUUID();
const make=(type,x,y)=>({id:id(),type,x,y,label:defs[type][0],config:clone(defs[type][3])});
const get=k=>graph.nodes.find(n=>n.id===k);
const name=k=>get(k)?.label||k;
const ports=n=>n.type==='condition'?['yes','no']:n.type==='review'?[]:['out'];
const portLabel=p=>({out:'Principal',yes:'Sim',no:'Não'}[p]);
function message(t,bad=false){$('phase').textContent=t;$('phase').classList.toggle('error',bad);if(bad||/^(Inventário concluído|Importação concluída|Pacote completo exportado|Fluxo IA carregado)/.test(t))notify(t,bad);}
function notify(t,bad){const stack=$('toastStack'),now=Date.now();if(!stack||(t===lastToast&&now-lastToastAt<2500))return;lastToast=t;lastToastAt=now;const item=el('div',undefined,'studioToast '+(bad?'toastError':'toastSuccess'));item.append(el('strong',bad?'Atenção':'Concluído'),el('span',t));const close=el('button','×');close.setAttribute('aria-label','Dispensar aviso');close.onclick=()=>item.remove();item.append(close);stack.append(item);while(stack.children.length>3)stack.firstElementChild.remove();setTimeout(()=>item.remove(),5500);}
function initial(template=false){const a=make('trigger',65,260),b=make(template?'batch':'operation',350,260),c=make('review',655,260);return {version:1,name:template?'Padronização de cabeçalhos':'Novo fluxo',nodes:[a,b,c],edges:[{from:a.id,to:b.id,port:'out'},{from:b.id,to:c.id,port:'out'}]};}
function invalidate(){$('learnSave').disabled=true;executionState=null;result=null;runId=null;states={};$('showReview').disabled=true;$('approve').checked=false;$('export').disabled=true;}
function changed(){invalidate();draw();inspector();connections();}
function reset(g){if(typeof window.guideShowEditor==='function')window.guideShowEditor();graph=g;onFlowReset();selected=null;pending=null;view=[0,0,1100,680];$('title').value=g.name||'Fluxo';changed();message('Fluxo pronto para configurar.');$('logs').textContent='Nenhuma execução nesta sessão.';}
function sync(){for(const k of ['batchOpen','learningOpen','scannerOpen','searchableOpen','ocrOpen','scheduleOpen','pdfOpen','dashboardTemplate','dashboardOpen','joinTemplate','joinOpen','cleanTemplate','qualityOpen','reconcileTemplate','discoveryOpen','libraryOpen','uploadFiles','uploadFolder','consolidateTemplate','aiOpen','new','import','save','run','scan','template','title','path','connect','source','target','port'])$(k).disabled=running||scanning||(['run','scan','discoveryOpen','qualityOpen','joinOpen','dashboardOpen','pdfOpen'].includes(k)&&!token);$('stop').disabled=!running;for(const b of document.querySelectorAll('#palette button,#config input,#config textarea,#config select,#config button,#edgeList button'))b.disabled=running||scanning;$('showReview').disabled=!result;$('export').disabled=!result||!$('approve').checked||running||result?.validation?.passed===false||result?.ai_status==='running';refreshCopilot();}
async function api(action,data={},blob=false){const r=await fetch('/api/studio',{method:'POST',headers:{'Content-Type':'application/json','X-Local-Token':token},body:JSON.stringify({action,...data})});if(!r.ok){let m='HTTP '+r.status;try{m=(await r.json()).error||m}catch{}throw Error(m);}return blob?r.blob():r.json();}
function add(type){if(running||scanning)return;if(graph.nodes.length>=40)return message('Limite de 40 nós.',true);if(['trigger','review'].includes(type)&&graph.nodes.some(n=>n.type===type))return message('Já existe este nó obrigatório.',true);const n=make(type,view[0]+view[2]/2-95,view[1]+view[3]/2-40);n.x=Math.max(-4500,Math.min(4500,n.x));n.y=Math.max(-4500,Math.min(4500,n.y));graph.nodes.push(n);selected=n.id;changed();}
for(const [type,d] of Object.entries(defs)){const b=el('button',undefined,'tile type-'+type);b.append(el('span',d[2]));const text=el('span',d[0]);text.append(el('small',d[1]));b.append(text);b.onclick=()=>add(type);$('palette').append(b);}
function point(e){const p=$('canvas').createSVGPoint();p.x=e.clientX;p.y=e.clientY;return p.matrixTransform($('canvas').getScreenCTM().inverse());}
function pos(n,p){return [n.x+190,n.y+(n.type==='condition'?(p==='yes'?30:65):45)];}
function draw(){
 $('canvas').setAttribute('viewBox',view.join(' '));$('count').textContent=graph.nodes.length+' nós · '+graph.edges.length+' conexões';
 const w=$('wires'),layer=$('nodes');w.replaceChildren();layer.replaceChildren();
 for(const e of graph.edges){const a=get(e.from),b=get(e.to);if(!a||!b)continue;const [x,y]=pos(a,e.port),tx=b.x,ty=b.y+45,k=Math.max(45,Math.abs(tx-x)*.45);w.append(svg('path',{d:'M '+x+' '+y+' C '+(x+k)+' '+y+' '+(tx-k)+' '+ty+' '+tx+' '+ty,class:'wire'}));}
 for(const n of graph.nodes){const g=svg('g',{transform:'translate('+n.x+' '+n.y+')',class:'type-'+n.type});const st=states[n.id]?.status||'';const rect=svg('rect',{width:190,height:90,rx:10,class:'nodebox '+(n.id===selected?'selected ':'')+st});
 rect.addEventListener('pointerdown',e=>{if(running||scanning||e.button!==0)return;e.preventDefault();const p=point(e);selected=n.id;pending=null;drag={id:n.id,dx:p.x-n.x,dy:p.y-n.y,startX:n.x,startY:n.y};$('canvas').setPointerCapture(e.pointerId);draw();inspector();connections();});
 g.append(rect,svg('rect',{x:13,y:15,width:29,height:29,rx:7,class:'nodeGlyphBg','pointer-events':'none'}),svg('text',{x:27.5,y:35,'text-anchor':'middle',class:'nodeGlyph','font-size':17,'pointer-events':'none'},defs[n.type][2]),svg('text',{x:49,y:27,class:'nodetext'},String(n.label||defs[n.type][0]).slice(0,17)),svg('text',{x:49,y:43,class:'nodesub'},defs[n.type][0]),svg('text',{x:14,y:74,class:'nodesub'},st?({done:'Planejado',running:'Processando',error:'Falhou',skipped:'Ignorado'}[st]||st):'Configurar etapa'));
 if(n.type!=='trigger'){const c=svg('circle',{cx:0,cy:45,r:6,class:'nodeport'});c.addEventListener('pointerdown',e=>{e.stopPropagation();if(pending){connect(pending.id,n.id,pending.port);pending=null;draw();}});g.append(c);}
 for(const p of ports(n)){const y=n.type==='condition'?(p==='yes'?30:65):45;const c=svg('circle',{cx:190,cy:y,r:6,class:'nodeport '+(pending?.id===n.id&&pending.port===p?'pending':'')});c.addEventListener('pointerdown',e=>{e.stopPropagation();if(running||scanning)return;pending={id:n.id,port:p};$('hint').textContent='Selecione a entrada do nó de destino.';draw();});g.append(c);if(n.type==='condition')g.append(svg('text',{x:179,y:y-8,class:'porttext','text-anchor':'end'},portLabel(p)));}
 layer.append(g);}
}
$('canvas').addEventListener('pointermove',e=>{if(!drag)return;const p=point(e),n=get(drag.id);n.x=Math.max(-4500,Math.min(4500,p.x-drag.dx));n.y=Math.max(-4500,Math.min(4500,p.y-drag.dy));draw();});
function release(){if(!drag)return;drag=null;draw();refreshCopilot();}
$('canvas').addEventListener('pointerup',release);$('canvas').addEventListener('pointercancel',release);
function connect(a,b,p){if(running||scanning)return;if(!get(a)||!get(b)||a===b||!ports(get(a)).includes(p)||get(b).type==='trigger'||graph.edges.some(e=>e.from===a&&e.to===b&&e.port===p))return message('Conexão inválida ou duplicada.',true);if(graph.edges.length>=160)return message('Limite de conexões.',true);graph.edges.push({from:a,to:b,port:p});pending=null;$('hint').textContent='Arraste os nós ou clique nas portas para conectar.';changed();}
function options(select,items,prev){select.replaceChildren(...items.map(([v,t])=>{const o=el('option',t);o.value=v;return o;}));if(items.some(x=>x[0]===prev))select.value=prev;}
function connections(){const a=$('source').value,b=$('target').value,p=$('port').value;options($('source'),graph.nodes.filter(n=>n.type!=='review').map(n=>[n.id,n.label]),a);options($('target'),graph.nodes.filter(n=>n.type!=='trigger').map(n=>[n.id,n.label]),b);options($('port'),get($('source').value)?ports(get($('source').value)).map(v=>[v,portLabel(v)]):[],p);$('edgeList').replaceChildren(...graph.edges.map((e,i)=>{const row=el('div',undefined,'edge');row.append(el('span',name(e.from)+' → '+name(e.to)+' · '+portLabel(e.port)));const btn=el('button','×');btn.title='Remover conexão';btn.onclick=()=>{graph.edges.splice(i,1);changed();};row.append(btn);return row;}));sync();}
$('source').onchange=()=>options($('port'),ports(get($('source').value)).map(v=>[v,portLabel(v)]));$('connect').onclick=()=>connect($('source').value,$('target').value,$('port').value);
function field(parent,label,value,fn,kind='input',opts=[]){const l=el('label',label),i=el(kind);if(kind==='select')options(i,opts,value);else i.value=value??'';l.append(i);parent.append(l);i.addEventListener('change',()=>{try{fn(kind==='select'||kind==='input'?i.value:i.value);invalidate();draw();connections();message('Configuração atualizada.');}catch(e){i.value=value??'';message(e.message,true);}});return i;}
function jsonField(parent,label,value,fn){field(parent,label,JSON.stringify(value,null,2),v=>fn(JSON.parse(v)),'textarea');}
function inspector(){const c=$('config'),n=get(selected);c.replaceChildren();$('inspectorTitle').textContent=n?n.label:'Selecione um nó';$('inspectorDesc').textContent=n?defs[n.type][1]:'As configurações aparecem aqui.';if(!n)return sync();const cfg=n.config;field(c,'Nome do nó',n.label,v=>{n.label=v.trim().slice(0,60)||defs[n.type][0];$('inspectorTitle').textContent=n.label;});
 if(n.type==='operation'){
  const choices=[['set','Preencher célula'],['formula','Fórmula'],['fill_formula','Preencher fórmulas'],['copy','Copiar intervalo'],['format','Formatar intervalo'],['sum','Somar intervalo'],['clean','Limpeza de dados']];
  const kind=field(c,'Adicionar operação','set',()=>{},'select',choices);const b=el('button','+ Adicionar operação','wide');b.onclick=()=>{const file=inventory.find(f=>!f.error&&f.sheets?.length),base={op:kind.value,file:file?.file||'',sheet:file?.sheets[0]?.name||''};const variants={set:{cell:'A1',value:''},formula:{cell:'B1',formula:'=SUM(A1:A10)'},fill_formula:{range:'B2:B10',formula:'=A2*2'},copy:{source_file:base.file,source_sheet:base.sheet,source_range:'A1:A10',cell:'B1'},format:{range:'A1:C1',bold:true,fill:'173D31'},sum:{cell:'B1',source_range:'A1:A10'},clean:{range:'B2:B10',rule:'trim'}};if(!Array.isArray(cfg.operations))cfg.operations=[];cfg.operations.push({...base,...variants[kind.value]});changed();};c.append(b);
  (Array.isArray(cfg.operations)?cfg.operations:[]).forEach((op,i)=>{const card=el('div',undefined,'sidehead');card.append(el('h2',(i+1)+'. '+(op.op||'Operação')));const fileOptions=[['','Selecione arquivo'],...inventory.filter(f=>!f.error).map(f=>[f.file,f.file])];if(op.file&&!fileOptions.some(x=>x[0]===op.file))fileOptions.push([op.file,op.file]);field(card,'Arquivo',op.file,v=>{op.file=v;op.sheet=inventory.find(f=>f.file===v)?.sheets[0]?.name||'';inspector();},'select',fileOptions);field(card,'Aba',op.sheet,v=>op.sheet=v);for(const key of Object.keys(op).filter(k=>!['op','file','sheet'].includes(k))){if(['value','bold','columns','include_total','chart','expected','paid','catalog','left','right','series','difference','selection'].includes(key))jsonField(card,key,op[key],v=>op[key]=v);else if(key==='rule'&&op.op==='clean')field(card,'Regra',op[key],v=>op[key]=v,'select',[['trim','Remover espaços'],['number_ptbr','Número pt-BR'],['date_dmy','Data DD/MM/AAAA'],['date_iso','Data ISO']]);else field(card,key,op[key],v=>op[key]=v);}const del=el('button','Remover operação','danger');del.onclick=()=>{cfg.operations.splice(i,1);changed();};card.append(del);c.append(card);});
  jsonField(c,'Operações JSON (modo avançado)',cfg.operations||[],v=>{if(!Array.isArray(v))throw Error('Esperada lista de operações.');cfg.operations=v;inspector();});
 }
 if(n.type==='batch'){field(c,'Filtro de arquivos (glob)',cfg.pattern,v=>cfg.pattern=v);field(c,'Filtro de abas (glob)',cfg.sheet,v=>cfg.sheet=v);jsonField(c,'Operação repetida (sem file/sheet)',cfg.operation,v=>cfg.operation=v);}
 if(n.type==='condition'){field(c,'Regra',cfg.mode,v=>cfg.mode=v,'select',[['file_exists','Arquivo existe'],['sheet_exists','Aba existe'],['min_files','Quantidade mínima']]);field(c,'Filtro de arquivo',cfg.pattern,v=>cfg.pattern=v);field(c,'Filtro de aba',cfg.sheet,v=>cfg.sheet=v);field(c,'Quantidade mínima',cfg.threshold,v=>{const num=Number(v);if(!Number.isInteger(num)||num<0||num>200)throw Error('Quantidade entre 0 e 200.');cfg.threshold=num;});}
 if(n.type==='ai'){field(c,'Modelo Ollama instalado',cfg.model,v=>cfg.model=v);field(c,'Instrução',cfg.prompt,v=>cfg.prompt=v,'textarea');c.append(el('p','O agente recebe a instrução e metadados da pasta. Não recebe valores de células automaticamente. Modelos cloud não são aceitos.'));}
 if(n.type==='trigger')c.append(el('p','Inventaria a pasta indicada antes de cada execução.'));
 if(n.type==='merge')c.append(el('p','Aguarda os predecessores e reúne os ramos ativos. As operações seguem ordem topológica determinística.'));
 if(n.type==='review')c.append(el('p','A simulação só é exportada depois da sua aprovação.'));
 if(!['trigger','review'].includes(n.type)){const b=el('button','Excluir nó','danger wide');b.onclick=()=>{graph.nodes=graph.nodes.filter(x=>x.id!==n.id);graph.edges=graph.edges.filter(e=>e.from!==n.id&&e.to!==n.id);selected=null;changed();};c.append(b);}sync();
}
function zoom(f){const [x,y,w,h]=view;const nw=Math.max(260,Math.min(4000,w*f)),nh=nw*h/w;view=[x+(w-nw)/2,y+(h-nh)/2,nw,nh];draw();}
$('plus').onclick=()=>zoom(.8);$('minus').onclick=()=>zoom(1.25);$('left').onclick=()=>{view[0]-=view[2]*.2;draw();};$('right').onclick=()=>{view[0]+=view[2]*.2;draw();};$('up').onclick=()=>{view[1]-=view[3]*.2;draw();};$('down').onclick=()=>{view[1]+=view[3]*.2;draw();};$('fit').onclick=()=>{const xs=graph.nodes.map(n=>n.x),ys=graph.nodes.map(n=>n.y),x=Math.min(...xs)-50,y=Math.min(...ys)-50,w=Math.max(...xs)+240-x,h=Math.max(...ys)+140-y;view=[x,y,Math.max(w,400),Math.max(h,260)];draw();};
function saveBlob(blob,filename){const url=URL.createObjectURL(blob),a=el('a');a.href=url;a.download=filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
$('title').onchange=()=>{graph.name=$('title').value.trim().slice(0,100)||'Fluxo';invalidate();sync();};
$('save').onclick=()=>saveBlob(new Blob([JSON.stringify(graph,null,2)],{type:'application/json'}),'automation-flow.json');
$('new').onclick=()=>{if(confirm('Substituir o fluxo atual? Exporte o JSON para guardar suas alterações.'))reset(initial());};
$('template').onclick=()=>{if(confirm('Carregar modelo de formatação em lote?'))reset(initial(true));};
$('import').onclick=()=>$('upload').click();
$('upload').onchange=async()=>{try{const f=$('upload').files[0];if(!f)return;if(f.size>1024*1024)throw Error('Fluxo maior que 1 MB.');const g=JSON.parse(await f.text());if(g.version!==1||!Array.isArray(g.nodes)||g.nodes.length<2||g.nodes.length>40||!Array.isArray(g.edges)||g.edges.length>160)throw Error('Formato de fluxo inválido.');const ids=new Set();for(const n of g.nodes){if(!n||!Object.hasOwn(defs,n.type)||typeof n.id!=='string'||!(/^[A-Za-z0-9_-]{1,64}$/).test(n.id)||ids.has(n.id)||!Number.isFinite(n.x)||!Number.isFinite(n.y)||Math.abs(n.x)>4500||Math.abs(n.y)>4500||!n.config||typeof n.config!=='object'||Array.isArray(n.config))throw Error('Nó inválido.');ids.add(n.id);n.label=String(n.label||defs[n.type][0]).slice(0,60);}for(const e of g.edges){if(!e||!ids.has(e.from)||!ids.has(e.to)||!['out','yes','no'].includes(e.port))throw Error('Conexão inválida.');}reset(g);$('fit').click();}catch(e){message(e.message,true);}finally{$('upload').value='';}};
$('path').oninput=()=>{invalidate();inventory=[];$('inventory').replaceChildren();$('inventoryText').textContent='Inventarie a nova pasta.';sync();};
$('scan').onclick=async()=>{if(running||scanning)return;scanning=true;invalidate();sync();message('Inventariando arquivos...');try{const d=await api('scan',{path:$('path').value.trim()});inventory=d.files;$('inventoryText').textContent=inventory.length+' arquivo(s) identificado(s).';$('inventory').replaceChildren(...inventory.map(f=>el('div',f.file+' · '+(f.error||f.sheets.map(s=>s.name).join(', ')))));inspector();message('Inventário concluído.');}catch(e){inventory=[];$('inventory').replaceChildren();$('inventoryText').textContent='Pasta não conectada.';message(e.message,true);}finally{scanning=false;sync();}};
function logs(d){$('logs').replaceChildren(...graph.nodes.filter(n=>d.nodes[n.id]).map(n=>{const st=d.nodes[n.id],row=el('div',undefined,'logrow');row.append(el('strong',n.label),el('span',st.status,st.status==='error'?'error':''),el('span',st.message));return row;}));if(!Object.keys(d.nodes).length)$('logs').textContent='Inventariando pasta...';}
function describeState(s,computed){let v=s.value===null?'(vazio)':String(s.value);if(s.type==='f')v+=computed===undefined?' · cálculo pendente':' → '+String(computed);return v+' | '+(s.bold?'Negrito · ':'')+'Preenchimento: '+s.fill+' · Fonte: '+s.font_color+' · Formato: '+s.number_format;}
function renderDiff(){const q=$('filter').value.toLowerCase(),rows=(result?.changes||[]).filter(c=>[c.file,c.sheet,c.cell,name(c.workflow_node),c.op].join(' ').toLowerCase().includes(q)),t=el('table'),head=el('thead'),tr=el('tr');for(const h of ['Nó / operação','Arquivo / aba','Célula','Antes','Depois','Origem'])tr.append(el('th',h));head.append(tr);t.append(head);const body=el('tbody');for(const c of rows.slice(0,500)){const r=el('tr');[name(c.workflow_node)+' / '+c.op,c.file+' / '+c.sheet,c.cell,describeState(c.before),describeState(c.after,c.computed_value),c.source?.pdf?c.source.pdf+' / p. '+c.source.page+' / linha '+c.source.line+' · '+c.source.evidence:c.source?c.source.file+' / '+c.source.sheet+'!'+c.source.cell:'—'].forEach((v,i)=>r.append(el('td',v,i===3?'before':i===4?'after':'')));body.append(r);}t.append(body);$('diff').replaceChildren(t);if(rows.length>500)$('diff').append(el('p','Exibindo 500 de '+rows.length+' alterações filtradas. Todos os registros estão no plano/auditoria exportados. Use filtros para revisar.'));if(!rows.length)$('diff').append(el('p','Nenhuma alteração encontrada.'));}
function showReview(){if(!result)return;$('exportStatus').textContent='Inclui XLSX, fluxo JSON e relatórios de auditoria.';$('auditPanel').hidden=true;$('auditToggle').textContent='Auditoria técnica / IA';renderAudit();$('livePreview').hidden=true;$('diff').hidden=false;$('liveToggle').textContent='Visualizar planilhas';$('summary').textContent=result.files.length+' arquivo(s) modificado(s) · '+result.changes.length+' alteração(ões)';$('executedPlan').textContent=JSON.stringify(result.plan,null,2);$('executedPlan').hidden=true;$('filter').value='';renderDiff();if(!$('review').open)$('review').showModal();sync();}
$('showReview').onclick=showReview;$('closeReview').onclick=()=>$('review').close();$('viewPlan').onclick=()=>$('executedPlan').hidden=!$('executedPlan').hidden;$('filter').oninput=renderDiff;$('approve').onchange=sync;
$('run').onclick=async()=>{if(running||scanning)return;invalidate();running=true;sync();draw();message('Iniciando simulação...');try{const r=await api('run',{path:$('path').value.trim(),graph});runId=r.id;let d;do{d=await api('status',{id:runId});states=d.nodes;executionState=d;renderExecution();draw();logs(d);message(d.phase);if(d.status==='running')await new Promise(r=>setTimeout(r,800));}while(d.status==='running');if(d.status==='review'){result=d;message('Aguardando sua aprovação.');if(!$('executionDialog').open)showReview();}else{message(d.error||d.phase,d.status==='error');}}catch(e){message(e.message,true);if($('executionDialog').open)$('execPhase').textContent=e.message;}finally{running=false;sync();renderExecution();}};
$('stop').onclick=async()=>{if(!runId)return;try{await api('stop',{id:runId});message('Cancelamento solicitado.');}catch(e){message(e.message,true);}};
$('export').onclick=async()=>{if(!result||!$('approve').checked)return;try{$('export').disabled=true;if(result.ai_status==='running')throw Error('Aguarde a auditoria IA.');const withoutAI=result.ai_status==='error';if(withoutAI&&!confirm('A auditoria IA falhou. Baixar pacote com auditoria técnica, sem parecer IA?'))return;const b=await api('export',{id:runId,approved:true,without_ai:withoutAI},true);saveBlob(b,'automation-studio-'+runId.slice(0,8)+'.zip');$('learnSave').disabled=false;$('exportStatus').textContent='ZIP gerado: extraia e abra relatorio-auditoria.html ou automacao.json.';message('Pacote completo exportado.');}catch(e){message(e.message,true);alert(e.message);}finally{sync();}};
reset(initial());fetch('/api/session').then(r=>r.json()).then(d=>{token=d.token;sync();}).catch(e=>message(e.message,true));

let aiProposal=null,aiBusy=false;
const aiFields=['aiProvider','aiModel','aiKey','aiPrompt','aiSample','aiFile','aiSheet','aiConsent','copilotMode','aiDiscovery'];
function setAiBusy(busy){aiBusy=busy;for(const k of aiFields)$(k).disabled=busy;$('aiGenerate').disabled=busy;$('aiClose').disabled=busy;}
function showCopilotMode(){const enabled=$('copilotMode').checked;$('aiGenerate').textContent=enabled?'Aprimorar fluxo com IA':'Gerar fluxo com IA';$('copilotStatus').textContent=enabled?'Fluxo atual: '+(graph?.name||'Sem nome')+' · '+(graph?.nodes?.length||0)+' nós. A proposta não substitui o original até sua confirmação.':'Crie um novo fluxo ou ative a opção acima para editar o atual.';}
function aiNote(msg,error=false){$('aiStatus').textContent=msg;$('aiStatus').classList.toggle('error',error);}
function aiReset(){aiProposal=null;$('aiProposal').hidden=true;$('aiApply').disabled=true;}
function aiSheets(){const f=inventory.find(x=>x.file===$('aiFile').value);options($('aiSheet'),(f?.sheets||[]).map(s=>[s.name,s.name]));}
$('aiOpen').onclick=()=>{if(running||scanning)return;if(!inventory.length||!$('path').value.trim()){message('Inventarie a pasta antes de criar com IA.',true);alert('Conecte a pasta de trabalho e clique em Inventariar arquivos. Seu fluxo permanece carregado.');$('sectionSource').open=true;$('path').focus();return;}setAiBusy(false);aiReset();$('aiConsent').checked=false;$('copilotMode').checked=false;$('aiDiscovery').checked=false;showCopilotMode();$('aiSample').checked=false;$('aiSampleFields').hidden=true;$('aiKey').value='';options($('aiFile'),inventory.filter(f=>!f.error).map(f=>[f.file,f.file]));aiSheets();aiNote('');$('aiBuilder').showModal();};
$('aiClose').onclick=()=>{if(!aiBusy)$('aiBuilder').close();};
$('aiBuilder').addEventListener('cancel',e=>{if(aiBusy)e.preventDefault();});
$('aiBuilder').addEventListener('close',()=>{$('aiKey').value='';});
$('aiProvider').onchange=()=>{const env={gemini:'GEMINI_API_KEY',groq:'GROQ_API_KEY',openai:'OPENAI_API_KEY'};$('aiEnv').textContent='Também aceita '+env[$('aiProvider').value]+' no ambiente do servidor.';$('aiModel').value='';$('aiKey').value='';$('aiConsent').checked=false;aiReset();};
$('aiSample').onchange=()=>{$('aiSampleFields').hidden=!$('aiSample').checked;$('aiConsent').checked=false;aiReset();};
$('aiFile').onchange=()=>{aiSheets();$('aiConsent').checked=false;aiReset();};
for(const k of ['aiPrompt','aiModel','aiSheet','aiKey','aiConsent'])$(k).addEventListener('input',()=>aiReset());
$('aiGenerate').onclick=async()=>{
 if(aiBusy)return;
 if(!$('aiConsent').checked){aiNote('Confirme a autorização de envio ao provedor.',true);return;}
 if(!$('aiModel').value.trim()||!$('aiPrompt').value.trim()){aiNote('Informe modelo e instrução.',true);return;}
 aiReset();setAiBusy(true);
 aiNote('Gerando proposta e validando com o motor Excel...');
 try{
  const data=await api('ai_build',{path:$('path').value.trim(),provider:$('aiProvider').value,model:$('aiModel').value.trim(),key:$('aiKey').value.trim(),prompt:$('aiPrompt').value,consent:true,discovery:$('aiDiscovery').checked,sample:$('aiSample').checked,sample_file:$('aiFile').value,sample_sheet:$('aiSheet').value,current_graph:$('copilotMode').checked?graph:null});
  aiProposal=data.graph;$('aiSummary').textContent=data.operations+' operações · '+data.files+' arquivos · '+data.changes+' alterações · '+data.overwrites+' substituições de valores existentes. Revise antes de carregar.';
  $('aiGraph').textContent=JSON.stringify(data.graph.nodes.map(n=>({etapa:n.label,tipo:n.type,config:n.config})),null,2);$('aiProposal').hidden=false;$('aiApply').disabled=false;aiNote('Proposta pronta. Nenhum original foi alterado.');
 }catch(e){aiNote(e.message,true);}finally{$('aiKey').value='';setAiBusy(false);}
};
$('aiApply').onclick=()=>{if(!aiProposal||aiBusy)return;if(!confirm('Substituir o fluxo atual pela proposta de IA? Salve o fluxo anterior se precisar.'))return;const g=aiProposal;$('aiBuilder').close();reset(g);$('fit').click();message('Fluxo IA carregado. Confira os nós e clique em Simular fluxo.');aiReset();};

$('consolidateTemplate').onclick=()=>{if(confirm('Carregar modelo de consolidação anual?')){reset({"version":1,"name":"Consolidar receitas anuais","nodes":[{"id":"start","type":"trigger","label":"Início","x":60,"y":260,"config":{}},{"id":"consolidate","type":"operation","label":"Consolidar receitas","x":350,"y":260,"config":{"operations":[{"op":"consolidate","file":"Consolidado.xlsx","sheet":"Resumo","pattern":"Receitas_*.xlsx","source_sheet":"Receitas","columns":[{"header":"Arquivo","kind":"source_file"},{"header":"Receitas","kind":"sum","range":"B2:B13"},{"header":"Despesas","kind":"sum","range":"C2:C13"},{"header":"Saldo","kind":"difference","left":2,"right":3}],"include_total":true}]}},{"id":"review","type":"review","label":"Revisão","x":640,"y":260,"config":{}}],"edges":[{"from":"start","to":"consolidate","port":"out"},{"from":"consolidate","to":"review","port":"out"}]});$('fit').click();}};
function liveSheets(){const f=(result?.catalog||[]).find(x=>x.file===$('liveFile').value);options($('liveSheet'),(f?.sheets||[]).map(s=>[s,s]));}
function liveGrid(target,data,window,other){target.replaceChildren();if(!data){target.textContent='Novo arquivo — não existe planilha original.';return;}const t=el('table'),head=el('thead'),hr=el('tr');hr.append(el('th','#'));window.columns.forEach(x=>hr.append(el('th',x)));head.append(hr);t.append(head);const body=el('tbody');data.rows.forEach((row,i)=>{const tr=el('tr');tr.append(el('th',String(window.row+i)));row.forEach((c,k)=>{let value=c.value;if(c.formula&&value===null)value='Cálculo pendente';else if(typeof value==='number'&&c.format&&(/0[.,]00/).test(c.format))value=value.toLocaleString('pt-BR',{minimumFractionDigits:2,maximumFractionDigits:2});const td=el('td',value===null?'':String(value));if(c.formula)td.title=c.formula;if(c.bold)td.classList.add('cellBold');if(c.fill&&/^[0-9a-f]{6}$/i.test(c.fill))td.style.backgroundColor='#'+c.fill;if(c.color&&/^[0-9a-f]{6}$/i.test(c.color))td.style.color='#'+c.color;if(other&&JSON.stringify(c)!==JSON.stringify(other.rows[i]?.[k]))td.classList.add('cellChanged');tr.append(td);});body.append(tr);});t.append(body);target.append(t);}
let liveSequence=0;
async function loadLive(){if(!result||!$('liveFile').value)return;const seq=++liveSequence,id=runId;$('liveStatus').textContent='Carregando comparação...';try{const w=await api('preview_result',{id,file:$('liveFile').value,sheet:$('liveSheet').value,row:Number($('liveRow').value),col:Number($('liveCol').value)});if(seq!==liveSequence||id!==runId)return;$('originalPanel').hidden=!w.before;$('compareGrid').classList.toggle('newFile',!w.before);liveGrid($('liveBefore'),w.before,w,w.after);liveGrid($('liveAfter'),w.after,w,w.before);$('liveStatus').textContent='Janela de 40 linhas × 16 colunas. Células alteradas destacadas; passe o mouse para ver a fórmula.';}catch(e){if(seq===liveSequence)$('liveStatus').textContent=e.message;}}
$('liveToggle').onclick=()=>{$('auditPanel').hidden=true;$('auditToggle').textContent='Auditoria técnica / IA';const show=$('livePreview').hidden;$('livePreview').hidden=!show;$('diff').hidden=show;$('liveToggle').textContent=show?'Ver auditoria':'Visualizar planilhas';if(show){options($('liveFile'),(result?.catalog||[]).map(f=>[f.file,f.file+(f.new?' · NOVO':'')]));liveSheets();loadLive();}};
$('liveFile').onchange=()=>{liveSheets();loadLive();};$('liveSheet').onchange=loadLive;$('liveLoad').onclick=loadLive;

$('uploadFiles').onclick=()=>$('sheetFiles').click();
$('uploadFolder').onclick=()=>$('sheetFolder').click();
async function uploadSheets(input){
 if(scanning||running)return;
 const files=Array.from(input.files).filter(f=>/\.(xlsx|pdf)$/i.test(f.name)&&!f.name.startsWith('~$'));
 if(!files.length){message('Nenhum XLSX ou PDF selecionado.',true);input.value='';return;}
 if(!confirm('Copiar '+files.length+' arquivo(s) para o ambiente do servidor? Use somente dados autorizados.')){input.value='';return;}
 scanning=true;invalidate();sync();message('Importando planilhas...');
 try{
  const form=new FormData();
  for(const f of files){form.append('files',f);form.append('paths',f.webkitRelativePath||f.name);}
  const res=await fetch('/api/studio/upload',{method:'POST',headers:{'X-Local-Token':token},body:form});
  const d=await res.json();if(!res.ok)throw Error(d.error||'Falha no upload.');
  $('path').value=d.path;inventory=d.files;$('inventoryText').textContent=inventory.length+' arquivo(s) importado(s).';
  $('inventory').replaceChildren(...inventory.map(f=>el('div',f.file+' · '+(f.error||f.sheets.map(s=>s.name).join(', ')))));inspector();message('Importação concluída.');
 }catch(e){message(e.message,true);}finally{scanning=false;input.value='';sync();}
}
$('sheetFiles').onchange=()=>uploadSheets($('sheetFiles'));
$('sheetFolder').onchange=()=>uploadSheets($('sheetFolder'));
function renderAudit(){
 const box=$('auditReport');box.replaceChildren();const a=result?.validation;if(!a){box.textContent='Sem relatório.';return;}
 box.append(el('strong',a.passed?'Verificações executadas sem divergência':'Divergências detectadas — exportação bloqueada',a.passed?'':'error'));
 box.append(el('p',a.checked+' células finais conferidas · '+a.recomputed+' recálculos independentes · '+a.pending+' fórmulas pendentes · '+a.overwrites+' substituições.'));
 for(const x of a.errors)box.append(el('p',x,'error'));for(const x of a.warnings)box.append(el('p',x));
 renderAI(result?.ai_audit);
}
function renderAI(a){const box=$('auditAI');box.replaceChildren();if(!a)return;box.append(el('strong','Parecer consultivo · '+a.sample_size+' alterações da amostra'),el('p',a.summary));for(const f of a.findings)box.append(el('p',f.severity+' · '+f.message,f.severity==='error'?'error':''));}
$('auditToggle').onclick=()=>{const show=$('auditPanel').hidden;$('auditPanel').hidden=!show;$('livePreview').hidden=true;$('diff').hidden=show;$('liveToggle').textContent='Visualizar planilhas';$('auditToggle').textContent=show?'Voltar às alterações':'Auditoria técnica / IA';if(show)renderAudit();};
$('auditValues').onchange=()=>{$('auditConsent').checked=false;};
$('auditProvider').onchange=()=>{$('auditConsent').checked=false;$('auditKey').value='';};
$('closeReview').addEventListener('click',()=>{$('auditKey').value='';$('auditConsent').checked=false;});
$('auditRun').onclick=async()=>{
 if(!result||!$('auditConsent').checked||!$('auditModel').value.trim()){$('auditStatus').textContent='Informe modelo e autorize o envio.';return;}
 const ident=runId;result.ai_status='running';result.ai_audit=null;renderAI(null);sync();$('auditRun').disabled=true;$('auditStatus').textContent='Consultando auditor... A simulação permanece disponível.';
 try{
  await api('ai_audit',{id:ident,provider:$('auditProvider').value,model:$('auditModel').value.trim(),key:$('auditKey').value.trim(),consent:true,include_values:$('auditValues').checked});
  $('auditKey').value='';
  let state;
  do{if(runId!==ident)return;await new Promise(resolve=>setTimeout(resolve,1500));if(runId!==ident)return;state=await api('ai_audit_status',{id:ident});}while(state.status==='running');
  if(runId!==ident)return;
  if(state.status!=='done')throw Error(state.error||'Auditoria não concluída.');
  result.ai_status='done';result.ai_audit=state.report;renderAI(state.report);$('auditStatus').textContent='Parecer recebido. Não altera os arquivos.';
 }
 catch(e){if(runId===ident){result.ai_status='error';$('auditStatus').textContent=e.message+' A verificação técnica permanece disponível. Para repetir a consulta, informe a chave novamente se necessário.';}}finally{$('auditKey').value='';$('auditRun').disabled=false;sync();}
};

$('copilotMode').onchange=()=>{$('aiConsent').checked=false;aiReset();showCopilotMode();aiNote('Modo alterado. Confirme novamente a autorização de envio.');};
async function loadLibrary(){
 const d=await api('library_list');$('libraryItems').replaceChildren();
 for(const f of d.flows){const row=el('div',undefined,'libRow');const label=el('span',f.project+' / '+f.name);const open=el('button','Carregar');open.onclick=async()=>{if(!confirm('Substituir fluxo atual?'))return;try{const x=await api('library_load',{id:f.id});reset(x.graph);$('fit').click();$('libraryDialog').close();if(x.path){$('path').value=x.path;inventory=[];await $('scan').onclick();}else if(!inventory.length&&$('path').value.trim()){await $('scan').onclick();}else if(!inventory.length){message('Fluxo recuperado. Conecte a pasta de trabalho antes de usar IA.',true);$('sectionSource').open=true;$('path').focus();}}catch(e){$('libraryStatus').textContent=e.message;}};const del=el('button','Excluir');del.onclick=async()=>{if(confirm('Excluir esta cópia salva?'))try{await api('library_delete',{id:f.id});await loadLibrary();}catch(e){$('libraryStatus').textContent=e.message;}};row.append(label,open,del);$('libraryItems').append(row);}
 if(!d.flows.length)$('libraryItems').textContent='Nenhum fluxo salvo.';
 $('historyItems').replaceChildren(...d.history.map(x=>el('p',x.updated+' · '+x.name+' · '+x.status+' · '+JSON.stringify(x.details))));
}
$('libraryOpen').onclick=async()=>{if(!token)return;$('libraryDialog').showModal();try{await loadLibrary();}catch(e){$('libraryStatus').textContent=e.message;}};
$('libraryClose').onclick=()=>$('libraryDialog').close();
$('librarySave').onclick=async()=>{try{await api('library_save',{graph,project:$('libraryProject').value,path:$('path').value.trim()});$('libraryStatus').textContent='Cópia salva.';await loadLibrary();}catch(e){$('libraryStatus').textContent=e.message;}};

$('aiDiscovery').onchange=()=>{$('aiConsent').checked=false;aiReset();aiNote('Contexto alterado. Confirme novamente a autorização de envio.');};
let discoveryReport=null;
function renderDiscovery(){
 const root=$('discoveryTree');root.replaceChildren();
 if(!discoveryReport)return;
 const query=$('discoverySearch').value.trim().toLocaleLowerCase();
 const dirs=new Map([['',root]]);
 function folder(path){
  if(dirs.has(path))return dirs.get(path);
  const parts=path.split('/'),name=parts.pop(),parent=folder(parts.join('/'));
  const d=el('details',undefined,'discoveryFolder');d.open=true;d.append(el('summary','Pasta: '+name));parent.append(d);dirs.set(path,d);return d;
 }
 for(const f of discoveryReport.files){
  if(query&&!f.file.toLocaleLowerCase().includes(query))continue;
  const parts=f.file.split('/'),filename=parts.pop();const d=el('details',undefined,'discoveryFile');d.append(el('summary',filename+' · '+f.sheets.length+' aba(s)'));folder(parts.join('/')).append(d);
  for(const s of f.sheets){
   const sd=el('details',undefined,'discoverySheet');sd.open=true;sd.append(el('summary',s.sheet+' · '+s.rows+' linhas × '+s.columns+' colunas'));
   for(const w of s.warnings)sd.append(el('p',w,'discoveryWarning'));
   for(const t of s.tables){
    const p=el('section',undefined,'discoveryBlock');p.append(el('strong',(t.method==='excel_table'?'Tabela Excel':'Cabeçalho provável')+' · '+t.header_range),el('p','Dados: '+(t.data_range||'sem linhas')+' · '+t.data_rows+' linhas'));
    const table=el('table');const head=el('tr');for(const h of ['Coluna','Cabeçalho','Intervalo','Tipos e indícios'])head.append(el('th',h));table.append(head);
    for(const c of t.columns){const row=el('tr');for(const v of [c.column,c.label||'—',c.data_range||'—',[...Object.entries(c.types).map(([k,n])=>({number:'Número',text:'Texto',date:'Data',formula:'Fórmula',empty:'Vazio',error:'Erro',boolean:'Booleano'}[k]||k)+': '+n),...Object.entries(c.text_hints||{}).map(([k,n])=>({text_number_ptbr:'Número em texto (pt-BR)',text_numeric_other:'Formato numérico em texto',text_date_dmy:'Data brasileira em texto',text_date_iso:'Data ISO em texto',text_leading_zero:'Zeros iniciais'}[k]||k)+': '+n)].join(' · ')])row.append(el('td',v));table.append(row);}
    p.append(table);for(const n of t.notes)p.append(el('p',n,'discoveryWarning'));sd.append(p);
   }d.append(sd);
  }
 }
 const groups=$('discoveryGroups');groups.replaceChildren(el('h3','Estruturas semelhantes'));
 if(!discoveryReport.similar_groups.length)groups.append(el('p','Nenhum grupo com cabeçalhos e intervalos idênticos.'));
 for(const g of discoveryReport.similar_groups){const d=el('details');d.append(el('summary',g.members.length+' abas · '+g.header_range+' → '+(g.data_range||'sem dados')));for(const m of g.members)d.append(el('p',m.file+' / '+m.sheet));groups.append(d);}
 if(discoveryReport.skipped.length)groups.append(el('p','Arquivos ignorados por erro: '+discoveryReport.skipped.join(', '),'discoveryWarning'));
}
$('discoveryOpen').onclick=async()=>{
 if(running||scanning)return;
 if(!$('path').value.trim()){alert('Informe a pasta de trabalho primeiro.');$('sectionSource').open=true;$('path').focus();return;}
 discoveryReport=null;$('discoveryTree').replaceChildren();$('discoveryGroups').replaceChildren();$('discoverySearch').value='';$('discoveryStatus').textContent='Analisando estrutura local...';$('discoveryDialog').showModal();
 try{discoveryReport=await api('discover',{path:$('path').value.trim()});$('discoveryStatus').textContent=discoveryReport.files.length+' arquivos analisados. Cabeçalhos heurísticos são sugestões; confirme antes de usar.';renderDiscovery();}
 catch(e){$('discoveryStatus').textContent=e.message;}
};
$('discoveryClose').onclick=()=>$('discoveryDialog').close();
$('discoverySearch').oninput=renderDiscovery;

$('reconcileTemplate').onclick=()=>{if(confirm('Carregar modelo de conciliação? Use a pasta demo_conciliacao.')){reset({"version":1,"name":"Conciliação financeira por código","nodes":[{"id":"start","type":"trigger","label":"Início","x":60,"y":260,"config":{}},{"id":"match","type":"operation","label":"Cruzar e conciliar","x":350,"y":260,"config":{"operations":[{"op":"reconcile","file":"Conciliacao.xlsx","sheet":"Conciliacao","expected":{"file":"Previsao.xlsx","sheet":"Previsao","range":"A2:B8","key_column":"A","amount_column":"B"},"paid":{"file":"Pagamentos.xlsx","sheet":"Pagamentos","range":"A5:C11","key_column":"B","amount_column":"C"},"catalog":{"file":"Cadastro.xlsx","sheet":"Cadastro","range":"A3:B9","key_column":"A","label_column":"B"}}]}},{"id":"review","type":"review","label":"Revisão","x":640,"y":260,"config":{}}],"edges":[{"from":"start","to":"match","port":"out"},{"from":"match","to":"review","port":"out"}]});$('fit').click();}};

function execColumn(n){let out='';while(n){n--;out=String.fromCharCode(65+n%26)+out;n=Math.floor(n/26);}return out;}
function execCoordinate(cell){const m=/^([A-Z]+)([0-9]+)$/.exec(cell||'');if(!m)return null;let col=0;for(const c of m[1])col=col*26+c.charCodeAt(0)-64;return [Number(m[2]),col];}
function execValue(e){
 if(!e||e.after==null)return '';
 if(e.formula)return String(e.after);
 if(e.value_type==='d'&&typeof e.after==='string'){
  const m=/^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}:\d{2}:\d{2})(?:\.\d+)?)?$/.exec(e.after);
  if(m)return m[3]+'/'+m[2]+'/'+m[1]+(m[4]&&m[4]!=='00:00:00'?' '+m[4]:'');
 }
 if(typeof e.after==='number')return new Intl.NumberFormat('pt-BR',{minimumFractionDigits:e.number_format==='#,##0.00'?2:0,maximumFractionDigits:20}).format(e.after);
 return String(e.after);
}
function renderExecution(){
 const d=executionState,l=d?.live;
 $('execStart').disabled=running||scanning;
 $('execStop').disabled=!running||!runId;
 $('execReview').disabled=running||!result;
 if(!l){if(!running)$('execPhase').textContent='Pronto para simular';$('execOps').textContent='0 / 0';$('execCells').textContent='0';$('execCalc').textContent='0';$('execTime').textContent='0 s';$('execProgress').max=1;$('execProgress').value=0;$('execCurrent').textContent='Nenhuma operação iniciada.';$('execGrid').replaceChildren();$('execEvents').replaceChildren();$('execSheet').textContent='Aguardando eventos do motor.';return;}
 const phase=[...l.events].reverse().find(e=>e.kind==='phase');
 $('execPhase').textContent=d.error||phase?.label||d.phase;
 $('execOps').textContent=l.completed+' / '+l.total;$('execCells').textContent=l.changes;$('execCalc').textContent=l.calculated;$('execTime').textContent=(l.elapsed_ms/1000).toLocaleString('pt-BR',{minimumFractionDigits:1,maximumFractionDigits:1})+' s';
 $('execProgress').max=l.total||1;$('execProgress').value=l.completed;
 $('execCurrent').textContent=l.current?l.current.file+' / '+l.current.sheet+' · '+l.current.op:'Aguardando operações.';
 const cellEvents=l.events.filter(e=>e.kind==='cell'||e.kind==='calculated'),last=cellEvents.at(-1);
 const grid=$('execGrid');grid.replaceChildren();
 if(last){
  const xy=execCoordinate(last.cell);
  if(xy){
   const r0=Math.max(1,xy[0]-5),c0=Math.max(1,xy[1]-3),map=new Map();
   for(const e of cellEvents)if(e.file===last.file&&e.sheet===last.sheet){
    const old=map.get(e.cell)||{};map.set(e.cell,e.kind==='cell'?e:{...old,...e,after:e.value,formula:false});
   }
   $('execSheet').textContent=last.file+' / '+last.sheet+' · última célula: '+last.cell;
   const t=el('table'),head=el('tr');head.append(el('th','#'));for(let c=c0;c<c0+8;c++)head.append(el('th',execColumn(c)));t.append(head);
   for(let r=r0;r<r0+12;r++){const row=el('tr');row.append(el('th',String(r)));for(let c=c0;c<c0+8;c++){const addr=execColumn(c)+r,e=map.get(addr),td=el('td',execValue(e));if(e){td.classList.add('execChanged');if(e.bold)td.style.fontWeight='700';if(/^[0-9a-f]{8}$/i.test(e.fill||'')&&e.fill!=='00000000')td.style.backgroundColor='#'+e.fill.slice(-6);if(/^[0-9a-f]{8}$/i.test(e.font_color||''))td.style.color='#'+e.font_color.slice(-6);if(e.formula)td.title='Fórmula ainda não calculada: '+e.after;}if(addr===last.cell)td.classList.add('execActive');row.append(td);}t.append(row);}
   grid.append(t);
  }
 }
 const feed=$('execEvents');feed.replaceChildren(...l.events.slice(-60).reverse().map(e=>{
  const text=e.kind==='phase'?e.label:e.kind==='operation_start'?'Iniciada: '+e.op+' · '+e.file:e.kind==='operation_done'?'Operação '+e.step+' concluída':e.kind==='cell'?e.file+' / '+e.sheet+'!'+e.cell+' · '+e.op:e.kind==='calculated'?e.file+' / '+e.sheet+'!'+e.cell+' = '+e.value:'Plano: '+e.total+' operações';
  const row=el('div',undefined,'execEvent');row.append(el('small','#'+e.seq+' · '+(e.elapsed_ms/1000).toFixed(2)+' s'),el('span',text));return row;
 }));
}
$('executionOpen').onclick=()=>{renderExecution();$('executionDialog').showModal();};
$('execClose').onclick=()=>$('executionDialog').close();
$('execStart').onclick=()=>{if(!$('path').value.trim()){alert('Conecte a pasta de trabalho antes de simular.');return;} $('run').click();renderExecution();};
$('execStop').onclick=()=>$('stop').click();
$('execReview').onclick=()=>{if(!result||running)return;$('executionDialog').close();showReview();};

let chat={scope:null,messages:[],approved:[],proposal:null,base:null,undo:null,busy:false,epoch:0,instruction:'',internal:false};
const chatFields=['chatProvider','chatModel','chatKey','chatPrompt','chatDiscovery','chatConsent'];
const chatPrefKey='automation-studio.copilot.ui.v1';
function readChatPrefs(){try{const p=JSON.parse(localStorage.getItem(chatPrefKey)||'{}');return p&&typeof p==='object'?p:{};}catch{return {};}}
const pref=readChatPrefs();
let dock={open:pref.open===true,pinned:pref.pinned!==false,width:Number.isFinite(pref.width)?Math.max(320,Math.min(540,pref.width)):400,minimized:false};
function chatPath(){return $('path').value.trim();}
function chatFingerprint(){return JSON.stringify(graph);}
function chatReady(){return Boolean(token&&chatPath()&&inventory.some(f=>!f.error&&f.sheets?.length)&&!running&&!scanning);}
function persistChatPrefs(){try{localStorage.setItem(chatPrefKey,JSON.stringify({open:dock.open,pinned:dock.pinned,width:dock.width,provider:$('chatProvider').value,model:$('chatModel').value.trim().slice(0,100)}));}catch{}}
function chatSettings(open){$('chatSettingsPanel').hidden=!open;$('chatSettings').setAttribute('aria-expanded',String(open));if(open&&!chat.busy)$('chatProvider').focus();}
function dockRender(){
 const panel=$('copilotDialog');panel.hidden=!dock.open;panel.classList.toggle('floating',!dock.pinned);
 document.body.classList.toggle('copilot-open',dock.open);document.body.classList.toggle('copilot-pinned',dock.pinned);
 document.documentElement.style.setProperty('--copilot-width',dock.width+'px');
 $('chatResize').setAttribute('aria-valuemin','320');$('chatResize').setAttribute('aria-valuemax','540');$('chatResize').setAttribute('aria-valuenow',String(dock.width));
 $('copilotOpen').setAttribute('aria-expanded',String(dock.open));$('copilotOpen').classList.toggle('active',dock.open);
 $('copilotOpen').querySelector('span').textContent=dock.minimized?'Copilot · restaurar':'Copilot';
 $('chatPin').setAttribute('aria-pressed',String(dock.pinned));$('chatPin').title=dock.pinned?'Soltar painel':'Fixar painel';$('chatPin').setAttribute('aria-label',$('chatPin').title);
 persistChatPrefs();
}
function chatInvalidate(){chat.proposal=null;chat.base=null;}
function chatClear(){chat.epoch++;chat.messages=[];chat.approved=[];chat.undo=null;chatInvalidate();$('chatConsent').checked=false;$('chatKey').value='';}
let renderedMessages=null,renderedProposal=undefined,consentFingerprint=null;
function chatRender(){
 $('chatScope').textContent=(graph?.name||'Fluxo')+' · '+(graph?.nodes?.length||0)+' nós';
 $('chatModelLabel').textContent=($('chatModel').value.trim()||'Configurar modelo');
 const lock=chat.busy||running||scanning;
 $('chatSend').disabled=lock||!chatReady();$('chatUndo').disabled=lock||!chat.undo;
 $('chatApply').disabled=lock||!chat.proposal||!chatReady();$('chatDiscard').disabled=lock||!chat.proposal;
 $('chatReset').disabled=chat.busy;$('chatExample').disabled=lock;
 for(const k of chatFields)$(k).disabled=chat.busy;
 $('chatSettingsDone').disabled=chat.busy;
 $('chatSend').classList.toggle('isLoading',chat.busy);
 $('chatSend').setAttribute('aria-busy',String(chat.busy));
 $('chatEmpty').hidden=chat.messages.length>0;
 const signature=JSON.stringify(chat.messages);
 if(signature!==renderedMessages){
  renderedMessages=signature;
  $('chatMessages').replaceChildren(...chat.messages.map(m=>{const b=el('div',undefined,'chatMessage '+m.role);b.append(el('small',m.role==='user'?'Você':'Copilot'),el('p',m.text));return b;}));
  const scroll=$('chatMessages').parentElement;scroll.scrollTop=scroll.scrollHeight;
 }
 const box=$('chatDiff');box.hidden=!chat.proposal;$('chatProposalActions').hidden=!chat.proposal;
 if(renderedProposal!==chat.proposal){
  renderedProposal=chat.proposal;box.replaceChildren();
  if(chat.proposal){const c=chat.proposal.comparison;box.append(el('span','PROPOSTA VALIDADA','proposalLabel'),el('h3','Comparação entre versões'));
   if(c){box.append(el('p',c.before_name+' → '+c.after_name));const metrics=el('div',undefined,'proposalMetrics');for(const [value,label] of [[c.unchanged,'Preservadas'],[c.removed.length,'Removidas'],[c.added.length,'Adicionadas']]){const metric=el('div');metric.append(el('strong',String(value)),el('small',label));metrics.append(metric);}box.append(metrics,el('p',c.sequence_changed?'Sequência ou configuração alterada.':'Sequência de operações preservada.'));
    for(const [label,rows] of [['Removidas ou substituídas',c.removed],['Adicionadas ou modificadas',c.added]]){if(!rows.length)continue;const details=el('details');details.append(el('summary',label+' ('+rows.length+')'),el('pre',JSON.stringify(rows,null,2)));box.append(details);}
   }
   box.append(el('p',chat.proposal.operations+' operações · '+chat.proposal.files+' arquivos · '+chat.proposal.changes+' alterações · '+chat.proposal.overwrites+' substituições previstas.'));
  }
 }
 if(!chatReady()&&!lock)$('chatStatus').textContent='Conecte e inventarie a pasta para conversar.';
 else if(chatReady()&&!lock&&$('chatStatus').textContent==='Conecte e inventarie a pasta para conversar.')$('chatStatus').textContent='Pronto para conversar.';
}
function chatAdd(role,text){chat.messages.push({role,text});if(chat.messages.length>40)chat.messages.splice(0,chat.messages.length-40);chatRender();}
refreshCopilot=()=>{
 const signature=chatFingerprint();
 if(consentFingerprint!==null&&consentFingerprint!==signature)$('chatConsent').checked=false;
 consentFingerprint=signature;
 if(chat.scope!==chatPath()){chatClear();chat.scope=chatPath();$('chatStatus').textContent='Pasta alterada. Configure o contexto novamente.';}
 if(chat.base&&chat.base!==chatFingerprint()){chatInvalidate();$('chatConsent').checked=false;$('chatStatus').textContent='Fluxo alterado. A proposta anterior foi descartada.';}
 if(chat.undo&&chat.undo.after!==chatFingerprint()){chat.undo=null;chat.approved=[];}
 chatRender();
};
onFlowReset=()=>{if(!chat.internal){chatClear();$('chatStatus').textContent='Novo fluxo carregado. Converse com a versão atual.';}};
function openChat(open,minimized=false){dock.open=open;dock.minimized=minimized;if(!open){chatSettings(false);$('chatKey').value='';$('chatConsent').checked=false;}refreshCopilot();dockRender();}
$('copilotOpen').onclick=()=>openChat(!dock.open);
$('chatClose').onclick=()=>openChat(false);
$('chatMinimize').onclick=()=>openChat(false,true);
$('chatPin').onclick=()=>{dock.pinned=!dock.pinned;dockRender();};
$('chatSettings').onclick=()=>chatSettings($('chatSettingsPanel').hidden);
$('chatSettingsClose').onclick=()=>$('chatSettingsDone').click();
$('chatSettingsDone').onclick=()=>{chatSettings(false);persistChatPrefs();$('chatPrompt').focus();};
$('chatReset').onclick=()=>{if(!chat.busy&&confirm('Limpar conversa e versão anterior desta sessão? O fluxo atual permanece.')){chatClear();$('chatStatus').textContent='Conversa limpa.';chatRender();}};
$('chatExample').onclick=()=>{$('chatPrompt').value='Altere somente o nome do arquivo de saída. Preserve todas as demais operações.';$('chatConsent').checked=false;$('chatPrompt').focus();};
$('chatDiscard').onclick=()=>{if(chat.busy)return;chatInvalidate();$('chatStatus').textContent='Proposta descartada. Fluxo preservado.';chatRender();};
const envNames={gemini:'GEMINI_API_KEY',groq:'GROQ_API_KEY',openai:'OPENAI_API_KEY'};
function updateChatEnv(){$('chatEnv').textContent='Deixe vazio para usar '+envNames[$('chatProvider').value]+' do servidor.';}
if(Object.hasOwn(envNames,pref.provider))$('chatProvider').value=pref.provider;
$('chatModel').value=typeof pref.model==='string'?pref.model.slice(0,100):'gemini-3.6-flash';
updateChatEnv();
$('chatProvider').onchange=()=>{$('chatKey').value='';$('chatModel').value='';$('chatConsent').checked=false;updateChatEnv();persistChatPrefs();chatRender();};
$('chatModel').addEventListener('change',()=>{persistChatPrefs();chatRender();});
for(const k of ['chatModel','chatDiscovery','chatPrompt','chatKey'])$(k).addEventListener('input',()=>{$('chatConsent').checked=false;});
$('chatSend').onclick=async()=>{
 if(chat.busy||!chatReady())return;
 const prompt=$('chatPrompt').value.trim();
 if(!prompt){$('chatStatus').textContent='Escreva uma instrução.';$('chatPrompt').focus();return;}
 if(!$('chatModel').value.trim()||!$('chatConsent').checked){$('chatStatus').textContent='Confirme modelo e autorização nas configurações.';chatSettings(true);return;}
 refreshCopilot();
 if(!$('chatConsent').checked){chatSettings(true);return;}
 chatInvalidate();const base=chatFingerprint(),epoch=chat.epoch,path=chatPath();
 const payload={path,provider:$('chatProvider').value,model:$('chatModel').value.trim(),key:$('chatKey').value.trim(),prompt,consent:true,discovery:$('chatDiscovery').checked,current_graph:clone(graph),copilot_history:chat.approved.slice(-5)};
 $('chatKey').value='';$('chatConsent').checked=false;chatSettings(false);chat.busy=true;chatAdd('user',prompt);$('chatStatus').textContent='Gerando e simulando proposta…';
 try{
  const proposal=await api('ai_build',payload);
  if(epoch!==chat.epoch||base!==chatFingerprint()||path!==chatPath()||running||scanning){if(epoch===chat.epoch){chatAdd('assistant','O fluxo ou a pasta mudou durante a consulta. A proposta foi descartada.');$('chatStatus').textContent='Proposta desatualizada descartada.';}return;}
  chat.proposal=proposal;chat.base=base;chat.instruction=prompt;chatAdd('assistant','Proposta validada pelo motor. Confira as diferenças antes de aplicar.');$('chatStatus').textContent='Proposta pronta. Nenhum original foi alterado.';
 }catch(e){if(epoch===chat.epoch){chatAdd('assistant','Não foi possível gerar a proposta: '+e.message);$('chatStatus').textContent='Fluxo atual preservado.';}}
 finally{payload.key='';chat.busy=false;refreshCopilot();}
};
$('chatPrompt').addEventListener('keydown',e=>{if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();$('chatSend').click();}});
function chatReplace(next){chat.internal=true;try{reset(next);$('fit').click();}finally{chat.internal=false;}}
$('chatApply').onclick=()=>{if(chat.busy||!chatReady()||!chat.proposal||chat.base!==chatFingerprint()||chat.scope!==chatPath())return;if(!confirm('Aplicar a proposta e substituir o fluxo atual?'))return;const old=clone(graph),next=chat.proposal.graph,history=chat.approved.slice(),instruction=chat.instruction;chatInvalidate();chat.undo=null;chatReplace(next);chat.undo={graph:old,after:chatFingerprint(),history};chat.approved=[...history,instruction].slice(-5);$('chatPrompt').value='';$('chatStatus').textContent='Versão aplicada ao editor.';chatAdd('assistant','Versão aplicada. Simule o fluxo para revisar os resultados.');};
$('chatUndo').onclick=()=>{if(chat.busy||running||scanning||!chat.undo||chat.undo.after!==chatFingerprint())return;if(!confirm('Restaurar a versão anterior do fluxo?'))return;const old=chat.undo;chat.undo=null;chatInvalidate();chatReplace(old.graph);chat.approved=old.history;$('chatStatus').textContent='Versão anterior restaurada.';chatAdd('assistant','Versão anterior restaurada.');};
const resizeHandle=$('chatResize');let resizeStart=null;
function resizeChat(width){dock.width=Math.max(320,Math.min(540,Math.round(width)));dockRender();}
resizeHandle.addEventListener('pointerdown',e=>{if(e.button!==0)return;e.preventDefault();resizeStart={x:e.clientX,width:$('copilotDialog').getBoundingClientRect().width};resizeHandle.setPointerCapture(e.pointerId);document.body.classList.add('resizing-copilot');});
resizeHandle.addEventListener('pointermove',e=>{if(resizeStart)resizeChat(resizeStart.width+resizeStart.x-e.clientX);});
function endResize(){resizeStart=null;document.body.classList.remove('resizing-copilot');}
resizeHandle.addEventListener('pointerup',endResize);resizeHandle.addEventListener('pointercancel',endResize);resizeHandle.addEventListener('lostpointercapture',endResize);
resizeHandle.addEventListener('keydown',e=>{if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();resizeChat(dock.width+(e.key==='ArrowLeft'?20:-20));}});
chat.scope=chatPath();dockRender();refreshCopilot();

$('cleanTemplate').onclick=()=>{if(confirm('Carregar modelo de limpeza? Use a pasta demo_limpeza.')){reset({"version":1,"name":"Limpeza controlada de dados","nodes":[{"id":"start","type":"trigger","label":"Início","x":60,"y":260,"config":{}},{"id":"clean","type":"operation","label":"Normalizar dados","x":350,"y":260,"config":{"operations":[{"op":"clean","file":"Dados_Sujos.xlsx","sheet":"Dados","range":"B2:B8","rule":"trim"},{"op":"clean","file":"Dados_Sujos.xlsx","sheet":"Dados","range":"C2:C8","rule":"number_ptbr"},{"op":"clean","file":"Dados_Sujos.xlsx","sheet":"Dados","range":"D2:D8","rule":"date_dmy"}]}},{"id":"review","type":"review","label":"Revisão","x":640,"y":260,"config":{}}],"edges":[{"from":"start","to":"clean","port":"out"},{"from":"clean","to":"review","port":"out"}]});$('fit').click();}};

let qualityProposal=null,qualityBusy=false;
const qualityLabels={change:'Conversão proposta',unchanged:'Sem alteração',blank:'Vazia',merged:'Mesclada',protected:'Fórmula ou erro preservado',whitespace_only:'Somente espaços — preservado',leading_zero:'Possível código — preservado',invalid_number:'Número incompatível',invalid_date:'Data incompatível'};
function qualityReset(){qualityProposal=null;$('qualityApply').disabled=true;$('qualityResult').replaceChildren();$('qualityStatus').textContent='';}
function qualitySheets(){const f=inventory.find(x=>x.file===$('qualityFile').value);options($('qualitySheet'),(f?.sheets||[]).map(s=>[s.name,s.name]));qualityReset();}
function qualityLock(busy){qualityBusy=busy;for(const k of ['qualityFile','qualitySheet','qualityRange','qualityRule','qualityKey','qualityAnalyze'])$(k).disabled=busy;$('qualityApply').disabled=busy||!qualityProposal;}
$('qualityOpen').onclick=()=>{
 if(running||scanning||qualityBusy)return;
 if(!inventory.some(f=>!f.error&&f.sheets?.length)){alert('Inventarie a pasta antes de analisar.');return;}
 options($('qualityFile'),inventory.filter(f=>!f.error&&f.sheets?.length).map(f=>[f.file,f.file]));qualitySheets();$('qualityRange').value='';$('qualityKey').value='';$('qualityDialog').showModal();
};
$('qualityClose').onclick=()=>$('qualityDialog').close();
$('qualityFile').onchange=qualitySheets;
for(const k of ['qualitySheet','qualityRange','qualityRule','qualityKey'])$(k).addEventListener('input',qualityReset);
$('qualityAnalyze').onclick=async()=>{
 if(qualityBusy)return;qualityReset();
 const payload={path:$('path').value.trim(),file:$('qualityFile').value,sheet:$('qualitySheet').value,range:$('qualityRange').value.trim().toUpperCase(),rule:$('qualityRule').value,key_column:$('qualityKey').value.trim().toUpperCase()};
 if(!payload.range){$('qualityStatus').textContent='Informe um intervalo de dados.';return;}
 qualityLock(true);$('qualityStatus').textContent='Analisando…';
 try{
  const report=await api('quality',payload);
  if(!$('qualityDialog').open||payload.path!==$('path').value.trim())return;
  const box=$('qualityResult'),metrics=el('div',undefined,'qualityMetrics');
  for(const [k,v] of Object.entries(report.counts)){const item=el('div');item.append(el('strong',String(v)),el('small',qualityLabels[k]||k));metrics.append(item);}
  box.append(metrics,el('p',report.scanned+' células analisadas. '+report.duplicate_groups+' grupos de chaves repetidas · '+report.duplicate_cells+' células de chave.'));
  if(report.duplicate_sample.length){const d=el('details');d.append(el('summary','Ver coordenadas de chaves repetidas'));for(const group of report.duplicate_sample)d.append(el('p',group.join(', ')));box.append(d);}
  const table=el('table'),head=el('tr');for(const x of ['Célula','Diagnóstico','Antes','Proposta'])head.append(el('th',x));table.append(head);
  for(const x of report.sample){const tr=el('tr');for(const v of [x.cell,qualityLabels[x.status]||x.status,x.before,x.status==='change'?x.after:'Preservar'])tr.append(el('td',v==null?'—':String(v)));table.append(tr);}
  const wrap=el('div',undefined,'qualityTable');wrap.append(table);box.append(wrap,el('p','Amostra de até 100 ocorrências; contagens completas para o intervalo.'));
  $('qualityStatus').textContent='Diagnóstico concluído.';
  // A diagnostic that includes a key column must never create a broad cleaning action.
  if(report.counts.change>0&&!payload.key_column)qualityProposal={...payload};
  else if(payload.key_column)$('qualityStatus').textContent+=' Para criar uma limpeza, analise só a coluna de dados sem informar a chave.';
 }catch(e){$('qualityStatus').textContent=e.message;}finally{qualityLock(false);}
};
$('qualityApply').onclick=()=>{
 if(qualityBusy||!qualityProposal||qualityProposal.path!==$('path').value.trim())return;
 if(!confirm('Substituir o fluxo atual por uma operação de limpeza? Nenhum arquivo será alterado até a simulação e exportação de cópias.'))return;
 const {file,sheet,range,rule}=qualityProposal;
 const g={version:1,name:'Limpeza de '+file,nodes:[{id:'start',type:'trigger',label:'Início',x:60,y:260,config:{}},{id:'clean',type:'operation',label:'Limpar intervalo',x:350,y:260,config:{operations:[{op:'clean',file,sheet,range,rule}]}},{id:'review',type:'review',label:'Revisão',x:640,y:260,config:{}}],edges:[{from:'start',to:'clean',port:'out'},{from:'clean',to:'review',port:'out'}]};
 $('qualityDialog').close();reset(g);$('fit').click();qualityReset();
};

$('joinTemplate').onclick=()=>{if(confirm('Carregar modelo de cruzamento? A política expand multiplica correspondências. Use a pasta demo_join.')){reset({"version":1,"name":"Relacionar código e período","nodes":[{"id":"start","type":"trigger","label":"Início","x":60,"y":260,"config":{}},{"id":"join","type":"operation","label":"Cruzamento composto","x":350,"y":260,"config":{"operations":[{"op":"join","file":"Relacionamento.xlsx","sheet":"Resultado","left":{"file":"Receitas.xlsx","sheet":"Receitas","range":"A2:D7","keys":["A","B"]},"right":{"file":"Pagamentos.xlsx","sheet":"Pagamentos","range":"A5:D10","keys":["B","A"]},"mode":"full","duplicates":"expand"}]}},{"id":"review","type":"review","label":"Revisão","x":640,"y":260,"config":{}}],"edges":[{"from":"start","to":"join","port":"out"},{"from":"join","to":"review","port":"out"}]});$('fit').click();}};

let joinProposal=null,joinBusy=false;
const joinInputs=['joinLeftFile','joinLeftSheet','joinLeftRange','joinLeftKeys','joinRightFile','joinRightSheet','joinRightRange','joinRightKeys','joinMode','joinDuplicates','joinOutput','joinOutputSheet'];
function joinReset(){ $('joinStatus').classList.remove('error');joinProposal=null;$('joinApply').disabled=true;$('joinStatus').textContent='';$('joinResult').replaceChildren();}
function joinSheets(p){$(p+'Detected').replaceChildren();$(p+'Range').value='';$(p+'Keys').value='';const f=inventory.find(x=>x.file===$(p+'File').value);options($(p+'Sheet'),(f?.sheets||[]).map(s=>[s.name,s.name]));joinReset();}
function joinLock(b){joinBusy=b;for(const k of [...joinInputs,'joinPreview','joinDetect','joinSwap'])$(k).disabled=b;$('joinApply').disabled=b||!joinProposal;}
$('joinOpen').onclick=()=>{if(running||scanning||joinBusy)return;const files=inventory.filter(f=>!f.error&&f.sheets?.length);if(!files.length){alert('Inventarie a pasta primeiro.');return;}for(const p of ['joinLeft','joinRight'])options($(p+'File'),files.map(f=>[f.file,f.file]));if(files.length>1)$('joinRightFile').value=files[1].file;for(const p of ['joinLeft','joinRight']){joinSheets(p);$(p+'Range').value='';$(p+'Keys').value='';}joinReset();$('joinDialog').showModal();};
$('joinClose').onclick=()=>$('joinDialog').close();
for(const p of ['joinLeft','joinRight'])$(p+'File').onchange=()=>joinSheets(p);
for(const k of joinInputs.filter(k=>!k.endsWith('File')))$(k).addEventListener('input',joinReset);
function joinSpec(p){return {file:$(p+'File').value,sheet:$(p+'Sheet').value,range:$(p+'Range').value.trim().toUpperCase(),keys:$(p+'Keys').value.split(',').map(x=>x.trim().toUpperCase()).filter(Boolean)};}
$('joinPreview').onclick=async()=>{
 if(joinBusy)return;joinReset();const path=$('path').value.trim(),operation={op:'join',file:$('joinOutput').value.trim(),sheet:$('joinOutputSheet').value.trim(),left:joinSpec('joinLeft'),right:joinSpec('joinRight'),mode:$('joinMode').value,duplicates:$('joinDuplicates').value};
 joinLock(true);$('joinStatus').textContent='Analisando relacionamentos…';
 try{
  const d=await api('join_preview',{path,operation});if(!$('joinDialog').open||path!==$('path').value.trim())return;
  const box=$('joinResult'),metrics=el('div',undefined,'qualityMetrics');
  for(const [label,k] of [['Registros à esquerda','left_rows'],['Registros à direita','right_rows'],['Pares correspondentes','matched_pairs'],['Só à esquerda','left_only'],['Só à direita','right_only'],['Linhas de saída','output_rows'],['Chaves muitos-para-muitos','many_to_many_keys']]){const item=el('div');item.append(el('strong',String(d[k])),el('small',label));metrics.append(item);}
  box.append(metrics,el('p','Chaves repetidas: '+d.left_duplicate_keys+' à esquerda · '+d.right_duplicate_keys+' à direita. Chaves incompletas: '+d.left_missing_key+' / '+d.right_missing_key+'. '+d.output_cells+' células de saída (inclui cabeçalho).'));
  if(d.suggestions.length){const p=el('div',undefined,'joinSuggestions');p.append(el('strong','Possíveis equivalências de cabeçalho'));for(const s of d.suggestions)p.append(el('p',s.left+' ↔ '+s.right+' · '+s.label));p.append(el('small','Sugestões por nomes normalizados, não confirmam equivalência de significado.'));box.append(p);}
  if(d.repeated_matched_keys)box.append(el('p','A expansão pode repetir valores; revise antes de agregar.','error'));
  $('joinStatus').classList.toggle('error',d.blocked);$('joinStatus').textContent=d.blocked?'Prévia concluída: execução bloqueada por repetição ou limite de células.':'Prévia concluída. Nenhum arquivo foi alterado.';
  if(!d.blocked)joinProposal={path,operation};
 }catch(e){$('joinStatus').textContent=e.message;$('joinStatus').classList.add('error');}finally{joinLock(false);}
};
$('joinApply').onclick=()=>{if(joinBusy||!joinProposal||joinProposal.path!==$('path').value.trim())return;if(!confirm('Carregar cruzamento no editor? A revisão continua obrigatória.'))return;const op=joinProposal.operation;const g={version:1,name:'Cruzamento de planilhas',nodes:[{id:'start',type:'trigger',label:'Início',x:60,y:260,config:{}},{id:'join',type:'operation',label:'Relacionar bases',x:350,y:260,config:{operations:[op]}},{id:'review',type:'review',label:'Revisão',x:640,y:260,config:{}}],edges:[{from:'start',to:'join',port:'out'},{from:'join',to:'review',port:'out'}]};$('joinDialog').close();reset(g);$('fit').click();joinReset();};

let joinStructures=null;
function joinShowHeaders(p,auto=false){
 const box=$(p+'Detected');box.replaceChildren();
 const file=joinStructures?.files?.find(f=>f.file===$(p+'File').value);
 const sheet=file?.sheets?.find(s=>s.sheet===$(p+'Sheet').value);
 const tables=(sheet?.tables||[]).filter(t=>t.data_range);
 if(tables.length!==1){box.append(el('small','Sem bloco único: confira o intervalo manualmente.'));return;}
 const t=tables[0];
 if(auto){$(p+'Range').value=t.data_range;$(p+'Keys').value='';}
 box.append(el('small','Intervalo provável: '+t.data_range+' · confirme antes de executar.'));
 for(const c of t.columns){const b=el('button',c.column+' · '+(c.label||'Sem rótulo'));b.type='button';b.onclick=()=>{if(joinBusy)return;const keys=$(p+'Keys').value.split(',').map(v=>v.trim()).filter(Boolean);if(keys.includes(c.column))keys.splice(keys.indexOf(c.column),1);else if(keys.length<5)keys.push(c.column);$(p+'Keys').value=keys.join(', ');joinReset();};box.append(b);}
}
$('joinDetect').onclick=async()=>{
 if(joinBusy)return;joinLock(true);$('joinDetectStatus').textContent='Analisando estruturas…';
 try{const path=$('path').value.trim(),d=await api('discover',{path});if(!$('joinDialog').open||path!==$('path').value.trim())return;joinStructures=d;for(const p of ['joinLeft','joinRight'])joinShowHeaders(p,true);joinReset();$('joinDetectStatus').textContent='Confira intervalos e clique nos cabeçalhos na mesma ordem.';}
 catch(e){$('joinDetectStatus').textContent=e.message;}finally{joinLock(false);}
};
$('joinSwap').onclick=()=>{if(joinBusy)return;const l=joinSpec('joinLeft'),r=joinSpec('joinRight');for(const [p,s] of [['joinLeft',r],['joinRight',l]]){$(p+'File').value=s.file;joinSheets(p);$(p+'Sheet').value=s.sheet;$(p+'Range').value=s.range;$(p+'Keys').value=s.keys.join(', ');if(joinStructures)joinShowHeaders(p);}joinReset();};
for(const p of ['joinLeft','joinRight']){
 $(p+'File').addEventListener('change',()=>{if(joinStructures)joinShowHeaders(p,true);});
 $(p+'Sheet').addEventListener('change',()=>{joinReset();$(p+'Range').value='';$(p+'Keys').value='';if(joinStructures)joinShowHeaders(p,true);});
}
$('joinOpen').addEventListener('click',()=>{joinStructures=null;$('joinDetectStatus').textContent='';});
let dashboardProposal=null,dashboardBusy=false;
function dashboardReset(){dashboardProposal=null;$('dashboardApply').disabled=true;$('dashboardResult').replaceChildren();$('dashboardStatus').textContent='';$('dashboardStatus').classList.remove('error');}
function dashboardSource(initial={}){
 const section=el('section',undefined,'joinSource dashboardSource'),head=el('div',undefined,'dashboardSourceHead'),remove=el('button','Remover');
 head.append(el('h3','Série'),remove);section.append(head);
 function field(label,key,value,choices){
  const wrap=el('label',label),input=el(choices?'select':'input');input.dataset.key=key;
  if(choices)options(input,choices);input.value=value||'';wrap.append(input);section.append(wrap);input.addEventListener('input',dashboardReset);return input;
 }
 const label=field('Nome da série','label',initial.label||'Série '+($('dashboardSources').children.length+1));
 const files=inventory.filter(x=>!x.error&&x.sheets?.length);
 const file=field('Arquivo de origem','file',initial.file||files[0]?.file,files.map(x=>[x.file,x.file]));
 const sheet=field('Aba','sheet',initial.sheet,[]);
 const range=field('Intervalo de dados','range',initial.range);range.placeholder='A2:D100';
 const group=field('Coluna de agrupamento','group_column',initial.group_column);group.placeholder='B';
 const value=field('Coluna de valor','value_column',initial.value_column);value.placeholder='D';
 function sheets(){const f=files.find(x=>x.file===file.value);options(sheet,(f?.sheets||[]).map(x=>[x.name,x.name]));}
 sheets();if(initial.sheet)sheet.value=initial.sheet;
 file.onchange=()=>{sheets();range.value='';group.value='';value.value='';dashboardReset();};
 sheet.onchange=()=>{range.value='';group.value='';value.value='';dashboardReset();};
 remove.onclick=()=>{if($('dashboardSources').children.length<=1||dashboardBusy)return;section.remove();dashboardReset();dashboardLock(false);};
 $('dashboardSources').append(section);
}
function dashboardLock(b){dashboardBusy=b;for(const x of $('dashboardDialog').querySelectorAll('input,select,button'))if(x.id!=='dashboardClose'&&!x.classList.contains('guidedNavigation'))x.disabled=b;
 $('dashboardAdd').disabled=b||$('dashboardSources').children.length>=4;$('dashboardApply').disabled=b||!dashboardProposal;}
$('dashboardOpen').onclick=()=>{if(running||scanning||dashboardBusy)return;if(!inventory.some(x=>!x.error&&x.sheets?.length)){alert('Inventarie a pasta primeiro.');return;}$('dashboardSources').replaceChildren();dashboardSource();dashboardReset();dashboardLock(false);$('dashboardDialog').showModal();};
$('dashboardClose').onclick=()=>$('dashboardDialog').close();
$('dashboardAdd').onclick=()=>{if(!dashboardBusy&&$('dashboardSources').children.length<4){dashboardSource();dashboardReset();dashboardLock(false);}};
for(const k of ['dashboardFile','dashboardSheet','dashboardGroup','dashboardChart','dashboardDifference'])$(k).addEventListener('input',dashboardReset);
function dashboardOperation(){return {op:'dashboard',file:$('dashboardFile').value.trim(),sheet:$('dashboardSheet').value.trim(),group:$('dashboardGroup').value,chart:$('dashboardChart').value,difference:$('dashboardDifference').checked,series:[...$('dashboardSources').children].map(s=>Object.fromEntries([...s.querySelectorAll('[data-key]')].map(x=>[x.dataset.key,x.value.trim()]))) };}
const dashboardColors=['#5654d9','#087d9d','#187a55','#aa6717'];
function dashboardChart(d){
 const svgEl=(tag,attrs={})=>{const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));return n;};
 const s=svgEl('svg',{viewBox:'0 0 640 250',role:'img','aria-label':'Gráfico dos valores agrupados'});s.classList.add('dashboardChart');
 const txt=(x,y,v,extra={})=>{const t=svgEl('text',{x,y,'font-size':10,fill:'currentColor',...extra});t.textContent=v;s.append(t);};
 if(d.chart==='pie'||d.chart==='doughnut'){
  const sum=d.rows.reduce((n,r)=>n+r.values[0],0);let offset=0;
  const r=d.chart==='pie'?55:70,stroke=d.chart==='pie'?110:36,C=2*Math.PI*r;
  for(let i=0;i<d.rows.length;i++){const f=d.rows[i].values[0]/sum;if(f>0)s.append(svgEl('circle',{cx:320,cy:125,r,fill:'none',stroke:dashboardColors[i%4],'stroke-width':stroke,'stroke-dasharray':(f*C)+' '+((1-f)*C),'stroke-dashoffset':-offset*C,transform:'rotate(-90 320 125)'}));offset+=f;}
  return s;
 }
 const values=d.rows.flatMap(r=>r.values),max=Math.max(0,...values),min=Math.min(0,...values),span=max-min||1,y=v=>205-(v-min)/span*180,step=550/Math.max(d.rows.length,1),x=i=>65+step*(i+.5);
 s.append(svgEl('line',{x1:60,x2:620,y1:y(0),y2:y(0),stroke:'#9da5ba'}));
 for(let j=0;j<=4;j++){const v=min+span*j/4;const yy=y(v);s.append(svgEl('line',{x1:60,x2:620,y1:yy,y2:yy,stroke:'#e0e4ef'}));txt(55,yy+3,new Intl.NumberFormat('pt-BR',{maximumFractionDigits:1,notation:'compact'}).format(v),{'text-anchor':'end'});}
 d.series.forEach((series,j)=>{
  if(d.chart==='line'){s.append(svgEl('polyline',{points:d.rows.map((r,i)=>x(i)+','+y(r.values[j])).join(' '),fill:'none',stroke:dashboardColors[j],'stroke-width':2.5}));}
  d.rows.forEach((r,i)=>{const val=r.values[j];if(d.chart==='line')s.append(svgEl('circle',{cx:x(i),cy:y(val),r:3,fill:dashboardColors[j]}));else{const width=Math.max(1,step*.78/d.series.length);s.append(svgEl('rect',{x:x(i)-width*d.series.length/2+j*width,y:Math.min(y(0),y(val)),width:Math.max(1,width-1),height:Math.abs(y(val)-y(0)),fill:dashboardColors[j],rx:2}));}});
 });
 d.rows.forEach((r,i)=>{if(i%Math.ceil(d.rows.length/8)===0)txt(x(i),225,r.group.slice(0,16),{'text-anchor':'middle'});});
 return s;
}
$('dashboardPreview').onclick=async()=>{if(dashboardBusy)return;dashboardReset();const path=$('path').value.trim(),operation=dashboardOperation();dashboardLock(true);$('dashboardStatus').textContent='Calculando indicadores…';
 try{const d=await api('dashboard_preview',{path,operation});if(!$('dashboardDialog').open||path!==$('path').value.trim())return;
  const box=$('dashboardResult'),metrics=el('div',undefined,'qualityMetrics'),fmt=v=>new Intl.NumberFormat('pt-BR',{minimumFractionDigits:2,maximumFractionDigits:2}).format(v);
  for(const q of [...d.series,...(d.difference===null?[]:[{label:'Diferença (2ª − 1ª)',total:d.difference}])]){const item=el('div');item.append(el('strong',fmt(q.total)),el('small',q.label+(q.records===undefined?'':' · '+q.records+' registros')));metrics.append(item);}
  box.append(metrics,dashboardChart(d));const legend=el('div',undefined,'dashboardLegend');(d.chart==='pie'||d.chart==='doughnut'?d.rows.map(r=>({label:r.group})):d.series).forEach((q,i)=>{const item=el('span',q.label);item.style.borderLeft='10px solid '+dashboardColors[i%4];legend.append(item);});box.append(legend);
  const table=el('table'),head=el('tr');for(const v of ['Grupo',...d.series.map(s=>s.label)])head.append(el('th',v));table.append(head);for(const r of d.rows){const tr=el('tr');for(const v of [r.group,...r.values.map(fmt)])tr.append(el('td',v));table.append(tr);}const wrap=el('div',undefined,'qualityTable');wrap.append(table);box.append(wrap,el('p',d.scope));
  dashboardProposal={path,operation};$('dashboardStatus').textContent='Prévia concluída. Nenhum original foi alterado.';
 }catch(e){$('dashboardStatus').textContent=e.message;$('dashboardStatus').classList.add('error');}finally{dashboardLock(false);}
};
$('dashboardApply').onclick=()=>{if(dashboardBusy||!dashboardProposal||dashboardProposal.path!==$('path').value.trim())return;if(!confirm('Carregar o dashboard no editor?'))return;const op=dashboardProposal.operation;reset({version:1,name:'Dashboard gerencial',nodes:[{id:'start',type:'trigger',label:'Início',x:60,y:260,config:{}},{id:'dashboard',type:'operation',label:'Gerar dashboard',x:350,y:260,config:{operations:[op]}},{id:'review',type:'review',label:'Revisão',x:640,y:260,config:{}}],edges:[{from:'start',to:'dashboard',port:'out'},{from:'dashboard',to:'review',port:'out'}]});$('dashboardDialog').close();$('fit').click();dashboardReset();};

$('dashboardTemplate').onclick=()=>{if(confirm('Carregar dashboard financeiro? Use a pasta demo_join.')){reset({"version":1,"name":"Dashboard financeiro por período","nodes":[{"id":"start","type":"trigger","label":"Início","x":60,"y":260,"config":{}},{"id":"dashboard","type":"operation","label":"Gerar indicadores","x":350,"y":260,"config":{"operations":[{"op":"dashboard","file":"Dashboard_Financeiro.xlsx","sheet":"Visao Geral","group":"month","chart":"bar","difference":true,"series":[{"label":"Previsto","file":"Receitas.xlsx","sheet":"Receitas","range":"A2:D7","group_column":"B","value_column":"D"},{"label":"Pago","file":"Pagamentos.xlsx","sheet":"Pagamentos","range":"A5:D10","group_column":"A","value_column":"D"}]}]}},{"id":"review","type":"review","label":"Revisão","x":640,"y":260,"config":{}}],"edges":[{"from":"start","to":"dashboard","port":"out"},{"from":"dashboard","to":"review","port":"out"}]});$('fit').click();}};

let pdfDoc=null,pdfBusy=false,pdfPath='',pdfMaps=[],pdfStage=1,pdfRecognized=[],pdfDocuments=new Map(),pdfChecked=null;
function pdfStatus(t,bad=false){$('pdfAIStatus').textContent=pdfStage===2?t:'';$('pdfStatus').textContent=t;$('pdfStatus').classList.toggle('error',bad);$('pdfProgressHint').textContent=t;if(bad&&pdfStage===2)$('pdfAIStatus').textContent=t;}
function pdfCellValid(v){
 const m=/^([A-Z]{1,3})([1-9]\d{0,6})$/.exec(v);
 if(!m)return false;
 return [...m[1]].reduce((n,x)=>n*26+x.charCodeAt(0)-64,0)<=16384&&Number(m[2])<=1048576;
}
function pdfMapValid(m){return !!(m&&inventory.some(f=>!f.error&&f.file===m.file&&f.sheets?.some(s=>s.name===m.sheet))&&pdfCellValid(m.cell)&&['text','money','date'].includes(m.selection.type));}
function pdfFieldKey(doc,f){return JSON.stringify([doc.file,doc.sha256,f.page,f.line,f.value]);}
function pdfOperations(){return pdfMaps.map(({field,...m})=>({op:'pdf_transfer',...m}));}
function pdfSignature(){return JSON.stringify([pdfPath,pdfOperations()]);}
function pdfProgress(){
 if(pdfChecked&&pdfChecked.signature!==pdfSignature()){pdfChecked=null;$('pdfCheckPanel').hidden=true;$('pdfCheckConsent').checked=false;}
 const mappedDocs=new Set(pdfMaps.map(m=>m.pdf));
 const docBox=$('pdfDocuments');const docList=[...new Set([...pdfDocuments.keys(),...mappedDocs])];
 docBox.replaceChildren();
 for(const file of docList){const maps=pdfMaps.filter(m=>m.pdf===file);const n=new Set(maps.map(m=>pdfFieldKey({file:m.pdf,sha256:m.sha256},m.selection))).size;const recognized=pdfDocuments.get(file);docBox.append(el('p',file+' · '+n+' campo(s) selecionado(s)'+(recognized!==undefined?' / '+recognized+' reconhecido(s)':'')));}
 if(!docList.length)docBox.append(el('p','Nenhum PDF reconhecido ainda.'));
 const sel=$('pdfSuggestDoc'),prior=sel.value;const items=[...mappedDocs].map(x=>[x,x]);if(JSON.stringify([...sel.options].map(o=>o.value))!==JSON.stringify(items.map(x=>x[0])))options(sel,items,prior);
 $('pdfSelectAll').disabled=pdfBusy||!pdfDoc||!pdfRecognized.length;
 $('pdfAnother').disabled=pdfBusy;
 $('pdfSuggest').disabled=pdfBusy||!pdfMaps.length;
 for(const k of ['pdfSuggestDoc','pdfSuggestFile','pdfSuggestSheet','pdfSuggestRow'])$(k).disabled=pdfBusy;
 $('pdfMappingDocuments').textContent=mappedDocs.size+' PDF(s) selecionado(s) · '+new Set(pdfMaps.filter(m=>m.file).map(m=>m.file)).size+' arquivo(s) Excel · '+pdfMaps.length+' transferência(s).';

 const ready=pdfMaps.filter(pdfMapValid).length,dupes=new Set(pdfMaps.map(m=>JSON.stringify([m.file,m.sheet,m.cell]))).size!==pdfMaps.length,tooMany=new Set(pdfMaps.filter(m=>m.file).map(m=>m.file)).size>2;
 const counts=new Map();for(const m of pdfMaps){const key=pdfFieldKey({file:m.pdf,sha256:m.sha256},m.selection);counts.set(key,(counts.get(key)||0)+1);}
 for(const card of $('pdfFields').querySelectorAll('[data-pdf-field-key]')){const n=counts.get(card.dataset.pdfFieldKey)||0;card.classList.toggle('pdfSelected',n>0);const btn=card.querySelector('button');const label=n?'Mapear novamente':'Mapear';if(btn.textContent!==label)btn.textContent=label;const indicator=card.querySelector('.pdfSelectedCount');const msg=n?n+' destino(s) selecionado(s)':'';if(indicator.textContent!==msg)indicator.textContent=msg;}
 $('pdfDocStat').textContent=pdfDoc?'Reconhecido':'Aguardando';
 $('pdfFieldStat').textContent=String(pdfRecognized.length);$('pdfReadyStat').textContent=ready+'/'+pdfMaps.length;
 $('pdfProgressText').textContent=pdfMaps.length?ready+' de '+pdfMaps.length+' destinos prontos':'Nenhum campo selecionado';
 $('pdfProgressHint').textContent=tooMany?'Use até dois arquivos Excel.':dupes&&ready===pdfMaps.length?'Há células de destino repetidas.':pdfStage===1?'Reconheça um documento ou volte aos destinos já selecionados.':pdfStage===2?'Clique em Mapear nos campos desejados.':ready!==pdfMaps.length?'Complete os campos pendentes.':'O fluxo será simulado antes de exportar.';
 $('pdfMapStatus').textContent=tooMany?'Limite de dois arquivos Excel.':dupes&&ready===pdfMaps.length?'Cada célula de destino deve ser única.':ready+' de '+pdfMaps.length+' destinos configurados.';
 const readyToCheck=!pdfBusy&&pdfStage===3&&pdfMaps.length>0&&ready===pdfMaps.length&&!dupes&&!tooMany&&pdfPath===$('path').value.trim();
 $('pdfCheck').disabled=!readyToCheck;
 $('pdfApply').disabled=!readyToCheck||!pdfChecked||pdfChecked.blocked>0||(pdfChecked.review>0&&!$('pdfCheckConsent').checked);
 $('pdfClearMappings').disabled=pdfBusy||!pdfMaps.length;
 $('pdfNext').hidden=pdfStage!==2;$('pdfNext').disabled=pdfBusy||!pdfMaps.length;
 $('pdfApply').hidden=pdfStage!==3;$('pdfBack').hidden=pdfStage===1;$('pdfBack').disabled=pdfBusy;
 for(const [i,k] of ['pdfStepDocument','pdfStepFields','pdfStepMapping'].entries()){
  const n=$(k);n.disabled=pdfBusy||(i===1&&!pdfDoc)||(i===2&&!pdfMaps.length);
  if(i+1===pdfStage)n.setAttribute('aria-current','step');else n.removeAttribute('aria-current');
 }
 [...$('pdfMappings').querySelectorAll('.pdfMap')].forEach((card,i)=>{
  const valid=pdfMapValid(pdfMaps[i]);card.classList.toggle('pdfPending',!valid);
  card.querySelector('.pdfMapState').textContent=valid?'Destino configurado':'Complete arquivo, aba e célula';
 });
}
function pdfStageTo(stage){
 if(stage===2&&!pdfDoc||stage===3&&!pdfMaps.length)stage=1;
 pdfStage=stage;
 for(const [i,k] of ['pdfDocumentPanel','pdfFieldsPanel','pdfMappingPanel'].entries())$(k).hidden=i+1!==stage;
 $('pdfDialog').querySelector('.pdfWizardBody').scrollTop=0;pdfProgress();
}
function pdfSync(){
 for(const k of ['pdfFile','pdfBackend','pdfAnalyze','pdfAI','pdfModel','pdfPrompt','pdfConsent'])$(k).disabled=pdfBusy;
 $('pdfAI').disabled=pdfBusy||!pdfDoc;
 pdfProgress();
 for(const b of $('pdfDialog').querySelectorAll('#pdfText button,#pdfFields button,#pdfMappings button,#pdfMappings input,#pdfMappings select'))b.disabled=pdfBusy;
}
function pdfClearDoc(){$('pdfAIStatus').textContent='';pdfDoc=null;pdfRecognized=[];pdfStageTo(1);$('pdfConsent').checked=false;$('pdfText').replaceChildren();$('pdfFields').replaceChildren();pdfSync();}
function pdfRenderMaps(){
 const box=$('pdfMappings');box.replaceChildren();
 for(const [i,m] of pdfMaps.entries()){
  const section=el('section',undefined,'pdfMap'),head=el('div',undefined,'dashboardSourceHead');
  const del=el('button','Remover');del.onclick=()=>{pdfMaps.splice(i,1);pdfRenderMaps();};
  head.append(el('strong',m.field.replaceAll('_',' ')),del);section.append(head,el('p',m.selection.value,'pdfValue'),el('small',m.pdf+' · página '+m.selection.page+' · linha '+m.selection.line),el('p','','pdfMapState'));const controls=el('div',undefined,'pdfMapControls');section.append(controls);
  const field=(label,kind,opts,value,fn)=>{const wrap=el('label',label),input=el(kind);if(opts)options(input,opts,value);else input.value=value||'';input.dataset.help=({'Arquivo de destino':'Planilha Excel que receberá o valor.','Aba':'Página da planilha onde o campo será preenchido.','Célula de destino':'Endereço exato, por exemplo A2 (coluna A, linha 2). Precisa estar vazio.','Tipo do dado':'Texto preserva zeros à esquerda; moeda e data são convertidas para tipos reais do Excel.'})[label];input.oninput=()=>{fn(input.value);pdfProgress();};wrap.append(input);controls.append(wrap);return input;};
  const files=inventory.filter(f=>!f.error&&f.sheets?.length);
  field('Arquivo de destino','select',[['','Selecione'],...files.map(f=>[f.file,f.file])],m.file,v=>{m.file=v;m.sheet='';m.cell='';pdfRenderMaps();});
  field('Aba','select',[['','Selecione'],...(files.find(f=>f.file===m.file)?.sheets||[]).map(s=>[s.name,s.name])],m.sheet,v=>{if(m.sheet!==v)m.cell='';m.sheet=v;pdfRenderMaps();});
  const address=field('Célula de destino','input',null,m.cell,v=>m.cell=v.trim().toUpperCase());
  const addressLabel=address.closest('label'),addressBox=el('div',undefined,'pdfCellChooser'),pick=el('button',undefined,'pdfCellPick');
  const glyph=svg('svg',{viewBox:'0 0 24 24',width:'19',height:'19',fill:'none',stroke:'currentColor','stroke-width':'1.7','stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':'true'});glyph.append(svg('rect',{x:3,y:3,width:18,height:18,rx:2}),svg('path',{d:'M3 9h18M9 3v18M15 9v12M9 15h12'}),svg('path',{d:'M12 12h6v6h-6z',fill:'currentColor',stroke:'none',opacity:'.2'}));pick.append(glyph);
  pick.type='button';pick.title='Selecionar célula na planilha';pick.setAttribute('aria-label','Selecionar célula na planilha');
  addressLabel.before(addressBox);addressBox.append(addressLabel,pick);pick.onclick=()=>openCellPicker(m,address);
  field('Tipo do dado','select',[['text','Texto / identificador'],['money','Valor monetário pt-BR'],['date','Data DD/MM/AAAA']],m.selection.type,v=>m.selection.type=v);
  box.append(section);
 }
 pdfSync();
}
function pdfAdd(f){
 if(pdfBusy||!pdfDoc||pdfMaps.length>=100)return;
 const previous=pdfMaps.filter(m=>m.pdf===pdfDoc.file).at(-1);
 pdfMaps.push({field:f.field||'Linha selecionada',pdf:pdfDoc.file,sha256:pdfDoc.sha256,backend:$('pdfBackend').value,file:previous?.file||'',sheet:previous?.sheet||'',cell:'',selection:{page:f.page,line:f.line,value:f.value,type:['valor_total','valor_pago','valor_a_pagar'].includes(f.field)?'money':['data_emissao','data_pagamento','vencimento'].includes(f.field)?'date':'text'}});
 pdfRenderMaps();
}
function pdfRenderFields(fields,append=false){
 const box=$('pdfFields');if(!append){box.replaceChildren();pdfRecognized=[];}pdfRecognized.push(...fields);
 if(!fields.length)box.append(el('p','Nenhum campo explícito encontrado. Selecione uma linha ou use o Gemini.'));
 for(const f of fields){const card=el('div',undefined,'pdfField'),b=el('button','Mapear');card.dataset.pdfFieldKey=pdfFieldKey(pdfDoc,f);b.onclick=()=>pdfAdd(f);card.append(el('strong',f.field.replaceAll('_',' ')),el('p',f.value,'pdfValue'),el('small','Página '+f.page+' · linha '+f.line+' · '+f.method),el('p',f.evidence),b,el('small','','pdfSelectedCount'));box.append(card);}
}
$('pdfOpen').onclick=async()=>{
 if(running||scanning||pdfBusy)return;
 if(!inventory.some(f=>!f.error&&f.sheets?.length)){alert('Importe os PDFs junto das planilhas e inventarie a pasta.');return;}
 $('pdfModel').value=$('pdfModel').value||$('chatModel').value||'';const path=$('path').value.trim();if(pdfPath!==path){pdfMaps=[];pdfDocuments.clear();pdfChecked=null;$('pdfCheckPanel').hidden=true;$('pdfCheckConsent').checked=false;pdfPath=path;}const sf=$('pdfSuggestFile');options(sf,[['','Selecione'],...inventory.filter(f=>!f.error&&f.sheets?.length).map(f=>[f.file,f.file])],sf.value);pdfSuggestSheets();pdfClearDoc();pdfRenderMaps();
 $('pdfDialog').showModal();pdfBusy=true;pdfSync();pdfStatus('Localizando PDFs…');
 try{const d=await api('pdf_list',{path});options($('pdfFile'),d.files.map(f=>[f.file,f.file]));pdfStatus(d.files.length?d.files.length+' PDF(s) encontrado(s).':'Nenhum PDF na pasta. Importe a pasta com PDFs e XLSX juntos.');}
 catch(e){pdfStatus(e.message,true);}finally{pdfBusy=false;pdfSync();}
};
$('pdfClose').onclick=()=>$('pdfDialog').close();
$('pdfStepDocument').onclick=()=>pdfStageTo(1);
$('pdfStepFields').onclick=()=>pdfStageTo(2);
$('pdfStepMapping').onclick=()=>pdfStageTo(3);
$('pdfBack').onclick=()=>pdfStageTo(pdfStage===3&&pdfDoc?2:1);
$('pdfNext').onclick=()=>{pdfStageTo(3);$('pdfMappings').querySelector('select')?.focus();};
$('pdfClearMappings').onclick=()=>{if(pdfBusy||!confirm('Remover todos os campos selecionados?'))return;pdfMaps=[];pdfRenderMaps();pdfStageTo(pdfDoc?2:1);};
for(const k of ['pdfFile','pdfBackend'])$(k).addEventListener('change',pdfClearDoc);
$('pdfAnalyze').onclick=async()=>{
 if(pdfBusy||!$('pdfFile').value)return;pdfClearDoc();pdfBusy=true;pdfSync();pdfStatus('Extraindo texto…');
 try{const d=await api('pdf_analyze',{path:pdfPath,file:$('pdfFile').value,backend:$('pdfBackend').value});if(!$('pdfDialog').open)return;pdfDoc=d;
  const box=$('pdfText');
  for(const p of d.pages){box.append(el('h3','Página '+p.page+' · '+p.method));for(const l of p.lines){const row=el('div',undefined,'pdfLine'),b=el('button','+');b.title='Mapear trecho desta linha';b.onclick=()=>{const v=prompt('Selecione o trecho literal que deseja copiar:',l.text);if(v&&l.text.includes(v))pdfAdd({page:p.page,line:l.line,value:v,field:'Trecho',method:p.method});};row.append(el('small',String(l.line)),el('span',l.text),b);box.append(row);}}
  pdfRenderFields(d.fields);pdfDocuments.set(d.file,pdfRecognized.length);pdfStageTo(2);pdfStatus(d.fields.length+' campo(s) explícito(s). '+(d.pages.some(p=>p.method==='ocr_required')?'Há páginas sem camada textual: instale OCR.':'Confira antes de mapear.'));
 }catch(e){pdfStatus(e.message,true);}finally{pdfBusy=false;pdfSync();}
};
$('pdfAI').onclick=async()=>{
 if(pdfBusy||!pdfDoc)return;if(!$('pdfConsent').checked||!$('pdfModel').value.trim()){pdfStatus('Informe o modelo e autorize o envio do texto.',true);return;}
 pdfBusy=true;pdfSync();pdfStatus('Gemini analisando o documento…');
 try{const d=await api('pdf_ai',{path:pdfPath,file:pdfDoc.file,sha256:pdfDoc.sha256,backend:$('pdfBackend').value,provider:'gemini',model:$('pdfModel').value.trim(),prompt:$('pdfPrompt').value,consent:true});if($('pdfDialog').open){pdfRenderFields(d.fields,true);pdfDocuments.set(pdfDoc.file,pdfRecognized.length);pdfStatus('Campos IA com evidência literal verificada. Revise a interpretação.');}}
 catch(e){pdfStatus(e.message,true);}finally{$('pdfConsent').checked=false;pdfBusy=false;pdfSync();}
};
function pdfSuggestSheets(){
 const file=$('pdfSuggestFile').value;options($('pdfSuggestSheet'),[['','Selecione'],...(inventory.find(f=>f.file===file)?.sheets||[]).map(s=>[s.name,s.name])]);
}
$('pdfSuggestFile').onchange=pdfSuggestSheets;
$('pdfSelectAll').onclick=()=>{
 if(pdfBusy||!pdfDoc)return;
 const existing=new Set(pdfMaps.map(m=>pdfFieldKey({file:m.pdf,sha256:m.sha256},m.selection)));
 for(const f of pdfRecognized){const key=pdfFieldKey(pdfDoc,f);if(!existing.has(key)&&pdfMaps.length<100){pdfAdd(f);existing.add(key);}}
 pdfProgress();
};
$('pdfAnother').onclick=()=>pdfStageTo(1);
$('pdfSuggest').onclick=async()=>{
 if(pdfBusy)return;
 const file=$('pdfSuggestFile').value,sheet=$('pdfSuggestSheet').value,row=Number($('pdfSuggestRow').value),doc=$('pdfSuggestDoc').value;
 const candidates=pdfMaps.filter(m=>m.pdf===doc&&!m.cell&&(!m.file||m.file===file)&&(!m.sheet||m.sheet===sheet));
 if(!file||!sheet||!Number.isInteger(row)||row<2||!candidates.length){$('pdfSuggestStatus').textContent='Escolha PDF, arquivo, aba e linha. É necessário haver campos sem célula e sem outro destino definido.';return;}
 pdfBusy=true;pdfSync();$('pdfSuggestStatus').textContent='Conferindo cabeçalhos…';
 try{
  const d=await api('pdf_suggest',{path:pdfPath,file,sheet,row,fields:candidates.map(m=>m.field),reserved:pdfMaps.filter(m=>m.file===file&&m.sheet===sheet&&m.cell).map(m=>m.cell)});
  if(!$('pdfDialog').open)return;
  let count=0;const notes=[];
  d.suggestions.forEach((suggestion,i)=>{const m=candidates[i];if(suggestion.cell){m.file=file;m.sheet=sheet;m.cell=suggestion.cell;m.selection.type=suggestion.type;count++;}else notes.push(m.field+': '+suggestion.reason);});
  pdfRenderMaps();$('pdfSuggestStatus').textContent=count+' destino(s) sugerido(s). '+notes.join(' · ');
 }catch(err){$('pdfSuggestStatus').textContent=err.message;}finally{pdfBusy=false;pdfSync();}
};
$('pdfCheckConsent').onchange=pdfProgress;
$('pdfCheck').onclick=async()=>{
 if($('pdfCheck').disabled)return;
 const signature=pdfSignature();pdfChecked=null;$('pdfCheckPanel').hidden=true;$('pdfCheckConsent').checked=false;pdfBusy=true;pdfSync();
 try{
  const d=await api('pdf_preflight',{path:pdfPath,operations:pdfOperations()});
  if(!$('pdfDialog').open||signature!==pdfSignature())return;
  pdfChecked={...d,signature};$('pdfCheckPanel').hidden=false;
  $('pdfCheckSummary').textContent=d.documents+' PDF(s) · '+d.files+' Excel · '+d.rows.length+' transferências · '+d.blocked+' bloqueadas · '+d.review+' para revisão manual.';
  const table=el('table'),head=el('tr');for(const v of ['PDF / campo','Valor','Excel / célula','Cabeçalho','Validação'])head.append(el('th',v));table.append(head);
  for(const x of d.rows){const tr=el('tr');for(const v of [x.pdf+' / '+(x.field||'Trecho'),x.value,x.file+' / '+x.sheet+'!'+x.cell,x.header||'Não identificado',x.status==='matched'?'Compatível':[...x.errors,...x.warnings].join(' ')])tr.append(el('td',v));tr.className='smart-'+x.status;table.append(tr);}
  $('pdfCheckTable').replaceChildren(table);const summary=$('pdfCheckDocuments');summary.replaceChildren();
  for(const file of new Set([...pdfDocuments.keys(),...pdfMaps.map(m=>m.pdf)])){const count=pdfMaps.filter(m=>m.pdf===file).length;summary.append(el('p',file+' · '+count+' transferência(s)'+(pdfDocuments.has(file)?' · '+pdfDocuments.get(file)+' campos reconhecidos':'')));}
  $('pdfCheckConsentLabel').hidden=!d.review;
  $('pdfCheckPanel').scrollIntoView({block:'nearest'});
 }catch(err){$('pdfSuggestStatus').textContent=err.message;alert('Não foi possível conferir a transferência: '+err.message);}finally{pdfBusy=false;pdfSync();}
};
$('pdfApply').onclick=()=>{
 if($('pdfApply').disabled||pdfBusy||!pdfMaps.length||pdfPath!==$('path').value.trim())return;
 const ops=pdfOperations(),dest=ops.map(m=>m.file+'|'+m.sheet+'|'+m.cell);
 if(pdfMaps.some(m=>!pdfMapValid(m))||new Set(dest).size!==dest.length||new Set(ops.map(m=>m.file)).size>2){$('pdfMapStatus').textContent='Informe destinos válidos e distintos em até dois arquivos Excel.';return;}
 if(!confirm('Carregar mapeamento no editor? A simulação verificará as evidências e células vazias.'))return;
 reset({version:1,name:'Transferência PDF → Excel',nodes:[{id:'start',type:'trigger',label:'Início',x:60,y:260,config:{}},{id:'pdf',type:'operation',label:'Transferir campos PDF',x:350,y:260,config:{operations:ops}},{id:'review',type:'review',label:'Revisão',x:640,y:260,config:{}}],edges:[{from:'start',to:'pdf',port:'out'},{from:'pdf',to:'review',port:'out'}]});$('pdfDialog').close();pdfMaps=[];pdfDocuments.clear();pdfChecked=null;$('pdfCheckPanel').hidden=true;$('pdfCheckConsent').checked=false;pdfClearDoc();pdfRenderMaps();$('fit').click();
};

let scheduleBusy=false;
const scheduleFmt=v=>new Date(v).toLocaleString('pt-BR',{timeZone:'America/Sao_Paulo'});
function scheduleFields(){const f=$('scheduleFrequency').value;$('scheduleWeekLabel').hidden=f!=='weekly';$('scheduleDayLabel').hidden=f!=='monthly';}
$('scheduleFrequency').onchange=scheduleFields;
function scheduleLock(b){scheduleBusy=b;$('scheduleSave').disabled=b;$('scheduleRefresh').disabled=b;for(const x of $('scheduleList').querySelectorAll('button'))x.disabled=b;for(const x of $('scheduleActive').querySelectorAll('button'))x.disabled=b;}
async function scheduleLoad(){
 if(scheduleBusy)return;scheduleLock(true);
 try{
  const d=await api('schedule_list');const list=$('scheduleList');list.replaceChildren();
  for(const s of d.schedules){const item=el('section',undefined,'scheduleItem'),head=el('div',undefined,'dashboardSourceHead'),toggle=el('button',s.enabled?'Pausar':'Ativar'),del=el('button','Excluir');
   head.append(el('strong',s.name),el('span',s.enabled?'Ativo':'Pausado'));item.append(head,el('p',s.spec.frequency==='daily'?'Diária':s.spec.frequency==='weekly'?'Semanal':'Mensal'),el('p','Próxima: '+scheduleFmt(s.due)),el('small',s.last||'Ainda não executado'));
   toggle.onclick=async()=>{try{await api('schedule_toggle',{schedule:s.id,enabled:!s.enabled});await scheduleLoad();}catch(e){$('scheduleStatus').textContent=e.message;}};
   del.onclick=async()=>{if(confirm('Excluir este agendamento?')){try{await api('schedule_delete',{schedule:s.id});await scheduleLoad();}catch(e){$('scheduleStatus').textContent=e.message;}}};item.append(toggle,del);list.append(item);}
  if(!d.schedules.length)list.append(el('p','Nenhum agendamento criado.'));
  const active=$('scheduleActive');active.replaceChildren();
  if(d.active){const box=el('section',undefined,'scheduleItem');box.append(el('strong','Execução agendada · '+d.active.name),el('p',d.active.phase));const open=el('button','Acompanhar / revisar','primary');open.onclick=()=>scheduleAttach(d.active.id);box.append(open);
   if(d.active.status!=='running'){const discard=el('button','Descartar resultado');discard.onclick=async()=>{if(confirm('Descartar este resultado sem aplicar?')){try{await api('schedule_discard',{id:d.active.id});await scheduleLoad();}catch(e){$('scheduleStatus').textContent=e.message;}}};box.append(discard);}active.append(box);}
  $('scheduleStatus').textContent='Lista atualizada. Resultados permanecem em memória até exportação, descarte ou reinício.';
 }catch(e){$('scheduleStatus').textContent=e.message;}finally{scheduleLock(false);}
}
$('scheduleOpen').onclick=()=>{if(running||scanning||!token)return;$('scheduleScope').textContent='Fluxo atual: '+graph.name+' · '+($('path').value||'sem pasta');scheduleFields();$('scheduleDialog').showModal();scheduleLoad();};
$('scheduleClose').onclick=()=>$('scheduleDialog').close();
$('scheduleRefresh').onclick=scheduleLoad;
$('scheduleSave').onclick=async()=>{
 if(scheduleBusy||running||scanning)return;
 if(!confirm('Agendar uma cópia do fluxo atual? A execução será apenas uma simulação, sem gravar originais.'))return;
 scheduleLock(true);
 try{await api('schedule_save',{path:$('path').value.trim(),graph,spec:{frequency:$('scheduleFrequency').value,time:$('scheduleTime').value,weekday:Number($('scheduleWeek').value),day:Number($('scheduleDay').value)}});}
 catch(e){$('scheduleStatus').textContent=e.message;scheduleLock(false);return;}
 scheduleLock(false);scheduleLoad();
};
async function scheduleAttach(id){
 if(running||scanning||scheduleBusy)return;if(!confirm('Carregar o fluxo agendado no editor?'))return;scheduleLock(true);
 try{
  const d=await api('schedule_attach',{id});$('scheduleDialog').close();$('path').value=d.path;inventory=d.inventory||[];$('inventoryText').textContent=inventory.length+' arquivo(s) identificado(s).';$('inventory').replaceChildren(...inventory.map(f=>el('div',f.file+' · '+(f.error||f.sheets.map(s=>s.name).join(', ')))));reset(d.graph);runId=d.id;running=true;sync();
  let status;do{status=await api('status',{id});states=status.nodes;executionState=status;renderExecution();draw();logs(status);message(status.phase);if(status.status==='running')await new Promise(r=>setTimeout(r,800));}while(status.status==='running');
  if(status.status==='review'){result=status;showReview();}else message(status.error||status.phase,status.status==='error');
 }catch(e){message(e.message,true);}finally{running=false;sync();renderExecution();scheduleLock(false);}
}

let ocrBusy=false,ocrReady=false,ocrDoc=null,ocrGeneration=0;
function ocrSync(){$('ocrStart').disabled=ocrBusy||!ocrReady||!$('ocrFile').files.length;$('ocrFile').disabled=ocrBusy;$('ocrEngine').disabled=ocrBusy;$('ocrCheck').disabled=ocrBusy;$('ocrCopy').disabled=!ocrDoc;$('ocrDownload').disabled=!ocrDoc;}
function ocrReset(){ocrDoc=null;$('ocrResults').hidden=true;$('ocrStatus').textContent='';$('ocrStatus').classList.remove('error');ocrSync();}
async function ocrCheck(){
 if(ocrBusy)return;ocrBusy=true;ocrSync();$('ocrEngineStatus').textContent='Verificando instalação…';
 try{const s=await api('ocr_status');ocrReady=s.installed&&s.ready;const engines=s.engine_status?.studio_engines||[];for(const o of $('ocrEngine').options)o.disabled=o.value!=='auto'&&!engines.some(e=>e.id===o.value&&e.available===true);if($('ocrEngine').selectedOptions[0]?.disabled)$('ocrEngine').value='auto';$('ocrEngineStatus').textContent=s.detail;$('ocrEngineDetails').textContent=s.engine_status?JSON.stringify(s.engine_status,null,2):'bash scripts/install-pdfcraft.sh';}
 catch(e){ocrReady=false;$('ocrEngineStatus').textContent=e.message;}finally{ocrBusy=false;ocrSync();}
}
$('ocrOpen').onclick=()=>{if(running||scanning||ocrBusy||!token)return;$('ocrDialog').showModal();ocrCheck();};
$('ocrClose').onclick=()=>$('ocrDialog').close();
$('ocrCheck').onclick=ocrCheck;
$('ocrFile').onchange=()=>{ocrGeneration++;ocrReset();};
$('ocrEngine').onchange=()=>{ocrGeneration++;ocrReset();};
function ocrConfidence(v){return v===null||v===undefined?'Desconhecida':v.toLocaleString('pt-BR',{maximumFractionDigits:1})+'%';}
function ocrRenderText(){
 const p=ocrDoc?.pages.find(p=>String(p.page)===$('ocrPage').value);const box=$('ocrText');box.replaceChildren();if(!p)return;
 if(!p.lines.length)box.append(el('p','Nenhum texto reconhecido nesta página. '+(p.skipped||'')));
 for(const l of p.lines){const row=el('div',undefined,'ocrLine');row.append(el('small',String(l.line)));const content=el('div');if(!l.words.length){const span=el('span',l.text);span.style.whiteSpace='pre-wrap';content.append(span);}for(const w of l.words){const span=el('span',w.text+' ');span.title=ocrConfidence(w.confidence)+' · '+w.source;span.className=w.confidence==null?'ocrUnknown':w.confidence<70?'ocrLow':w.confidence<90?'ocrMedium':'ocrHigh';content.append(span);}row.append(content,el('small',ocrConfidence(l.confidence)));box.append(row);}if(p.unlocated_words?.length){box.append(el('h3','Texto sem posição válida — conferir separadamente'),el('p',p.unlocated_words.join(' ')));}
}
function ocrTab(text){$('ocrFieldsPanel').hidden=text;$('ocrTextPanel').hidden=!text;$('ocrTabFields').classList.toggle('primary',!text);$('ocrTabText').classList.toggle('primary',text);}
$('ocrTabFields').onclick=()=>ocrTab(false);$('ocrTabText').onclick=()=>ocrTab(true);$('ocrPage').onchange=ocrRenderText;
function ocrRender(d){
 const metrics=$('ocrMetrics');metrics.replaceChildren();for(const [label,k] of [['Páginas','pages'],['Palavras','words'],['Campos','fields'],['Valores possíveis','amounts'],['Linhas de baixa confiança','suspect_lines'],['Linhas sem confiança informada','unknown_lines']]){const item=el('div');item.append(el('strong',String(d.summary[k])),el('small',label));metrics.append(item);}
 const fields=$('ocrFields');fields.replaceChildren();for(const f of d.fields){const box=el('div',undefined,'pdfField');box.append(el('strong',f.field.replaceAll('_',' ')),el('p',f.value),el('small','P. '+f.page+' · linha '+f.line+' · confiança '+ocrConfidence(f.confidence)),el('p',f.evidence),el('small',f.association||''));fields.append(box);}
 if(!d.fields.length)fields.append(el('p','Nenhum rótulo conhecido identificado. Consulte os valores possíveis e o texto integral.'));
 const t=el('table'),head=el('tr');for(const v of ['Valor literal','Página / linha','Confiança','Evidência'])head.append(el('th',v));t.append(head);
 for(const a of d.amounts){const tr=el('tr');for(const v of [a.value,a.page+' / '+a.line,ocrConfidence(a.confidence),a.evidence+(a.spacing_review?' · espaçamento OCR: conferir':'')])tr.append(el('td',v));t.append(tr);}
 $('ocrAmounts').replaceChildren(t);if(!d.amounts.length)$('ocrAmounts').append(el('p','Nenhum valor no formato monetário brasileiro identificado.'));
 options($('ocrPage'),d.pages.map(p=>[String(p.page),'Página '+p.page]));ocrRenderText();ocrTab(false);$('ocrResults').hidden=false;
}
$('ocrStart').onclick=async()=>{
 if(ocrBusy||!ocrReady||!$('ocrFile').files.length)return;ocrReset();const version=++ocrGeneration,file=$('ocrFile').files[0];if(file.size>20*1024*1024){$('ocrStatus').textContent='PDF acima de 20 MB.';return;}
 ocrBusy=true;ocrSync();$('ocrStatus').textContent='PDFCraft está renderizando e reconhecendo as páginas…';
 try{const body=new FormData();body.append('file',file);body.append('engine',$('ocrEngine').value);const res=await fetch('/api/studio/ocr',{method:'POST',headers:{'X-Local-Token':token},body});const data=await res.json();if(!res.ok)throw Error(data.error||'Falha no reconhecimento.');if(version!==ocrGeneration)return;ocrDoc=data;ocrRender(data);$('ocrStatus').textContent='Reconhecimento concluído ('+(data.engine==='text'?'Camada textual do PDF':data.engine==='tesseract'?'PDFCraft + Tesseract português':'PDFCraft OCRS Rust')+'): '+data.file+(data.summary.empty_pages.length?' · páginas sem texto: '+data.summary.empty_pages.join(', '):'')+(data.summary.unlocated_words?' · '+data.summary.unlocated_words+' palavra(s) sem posição, preservadas separadamente':'')+(data.summary.discarded_words?' · '+data.summary.discarded_words+' registro(s) OCR inválido(s) descartado(s)':'')+(data.engine==='text'?' · imagens e texto não incorporado podem exigir OCR explícito':'')+'. Confira os dados antes de utilizar.';}
 catch(e){$('ocrStatus').textContent=e.message;$('ocrStatus').classList.add('error');}finally{ocrBusy=false;ocrSync();}
};
$('ocrDownload').onclick=()=>{if(!ocrDoc)return;const url=URL.createObjectURL(new Blob([JSON.stringify(ocrDoc,null,2)],{type:'application/json'}));const a=el('a');a.href=url;a.download='ocr-relatorio.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
$('ocrCopy').onclick=async()=>{if(!ocrDoc)return;try{await navigator.clipboard.writeText(ocrDoc.pages.map(p=>'Página '+p.page+'\n'+p.lines.map(l=>l.text).join('\n')).join('\n\n'));$('ocrStatus').textContent='Texto copiado.';}catch(e){$('ocrStatus').textContent='Não foi possível acessar a área de transferência. Exporte o JSON.';}};

let scanBusy=false,scanFile=null,scanOriginal=null,scanTreated=null,scanPoints=[],scanQueue=[],scanBitmap=null;
const scanSettings=['scannerCrop','scannerRotate','scannerMode','scannerContrast','scannerSharpness','scannerDeskew','scannerDenoise'];
function scanStatus(t,bad=false){$('scannerStatus').textContent=t;$('scannerStatus').classList.toggle('error',bad);}
function scanSync(){
 for(const k of ['scannerFile','scannerCamera','scannerPage','scannerLoad',...scanSettings,'scannerCorners','scannerTreat','scannerSearchable','scannerClear'])$(k).disabled=scanBusy;
 $('scannerLoad').disabled=scanBusy||!scanFile;
 $('scannerTreat').disabled=scanBusy||!scanOriginal||($('scannerCrop').value==='manual'&&scanPoints.length!==4);
 $('scannerAdd').disabled=scanBusy||!scanTreated||scanQueue.length>=10;
 $('scannerPNG').disabled=scanBusy||!scanTreated;
 $('scannerExport').disabled=scanBusy||!scanQueue.length;
 $('scannerOCR').disabled=scanBusy||!scanQueue.length||ocrBusy;
 for(const b of $('scannerPages').querySelectorAll('button'))b.disabled=scanBusy;
}
function scanDrawOriginal(){
 const canvas=$('scannerOriginal');if(!scanBitmap)return;
 canvas.width=scanBitmap.width;canvas.height=scanBitmap.height;
 const c=canvas.getContext('2d');c.drawImage(scanBitmap,0,0);
 const size=Math.max(3,canvas.width/120);c.strokeStyle='#5654d9';c.fillStyle='#5654d9';c.lineWidth=size/2;
 if(scanPoints.length){c.beginPath();scanPoints.forEach(([x,y],i)=>{if(i)c.lineTo(x*canvas.width,y*canvas.height);else c.moveTo(x*canvas.width,y*canvas.height);});if(scanPoints.length===4)c.closePath();c.stroke();for(const [x,y] of scanPoints){c.beginPath();c.arc(x*canvas.width,y*canvas.height,size,0,Math.PI*2);c.fill();}}
 $('scannerCornerStatus').textContent=$('scannerCrop').value==='manual'?'Cantos marcados: '+scanPoints.length+'/4. Clique em sentido horário.':scanPoints.length===4?'Bordas detectadas — confira o recorte.':'Selecione recorte manual para marcar cantos.';
}
function scanInvalidate(){scanTreated=null;$('scannerTreated').width=1;$('scannerTreated').height=1;$('scannerMeta').textContent='Aplique o tratamento para gerar uma nova prévia.';scanSync();}
function scanResetPage(){scanOriginal=null;scanPoints=[];if(scanBitmap){scanBitmap.close();scanBitmap=null;}$('scannerEditor').hidden=true;scanInvalidate();}
function scanRenderQueue(){
 const box=$('scannerPages');box.replaceChildren();
 scanQueue.forEach((p,i)=>{const item=el('div',undefined,'scannerPageItem'),label=el('span',(i+1)+' · '+p.name),up=el('button','↑'),down=el('button','↓'),remove=el('button','Remover');
 up.title='Subir página';down.title='Descer página';up.onclick=()=>{if(i>0){[scanQueue[i-1],scanQueue[i]]=[scanQueue[i],scanQueue[i-1]];scanRenderQueue();}};down.onclick=()=>{if(i+1<scanQueue.length){[scanQueue[i+1],scanQueue[i]]=[scanQueue[i],scanQueue[i+1]];scanRenderQueue();}};remove.onclick=()=>{scanQueue.splice(i,1);scanRenderQueue();};item.append(label,up,down,remove);box.append(item);});
 if(!scanQueue.length)box.append(el('p','Nenhuma página adicionada.'));scanSync();
}
function scanOpen(searchable=false){if(running||scanning||scanBusy||!token)return;$('scannerSearchable').checked=searchable;$('scannerDialog').showModal();scanRenderQueue();}
$('scannerOpen').onclick=()=>scanOpen(false);$('searchableOpen').onclick=()=>scanOpen(true);$('scannerClose').onclick=()=>$('scannerDialog').close();
for(const k of ['scannerFile','scannerCamera'])$(k).onchange=()=>{if(!$(k).files.length)return;scanFile=$(k).files[0];$(k==='scannerFile'?'scannerCamera':'scannerFile').value='';$('scannerPage').value=1;$('scannerPage').max=10;scanResetPage();scanStatus(scanFile.name+' · clique em Abrir página.');scanSync();};
$('scannerPage').oninput=()=>{scanResetPage();scanStatus('Abra a página selecionada.');};
async function scanRequest(action,fill){
 const body=new FormData();body.append('action',action);fill(body);
 const res=await fetch('/api/studio/scanner',{method:'POST',headers:{'X-Local-Token':token},body});
 if(!res.ok){let m='HTTP '+res.status;try{m=(await res.json()).error||m;}catch{}throw Error(m);}
 return res;
}
$('scannerLoad').onclick=async()=>{
 if(scanBusy||!scanFile)return;scanResetPage();scanBusy=true;scanSync();scanStatus('Abrindo documento…');
 try{const res=await scanRequest('source',b=>{b.append('file',scanFile);b.append('page',$('scannerPage').value);});scanOriginal=await res.blob();scanBitmap=await createImageBitmap(scanOriginal);$('scannerPage').max=Number(res.headers.get('X-Page-Count')||1);$('scannerEditor').hidden=false;scanDrawOriginal();scanStatus('Página aberta. Configure o tratamento e confira a prévia.');}
 catch(e){scanResetPage();scanStatus(e.message,true);}finally{scanBusy=false;scanSync();}
};
for(const k of scanSettings)$(k).oninput=()=>{if(k==='scannerCrop')scanPoints=[];scanDrawOriginal();scanInvalidate();};
$('scannerCorners').onclick=()=>{scanPoints=[];scanDrawOriginal();scanInvalidate();};
$('scannerOriginal').onclick=e=>{if(scanBusy||!scanOriginal||$('scannerCrop').value!=='manual')return;if(scanPoints.length===4)scanPoints=[];const r=e.currentTarget.getBoundingClientRect();scanPoints.push([Math.max(0,Math.min(1,(e.clientX-r.left)/r.width)),Math.max(0,Math.min(1,(e.clientY-r.top)/r.height))]);scanDrawOriginal();scanInvalidate();};
$('scannerTreat').onclick=async()=>{
 if(scanBusy||!scanOriginal)return;scanInvalidate();scanBusy=true;scanSync();scanStatus('Tratando imagem…');
 const settings={crop:$('scannerCrop').value,points:scanPoints,rotate:Number($('scannerRotate').value),deskew:$('scannerDeskew').checked,denoise:$('scannerDenoise').checked,mode:$('scannerMode').value,contrast:Number($('scannerContrast').value),sharpness:Number($('scannerSharpness').value)};
 try{const res=await scanRequest('treat',b=>{b.append('file',scanOriginal,'source.png');b.append('settings',JSON.stringify(settings));});const blob=await res.blob(),bitmap=await createImageBitmap(blob),canvas=$('scannerTreated');canvas.width=bitmap.width;canvas.height=bitmap.height;canvas.getContext('2d').drawImage(bitmap,0,0);bitmap.close();scanTreated=blob;
  const m=JSON.parse(res.headers.get('X-Scan-Meta')||'{}');if(settings.crop==='auto'){scanPoints=m.points||[];scanDrawOriginal();}$('scannerMeta').textContent=m.width+' × '+m.height+' px · correção '+m.angle+'° · '+(m.warnings||[]).join(' ');scanStatus('Prévia pronta. Confira se nenhum valor foi cortado.');}
 catch(e){scanStatus(e.message,true);}finally{scanBusy=false;scanSync();}
};
$('scannerAdd').onclick=()=>{if(scanBusy||!scanTreated||scanQueue.length>=10)return;if(scanQueue.reduce((n,p)=>n+p.blob.size,0)+scanTreated.size>60*1024*1024){scanStatus('Limite de 60 MB na fila.',true);return;}scanQueue.push({blob:scanTreated,name:scanFile.name+' / p. '+$('scannerPage').value});scanRenderQueue();scanStatus('Página adicionada. Abra outra página ou exporte o PDF.');};
$('scannerClear').onclick=()=>{if(!scanBusy&&confirm('Remover todas as páginas da fila?')){scanQueue=[];scanRenderQueue();}};
function scanDownload(blob,name){const url=URL.createObjectURL(blob),a=el('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
$('scannerPNG').onclick=()=>{if(scanTreated)scanDownload(scanTreated,'pagina-digitalizada.png');};
async function scanExport(toOCR){
 if(scanBusy||!scanQueue.length||(toOCR&&ocrBusy))return;scanBusy=true;scanSync();scanStatus('Gerando PDF…');
 try{const res=await scanRequest('export',b=>{scanQueue.forEach((p,i)=>b.append('pages',p.blob,'pagina-'+(i+1)+'.png'));b.append('searchable',String(!toOCR&&$('scannerSearchable').checked));});const blob=await res.blob();
  if(toOCR){if(blob.size>20*1024*1024)throw Error('PDF acima do limite de 20 MB do OCR. Exporte menos páginas.');const transfer=new DataTransfer();transfer.items.add(new File([blob],'digitalizacao.pdf',{type:'application/pdf'}));$('ocrFile').files=transfer.files;$('ocrFile').dispatchEvent(new Event('change'));$('ocrEngine').value='auto';$('scannerDialog').close();$('ocrDialog').showModal();await ocrCheck();}
  else{scanDownload(blob,$('scannerSearchable').checked?'documento-pesquisavel.pdf':'documento-digitalizado.pdf');scanStatus('PDF gerado. Revise antes de utilizar.');}}
 catch(e){scanStatus(e.message,true);}finally{scanBusy=false;scanSync();}
}
$('scannerExport').onclick=()=>scanExport(false);$('scannerOCR').onclick=()=>scanExport(true);

let learnBusy=false,learnChoice=null,learnProposal=null;
$('learnSave').onclick=()=>{if(!result||!runId||learnBusy)return;$('learnName').value=graph.name.slice(0,100);$('learnConsent').checked=false;$('learnSaveStatus').textContent='';$('learnSaveDialog').showModal();};
$('learnSaveClose').onclick=()=>$('learnSaveDialog').close();
$('learnConfirm').onclick=async()=>{
 if(learnBusy||!result||!runId)return;if(!$('learnConsent').checked){$('learnSaveStatus').textContent='Autorize o armazenamento local.';return;}
 learnBusy=true;$('learnConfirm').disabled=true;
 try{const d=await api('learn_save',{id:runId,name:$('learnName').value.trim(),consent:true});$('learnSaveStatus').textContent='Procedimento salvo: '+(d.kind==='pdf'?'regras PDF reutilizáveis.':'operações Excel aprovadas.');$('learnConsent').checked=false;}
 catch(e){$('learnSaveStatus').textContent=e.message;}finally{learnBusy=false;$('learnConfirm').disabled=false;}
};
function learnReset(){learnProposal=null;$('learningResult').replaceChildren();$('learningApply').disabled=true;}
async function learnList(){
 const d=await api('learn_list'),box=$('learningList');box.replaceChildren();
 for(const p of d.procedures){const card=el('section',undefined,'learnCard'),head=el('div',undefined,'dashboardSourceHead'),open=el('button','Usar'),del=el('button','Excluir');
  head.append(el('strong',p.name),el('small',p.kind==='pdf'?'Modelo de documento':'Receita Excel'));card.append(head,el('p',p.operations+' regras/operações · '+new Date(p.updated).toLocaleString('pt-BR')),open,del);
  open.onclick=()=>learnSelect(p.id);del.onclick=async()=>{if(learnBusy||!confirm('Excluir procedimento salvo?'))return;try{await api('learn_delete',{procedure:p.id});learnChoice=null;learnReset();$('learningConfig').hidden=true;await learnList();}catch(e){alert(e.message);}};box.append(card);}
 if(!d.procedures.length)box.append(el('p','Nenhum procedimento aprendido ainda.'));
}
$('learningOpen').onclick=async()=>{if(running||scanning||learnBusy||!token)return;learnChoice=null;learnReset();$('learningConfig').hidden=true;$('learningDialog').showModal();try{await learnList();}catch(e){$('learningList').textContent=e.message;}};
$('learningClose').onclick=()=>$('learningDialog').close();
async function learnSelect(id){
 if(learnBusy)return;learnBusy=true;learnChoice=null;learnReset();$('learningConfig').hidden=false;$('learningStatus').textContent='Carregando regras…';$('learningPreview').disabled=true;
 try{const path=$('path').value.trim();if(!path)throw Error('Conecte uma pasta de trabalho antes de reutilizar.');
  const d=await api('learn_detail',{procedure:id}),box=$('learningBindings');box.replaceChildren();$('learningName').textContent=d.name;
  if(d.kind==='pdf'){
   const files=(await api('pdf_list',{path})).files;
   $('learningNote').textContent='Selecione o novo documento para cada papel e a linha vazia em cada aba. Os valores anteriores não serão reutilizados.';
   for(const role of d.roles){const label=el('label',role.id+' · '+d.rules.filter(r=>r.role===role.id).map(r=>r.field).join(', ')),select=el('select');select.dataset.role=role.id;options(select,[['','Selecione um PDF'],...files.map(f=>[f.file,f.file])]);label.append(select);box.append(label);}
   for(const t of d.targets){const label=el('label',t.file+' / '+t.sheet+' · linha de destino'),input=el('input');input.type='number';input.min='2';input.max='1048576';input.placeholder=String(t.example_row);input.dataset.row=t.id;label.append(input);box.append(label);}
   const table=el('table'),head=el('tr');for(const s of ['Campo','Documento','Destino','Cabeçalho'])head.append(el('th',s));table.append(head);for(const r of d.rules){const tr=el('tr');for(const v of [r.field,r.role,r.file+' / '+r.sheet+' / '+r.column,r.header])tr.append(el('td',v));table.append(tr);}const wrap=el('div',undefined,'qualityTable');wrap.append(table);box.append(wrap);
  }else{$('learningNote').textContent='Receita de '+d.operations+' operações fixas. Exige os mesmos arquivos, abas e dimensões do exemplo. Confira valores fixos e significado dos dados.';for(const f of d.structure)box.append(el('p',f.file+' · '+f.sheets.map(s=>s.name+' ('+s.rows+' × '+s.columns+')').join(', ')));}
  for(const input of box.querySelectorAll('input,select'))input.oninput=learnReset;
  learnChoice={id,path};$('learningStatus').textContent='Revise as regras e prepare a nova execução.';$('learningPreview').disabled=false;
 }catch(e){$('learningStatus').textContent=e.message;}finally{learnBusy=false;}
}
$('learningPreview').onclick=async()=>{
 if(learnBusy||!learnChoice||learnChoice.path!==$('path').value.trim())return;learnReset();learnBusy=true;$('learningPreview').disabled=true;$('learningStatus').textContent='Verificando fontes e destinos…';
 const controls=[...$('learningBindings').querySelectorAll('input,select')];for(const x of controls)x.disabled=true;
 try{const bindings=Object.fromEntries(controls.filter(x=>x.dataset.role).map(x=>[x.dataset.role,x.value])),rows=Object.fromEntries(controls.filter(x=>x.dataset.row!==undefined).map(x=>[x.dataset.row,Number(x.value)]));
  const d=await api('learn_prepare',{procedure:learnChoice.id,path:learnChoice.path,bindings,rows});
  const box=$('learningResult');box.append(el('p',d.count+' operações preparadas. '+d.note));
  if(d.preview.length){const wrap=el('div',undefined,'qualityTable'),table=el('table'),head=el('tr');for(const v of ['Campo','Valor novo','Evidência','Destino'])head.append(el('th',v));table.append(head);for(const p of d.preview){const tr=el('tr');for(const v of [p.field,p.value,p.pdf+' / p. '+p.page+' / l. '+p.line+' · '+p.evidence,p.file+' / '+p.sheet+'!'+p.cell])tr.append(el('td',v));table.append(tr);}wrap.append(table);box.append(wrap);}
  learnProposal=d.graph;$('learningApply').disabled=false;$('learningStatus').textContent='Prévia pronta. Simulação e aprovação continuam obrigatórias.';
 }catch(e){$('learningStatus').textContent=e.message;}finally{learnBusy=false;$('learningPreview').disabled=false;for(const x of controls)x.disabled=false;}
};
$('learningApply').onclick=()=>{if(learnBusy||!learnProposal||learnChoice.path!==$('path').value.trim())return;if(!confirm('Substituir o fluxo atual pelo procedimento preparado?'))return;const g=learnProposal;$('learningDialog').close();reset(g);$('fit').click();learnReset();};

const modalHelp={"filter":"Filtra a lista de alterações exibidas; não altera a simulação.","auditToggle":"Abre a conferência técnica e a auditoria opcional por IA.","liveToggle":"Compare as células originais e simuladas lado a lado.","viewPlan":"Exibe as operações realmente executadas no fluxo.","auditProvider":"Serviço externo que analisará o relatório.","auditModel":"Identificador do modelo disponível no provedor selecionado.","auditKey":"Deixe vazio se a chave já estiver configurada no servidor.","auditValues":"Se marcado, valores e fórmulas da amostra serão enviados ao provedor externo.","auditConsent":"Autoriza o envio do contexto descrito acima. Não marque sem autorização.","auditRun":"Solicita parecer adicional da IA; não substitui a conferência técnica.","liveFile":"Escolha o arquivo para comparar.","liveSheet":"Escolha a aba para comparar.","liveRow":"Primeira linha da janela de visualização.","liveCol":"Primeira coluna da janela, em números: 1 = A, 2 = B.","liveLoad":"Atualiza a janela de comparação.","approve":"Confirma que você revisou as alterações e autoriza exportar cópias.","learnSave":"Salva regras após a exportação aprovada para reutilizar em novos fluxos.","export":"Baixa as cópias Excel, o fluxo e a auditoria em um ZIP.","aiProvider":"Escolha o serviço que vai interpretar suas instruções.","aiModel":"Nome exato do modelo habilitado na sua conta.","aiKey":"Chave de acesso do provedor; deixe vazio se configurada no servidor.","copilotMode":"Usa o fluxo atual como ponto de partida, enviando suas configurações.","aiPrompt":"Descreva arquivos, abas, cálculos, intervalos e resultados desejados.","aiDiscovery":"Envia estrutura e cabeçalhos detectados ao provedor; pode conter informações internas.","aiSample":"Envia uma pequena amostra de valores da aba escolhida, além do contexto.","aiFile":"Arquivo da amostra que você autorizou enviar.","aiSheet":"Aba da amostra a ser enviada.","aiConsent":"Autoriza o envio de contexto ao provedor externo.","aiGenerate":"Gera uma proposta de fluxo para revisão, sem alterar originais.","aiApply":"Carrega a proposta no editor para simulação.","libraryProject":"Nome do grupo utilizado para organizar os fluxos salvos.","librarySave":"Guarda uma cópia local do fluxo atual.","discoverySearch":"Filtra os arquivos ou caminhos exibidos.","execStart":"Executa em memória e registra alterações sem sobrescrever as planilhas.","execStop":"Solicita o cancelamento da execução atual.","execReview":"Abre os resultados para conferência antes da exportação.","qualityFile":"Arquivo Excel que você deseja analisar.","qualitySheet":"Aba que contém os dados a verificar.","qualityRange":"Intervalo sem cabeçalho, por exemplo C2:C100. Selecione apenas as células a transformar.","qualityRule":"Escolha limpeza de espaços, conversão de moeda ou data, conforme o tipo de informação.","qualityKey":"Coluna de identificadores para detectar repetições. Não exclui registros.","qualityAnalyze":"Mostra os candidatos e os dados que seriam preservados, sem gravar alterações.","qualityApply":"Cria o fluxo de limpeza para revisão e simulação.","joinDetect":"Usa o Auto Discovery para sugerir um intervalo e seus cabeçalhos.","joinSwap":"Troca as bases mantendo seus intervalos e suas chaves.","joinMode":"Somente registros encontrados nas duas (Inner) mantém pares. Todos da primeira (Left) inclui os exclusivos da primeira. Todos das duas (Full) inclui também os exclusivos da segunda.","joinDuplicates":"Bloquear protege contra repetição; expandir gera todas as combinações e pode multiplicar valores.","joinOutput":"Nome de um novo XLSX. Não use um arquivo existente.","joinOutputSheet":"Nome da aba a criar no arquivo de resultado.","joinPreview":"Conta correspondências, exclusivos e duplicidades antes de criar o fluxo.","joinApply":"Carrega o cruzamento para simulação.","dashboardFile":"Nome de um arquivo Excel novo para receber o relatório.","dashboardSheet":"Nome da aba de apresentação.","dashboardGroup":"Agrupa por mês, ano ou texto exato de categoria.","dashboardChart":"Colunas/linhas comparam séries; pizza/rosca aceitam uma série.","dashboardAdd":"Adiciona uma base de valores ao comparativo, até quatro.","dashboardDifference":"Calcula a segunda série menos a primeira; use duas séries.","dashboardPreview":"Calcula e mostra os indicadores antes de gerar o fluxo.","dashboardApply":"Carrega a automação que criará o novo XLSX.","pdfFile":"PDF já importado ou localizado na pasta inventariada.","pdfBackend":"Automático usa PDFCraft quando disponível, com alternativa local. Escolha manualmente para testar outro leitor.","pdfAnalyze":"Extrai texto e identifica campos explícitos; não altera o documento.","pdfModel":"Identificador do modelo Gemini. A chave pode estar na variável de ambiente.","pdfPrompt":"Informe quais campos adicionais procurar, sem inventar informações.","pdfConsent":"Autoriza enviar o texto do PDF ao Gemini. Use somente documentos autorizados.","pdfAI":"Solicita campos adicionais e verifica se os valores existem literalmente no texto.","pdfNext":"Abre os campos selecionados para indicar as células de destino.","pdfClearMappings":"Remove todas as seleções desta transferência; não modifica arquivos.","pdfApply":"Cria um fluxo para simulação; células ocupadas e evidências são verificadas pelo motor.","scheduleFrequency":"Define se a simulação deve ocorrer diariamente, semanalmente ou mensalmente.","scheduleTime":"Horário de Brasília para iniciar a simulação, com servidor ativo.","scheduleWeek":"Dia da semana da execução.","scheduleDay":"Dia do mês, de 1 a 28.","scheduleSave":"Salva uma cópia determinística do fluxo atual. Não grava originais.","scheduleRefresh":"Consulta agendamentos e resultados disponíveis.","ocrCheck":"Verifica CLI, modelos Rust e idioma português instalado.","ocrFile":"PDF de até 20 MB e 10 páginas; não precisa de planilha.","ocrEngine":"Automático prefere texto digital ou OCR português; Rust reconhece sem acentos.","ocrStart":"Executa reconhecimento local e identifica candidatos monetários.","ocrTabFields":"Lista campos e possíveis valores, não totais validados.","ocrTabText":"Mostra o texto por página e a confiança informada pelo motor.","ocrPage":"Página que deseja consultar.","ocrDownload":"Exporta texto, evidências e coordenadas em JSON.","ocrCopy":"Copia o texto reconhecido para a área de transferência.","scannerFile":"Importe PDF, JPG ou PNG de até 20 MB.","scannerCamera":"Abre a câmera quando o dispositivo e navegador oferecem suporte.","scannerPage":"Número da página a abrir; uma por vez.","scannerLoad":"Renderiza a página sem modificar o original.","scannerCrop":"Sem recorte preserva a página. Automático sugere bordas. Manual usa quatro cantos.","scannerRotate":"Gira a página em múltiplos de 90 graus.","scannerMode":"Escolhe cores, tons de cinza ou preto e branco.","scannerContrast":"Realça diferenças entre fundo e letras. Confira se nenhum detalhe sumiu.","scannerSharpness":"Aumenta a definição de contornos; excesso pode introduzir ruído.","scannerDeskew":"Tenta corrigir pequenas inclinações detectadas.","scannerDenoise":"Suaviza ruído da imagem; confira números pequenos.","scannerCorners":"Apaga os quatro cantos marcados para refazer o recorte.","scannerTreat":"Gera uma prévia com os ajustes escolhidos.","scannerAdd":"Adiciona a imagem tratada à fila, sem substituir o original.","scannerPNG":"Baixa a página tratada como imagem.","scannerSearchable":"Inclui uma camada textual OCR; exige Tesseract português.","scannerExport":"Gera um novo PDF com a ordem da fila.","scannerOCR":"Encaminha as páginas da fila para reconhecimento de campos.","scannerClear":"Remove todas as páginas da fila temporária.","learningPreview":"Confere as regras, extrai novos valores e prepara o fluxo.","learningApply":"Carrega a receita preparada; ainda é necessário simular.","learnName":"Escolha um nome que descreva o procedimento.","learnConsent":"Autoriza guardar as regras no SQLite do servidor.","learnConfirm":"Salva o procedimento após uma execução aprovada e exportada.","joinLeftFile":"Arquivo que compõe esta base.","joinLeftSheet":"Aba que contém a tabela desta base.","joinLeftRange":"Intervalo de dados sem cabeçalho nem totais; por exemplo A2:D100.","joinLeftKeys":"Letras das colunas que identificam registros. Use a mesma ordem semântica nas duas bases.","joinRightFile":"Arquivo que compõe esta base.","joinRightSheet":"Aba que contém a tabela desta base.","joinRightRange":"Intervalo de dados sem cabeçalho nem totais; por exemplo A2:D100.","joinRightKeys":"Letras das colunas que identificam registros. Use a mesma ordem semântica nas duas bases.","chatModel":"Identificador do modelo de IA utilizado pelo Copilot.","chatKey":"Chave do provedor, mantida apenas durante a consulta.","chatConsent":"Autoriza enviar o fluxo e o contexto escolhido ao provedor externo.","chatPrompt":"Descreva a alteração que deseja fazer no fluxo atual.","chatSend":"Envia a instrução para criar uma proposta; não aplica automaticamente.","chatApply":"Aplica a proposta revisada ao editor.","chatUndo":"Restaura o fluxo anterior à última aplicação."};

(function initModalHelp(){
 let active=null,tip=null,pinned=false,seq=0;
 function closeHelp(){if(active)active.setAttribute('aria-expanded','false');if(tip)tip.hidden=true;active=null;pinned=false;}
 function showHelp(icon,lock=false){
  if(!icon.isConnected||!icon.getClientRects().length)return;
  if(active!==icon)closeHelp();
  const host=icon.closest('dialog,#copilotDialog');if(!host)return;
  tip=host.querySelector('.modalTooltip');
  if(!tip){tip=el('div',undefined,'modalTooltip');tip.id='modal-help-'+(++seq);tip.setAttribute('role','tooltip');tip.hidden=true;host.append(tip);}
  active=icon;pinned=lock||pinned;tip.textContent=icon.dataset.explanation;tip.hidden=false;
  icon.setAttribute('aria-describedby',tip.id);icon.setAttribute('aria-expanded','true');
  const a=icon.getBoundingClientRect(),d=host.getBoundingClientRect(),w=tip.offsetWidth,hh=tip.offsetHeight;
  const left=Math.max(d.left+8,Math.min(a.left,d.right-w-8,innerWidth-w-8));
  let top=a.bottom+8;if(top+hh>Math.min(d.bottom,innerHeight)-8)top=a.top-hh-8;
  tip.style.left=Math.max(4,left)+'px';tip.style.top=Math.max(4,top)+'px';
 }
 function attach(control,explanation){
  if(!explanation||control.dataset.helpReady)return;control.dataset.helpReady='1';
  const label=control.closest('label'),icon=el('span','?','modalHelpIcon');icon.tabIndex=0;icon.setAttribute('role','button');icon.setAttribute('aria-label','Ajuda: '+(label?.textContent.trim().slice(0,100)||control.textContent.trim()||control.id||'campo'));icon.setAttribute('aria-expanded','false');icon.dataset.explanation=explanation;
  if(label){
   if(!control.hasAttribute('aria-label')&&!control.hasAttribute('aria-labelledby')){const caption=[...label.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent).join(' ').trim();if(caption)control.setAttribute('aria-label',caption);}
   if(control.type==='checkbox'||control.parentElement!==label)label.append(icon);else label.insertBefore(icon,control);
  }else if(control.tagName==='BUTTON'){
   // Do not wrap or move controls: adjacent help preserves existing listeners and layout.
   if(['scannerLoad','liveLoad'].includes(control.id)){const wrap=el('span',undefined,'modalGridAction');control.before(wrap);wrap.append(control,icon);}else control.insertAdjacentElement('afterend',icon);
  }else control.insertAdjacentElement('afterend',icon);
  icon.addEventListener('pointerenter',()=>showHelp(icon));icon.addEventListener('pointerleave',()=>{if(!pinned&&document.activeElement!==icon)closeHelp();});
  icon.addEventListener('focus',()=>showHelp(icon));icon.addEventListener('blur',()=>closeHelp());
  icon.addEventListener('click',e=>{e.preventDefault();e.stopPropagation();if(active===icon&&pinned)closeHelp();else showHelp(icon,true);});
  icon.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();e.stopPropagation();showHelp(icon,true);}else if(e.key==='Escape'){e.preventDefault();e.stopPropagation();closeHelp();}});
 }
 const seriesHelp={label:'Nome da série no gráfico e nos indicadores.',file:'Arquivo original que fornece os valores.',sheet:'Aba que contém os dados da série.',range:'Intervalo sem cabeçalhos ou totais.',group_column:'Coluna usada para agrupar por período ou categoria.',value_column:'Coluna que contém valores numéricos.'};
 function refresh(root){
  for(const control of root.querySelectorAll('input,select,textarea,button')){
   let explanation=modalHelp[control.id]||control.dataset.help;
   if(!explanation&&control.closest('#dashboardSources'))explanation=seriesHelp[control.dataset.key];
   if(!explanation&&control.closest('#learningBindings'))explanation=control.dataset.role?'Selecione o novo PDF correspondente ao papel aprendido.':control.dataset.row!==undefined?'Informe a linha vazia de destino, abaixo do cabeçalho.':null;
   if(!explanation&&control.closest('#pdfFields')&&control.textContent.startsWith('Mapear'))explanation='Adiciona este valor à lista de destinos. Você pode transferir o mesmo campo para mais de uma célula.';
   if(!explanation&&control.closest('#pdfText')&&control.textContent==='+')explanation='Escolha um trecho literal da linha para transferir.';
   if(!explanation&&control.closest('#pdfMappings')&&control.textContent==='Remover')explanation='Retira este campo da transferência.';
   attach(control,explanation);
  }
 }
 for(const root of document.querySelectorAll('dialog,#copilotDialog')){
  refresh(root);
  new MutationObserver(()=>refresh(root)).observe(root,{childList:true,subtree:true});
  root.addEventListener('close',closeHelp);
 }
 document.addEventListener('pointerdown',e=>{if(active&&!active.contains(e.target)&&!tip?.contains(e.target))closeHelp();},true);
 document.addEventListener('scroll',()=>{if(!active)return;if(active.matches(':hover,:focus')&&active.getClientRects().length)showHelp(active,pinned);else closeHelp();},true);window.addEventListener('resize',closeHelp);
})();

let cellPicker=null,cellPickerVersion=0;
function cellPickerControls(busy){
 const p=cellPicker;
 for(const k of ['cellPickerUp','cellPickerDown','cellPickerLeft','cellPickerRight','cellPickerGo','cellPickerJump'])$(k).disabled=busy||!p;
 if(p&&!busy){$('cellPickerUp').disabled=p.row===1;$('cellPickerDown').disabled=p.row+20>1048576;$('cellPickerLeft').disabled=p.col===1;$('cellPickerRight').disabled=p.col+8>16384;}
 $('cellPickerConfirm').disabled=busy||!p?.chosen;
}
function cellPickerAddress(v){
 v=v.trim().toUpperCase();if(!pdfCellValid(v))return null;
 const m=/^([A-Z]+)(\d+)$/.exec(v);
 return {row:Number(m[2]),col:[...m[1]].reduce((n,x)=>n*26+x.charCodeAt(0)-64,0)};
}
function cellPickerSelection(address){
 const p=cellPicker;if(!p)return;p.chosen=address;
 $('cellPickerChosen').textContent=address?'Destino selecionado: '+address:'Nenhuma célula selecionada';
 for(const btn of $('cellPickerGrid').querySelectorAll('button[data-address]'))btn.setAttribute('aria-pressed',String(btn.dataset.address===address));
 cellPickerControls(false);
}
async function loadCellPicker(row,col){
 const p=cellPicker;if(!p)return;const version=++cellPickerVersion;
 p.row=Math.max(1,Math.min(1048576,row));p.col=Math.max(1,Math.min(16384,col));p.chosen=null;
 $('cellPickerChosen').textContent='Nenhuma célula selecionada';$('cellPickerGrid').replaceChildren();$('cellPickerStatus').textContent='Carregando células…';cellPickerControls(true);
 try{
  const d=await api('cell_picker',{path:p.path,file:p.file,sheet:p.sheet,row:p.row,col:p.col});
  if(cellPicker!==p||version!==cellPickerVersion||!$('cellPickerDialog').open)return;
  const table=el('table'),thead=el('thead'),header=el('tr'),corner=el('th','#');header.append(corner);
  for(const column of d.columns){const th=el('th',column);th.scope='col';header.append(th);}thead.append(header);table.append(thead);
  const tbody=el('tbody');const reserved=new Set(p.batch?[]:pdfMaps.filter(m=>m!==p.mapping&&m.file===p.file&&m.sheet===p.sheet).map(m=>m.cell));
  for(const line of d.rows){
   const tr=el('tr'),th=el('th',String(line.number));th.scope='row';tr.append(th);
   for(const cell of line.cells){
    const td=el('td'),why=cell.merged?'Mesclada':cell.occupied&&!p.batch?'Preenchida':reserved.has(cell.address)?'Reservada':'',button=el('button',cell.text||'','cellPickerCell');
    button.type='button';button.dataset.address=cell.address;button.disabled=!!why;button.title=cell.address+(why?' · '+why:' · Vazia')+(cell.text?' · '+cell.text:'');button.setAttribute('aria-label',button.title);button.setAttribute('aria-pressed','false');
    if(why){td.classList.add('cellPickerBlocked');button.append(el('small',why));}
    else button.onclick=()=>cellPickerSelection(cell.address);
    td.append(button);tr.append(td);
   }tbody.append(tr);
  }
  table.append(tbody);$('cellPickerGrid').append(table);
  $('cellPickerStatus').textContent='Linhas '+d.row+'–'+(d.row+d.rows.length-1)+' · colunas '+d.columns[0]+'–'+d.columns.at(-1)+' · área utilizada: '+d.used_rows+' linhas × '+d.used_columns+' colunas.';
 }catch(err){if(cellPicker===p&&version===cellPickerVersion)$('cellPickerStatus').textContent=err.message;}
 finally{if(cellPicker===p&&version===cellPickerVersion)cellPickerControls(false);}
}
function openCellPicker(m,address){
 if(pdfBusy||cellPicker||pdfStage!==3)return;
 if(!m.file||!m.sheet){$('pdfMapStatus').textContent='Escolha o arquivo e a aba antes de selecionar uma célula.';address.closest('.pdfMap').querySelector('select').focus();return;}
 const pos=cellPickerAddress(m.cell)||{row:1,col:1};
 cellPicker={mapping:m,address,path:pdfPath,file:m.file,sheet:m.sheet,row:pos.row,col:pos.col,chosen:null};
 $('cellPickerSource').textContent=m.file+' / '+m.sheet;
 $('cellPickerGuide').textContent='Clique em uma célula vazia e confirme. Células preenchidas, mescladas ou reservadas são bloqueadas.';
 $('cellPickerField').textContent=m.field.replaceAll('_',' ')+' · '+m.selection.value;
 $('cellPickerJump').value=m.cell||'';
 $('cellPickerDialog').showModal();loadCellPicker(Math.max(1,pos.row-2),Math.max(1,pos.col-2));
}
$('cellPickerClose').onclick=()=>$('cellPickerDialog').close();
$('cellPickerDialog').addEventListener('close',()=>{cellPickerVersion++;cellPicker=null;$('cellPickerGrid').replaceChildren();});
$('cellPickerUp').onclick=()=>loadCellPicker(cellPicker.row-20,cellPicker.col);
$('cellPickerDown').onclick=()=>loadCellPicker(cellPicker.row+20,cellPicker.col);
$('cellPickerLeft').onclick=()=>loadCellPicker(cellPicker.row,cellPicker.col-8);
$('cellPickerRight').onclick=()=>loadCellPicker(cellPicker.row,cellPicker.col+8);
$('cellPickerGo').onclick=()=>{const pos=cellPickerAddress($('cellPickerJump').value);if(!pos){$('cellPickerStatus').textContent='Informe um endereço válido, como A120.';return;}loadCellPicker(pos.row,pos.col);};
$('cellPickerJump').addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();if(!$('cellPickerGo').disabled)$('cellPickerGo').click();}});
$('cellPickerConfirm').onclick=()=>{
 const p=cellPicker;if(p?.batch){if(!p.chosen||!p.address.isConnected||p.path!==batchPath)return;p.address.value=p.chosen;p.address.dispatchEvent(new Event('input',{bubbles:true}));$('cellPickerDialog').close();p.address.focus();return;}
 if(!p?.chosen||!p.address.isConnected||!pdfMaps.includes(p.mapping)||p.path!==$('path').value.trim()||p.mapping.file!==p.file||p.mapping.sheet!==p.sheet)return;
 p.address.value=p.chosen;p.address.dispatchEvent(new Event('input',{bubbles:true}));$('cellPickerDialog').close();p.address.focus();
};

let batchMode='direct',batchData={files:[],pdfs:[]},batchRecipes=[],batchRecipeDetail=null,batchPlan=null,batchBusy=false,batchPath='',batchSeq=0;
const batchRuleKinds=[['set','Preencher / atualizar valor'],['formula','Inserir fórmula'],['fill_formula','Preencher fórmula no intervalo'],['format','Padronizar formatação'],['clean','Limpar / converter dados'],['clear','Limpar conteúdo'],['replace','Substituir texto']];
function batchInvalidate(){batchPlan=null;$('batchPreviewPanel').hidden=true;$('batchConsent').checked=false;$('batchApply').disabled=true;}
function batchStatus(t){$('batchStatus').textContent=t;}
function batchSync(){
 for(const x of $('batchDialog').querySelectorAll('input,select,button'))if(!['batchClose','batchApply','batchPreview'].includes(x.id)&&!x.classList.contains('guidedNavigation'))x.disabled=batchBusy;
 $('batchPreview').disabled=batchBusy||!batchPath||!$('batchSelections').querySelector('input:checked');
 $('batchClose').disabled=batchBusy;
 $('batchApply').disabled=batchBusy||!batchPlan||!$('batchConsent').checked;
 $('batchFooter').textContent=$('batchSelections').querySelectorAll('input:checked').length+' origem(ns) selecionada(s)'+(batchPlan?' · '+batchPlan.operations+' operações preparadas':'');
}
function batchSelectRender(){
 const box=$('batchSelections');box.replaceChildren();$('batchSelectionTitle').textContent=batchMode==='pdf'?'PDFs de origem':batchMode==='excel'?'Arquivos Excel':'Arquivos e abas';
 function add(label,file,sheet){const row=el('label',undefined,'batchPick'),ch=el('input');ch.type='checkbox';ch.dataset.file=file;if(sheet!==undefined)ch.dataset.sheet=sheet;row.append(ch,el('span',label));ch.onchange=()=>{batchInvalidate();batchSync();};box.append(row);}
 if(batchMode==='pdf'){for(const f of batchData.pdfs)add(f.file,f.file);}
 else for(const f of batchData.files.filter(x=>!x.error)){if(batchMode==='excel')add(f.file,f.file);else for(const s of f.sheets)add(f.file+' / '+s.name,f.file,s.name);}
 if(!box.children.length)box.append(el('p','Nenhum arquivo compatível.'));batchSync();
}
function batchSetMode(mode){
 if(batchBusy)return;batchMode=mode;batchRecipeDetail=null;batchInvalidate();
 for(const [k,m] of [['batchModeDirect','direct'],['batchModeExcel','excel'],['batchModePDF','pdf']])$(k).setAttribute('aria-pressed',String(mode===m));
 $('batchOverwriteLabel').hidden=mode==='pdf';$('batchOverwrite').checked=false;$('batchRecipePanel').hidden=mode==='direct';$('batchRulesPanel').hidden=mode!=='direct';$('batchRecipeDetails').replaceChildren();
 options($('batchRecipe'),[['','Selecione'],...batchRecipes.filter(x=>x.kind===mode).map(x=>[x.id,x.name])]);batchSelectRender();batchStatus('');
}
for(const [k,m] of [['batchModeDirect','direct'],['batchModeExcel','excel'],['batchModePDF','pdf']])$(k).onclick=()=>batchSetMode(m);
$('batchRecipe').onchange=async()=>{
 batchInvalidate();batchRecipeDetail=null;const id=$('batchRecipe').value,box=$('batchRecipeDetails');box.replaceChildren();if(!id)return;
 batchBusy=true;batchSync();
 try{const d=await api('learn_detail',{procedure:id});if(!$('batchDialog').open)return;batchRecipeDetail=d;
  if(d.kind==='pdf'){
   box.append(el('p','Cada grupo será anexado após a última linha preenchida. Destinos aprendidos: '+d.targets.map(t=>t.file+'/'+t.sheet).join(' · ')));
   if(d.roles.length>1){box.append(el('p','Assoc ie os papéis por prefixo do nome. Exemplo: Nota_ e Pagamento_ com o mesmo sufixo 000123.'.replace('Assoc ie','Associe')));
    for(const role of d.roles){const label=el('label',role.id+' — '+d.rules.filter(r=>r.role===role.id).map(r=>r.field).join(', ')),input=el('input');input.dataset.batchRole=role.id;input.placeholder='Prefixo, ex.: Nota_';input.dataset.help='Prefixo literal do nome sem extensão. O restante do nome deve ser idêntico para todos os documentos de um grupo.';input.oninput=batchInvalidate;label.append(input);box.append(label);}
   }else box.append(el('p','Cada PDF selecionado será tratado como um novo registro.'));
  }else box.append(el('p','Receita de '+d.operations+' operações. A estrutura dos novos arquivos deve ser igual à do modelo original. Valores fixos serão repetidos.'));
 }catch(e){batchStatus(e.message);}finally{batchBusy=false;batchSync();}
};
function batchRuleAdd(){
 if($('batchRules').children.length>=10)return;
 const box=el('section',undefined,'batchRule'),head=el('div',undefined,'batchSectionHead'),kind=el('select'),remove=el('button','Remover');options(kind,batchRuleKinds);kind.dataset.help='Escolha o tipo de alteração que será repetida em todos os destinos selecionados.';head.append(kind,remove);const fields=el('div',undefined,'batchRuleFields');box.append(head,fields);$('batchRules').append(box);
 function render(){
  fields.replaceChildren();const k=kind.value;
  const examples={set:'Exemplo: escrever Resultado líquido em D1, em todas as planilhas.',formula:'Exemplo: colocar =B2-C2 em D2 para calcular receita menos despesa.',fill_formula:'Exemplo: D2:D13 com =B2-C2. Apenas a coluna D recebe fórmulas; B e C são lidas, não alteradas.',format:'Exemplo: A1:D1 muda somente a aparência dos quatro cabeçalhos.',clean:'Exemplo: converter valores escritos como texto na coluna B. Não inclua identificadores ou cabeçalhos.',clear:'Remove o valor da célula indicada. Exige autorização para alterar conteúdo existente.',replace:'Troca texto literal nas células do intervalo, sem alterar fórmulas. Use uma regra isolada.'};fields.append(el('p',examples[k],'batchRuleExample'));
  const add=(label,key,value='',type='text',choices=null,help='')=>{const wrap=el('label',label),input=el(choices?'select':'input');input.dataset.key=key;input.dataset.help=help;if(choices)options(input,choices,value);else{input.type=type;input.value=value;}wrap.append(input);fields.append(wrap);return input;};
  const address=add(['set','formula','clear'].includes(k)?'Célula':'Intervalo','address','','text',null,'Endereço A1 ou intervalo A1:B10. A mesma posição será utilizada em todas as abas.');
  address.placeholder=['set','formula','clear'].includes(k)?'Ex.: D1':'Ex.: D2:D13';
  if(['set','formula','clear'].includes(k)){
   const label=address.closest('label'),wrap=el('div',undefined,'batchCellChoose'),pick=el('button','Selecionar célula','batchPickCell');pick.type='button';pick.title='Visualizar a primeira aba selecionada';label.before(wrap);wrap.append(label,pick);
   pick.onclick=()=>openBatchCell(address);
  }
  if(k==='set'){add('Tipo de valor','type','text','text',[['text','Texto (preserva zeros)'],['number','Número'],['boolean','Verdadeiro / falso']]);add('Novo conteúdo','value','','text',null,'Valor literal a gravar em todas as células escolhidas.');}
  if(['formula','fill_formula'].includes(k)){const f=add('Fórmula','formula','','text',null,'Exemplo =B2-C2: subtrai C2 de B2. No intervalo D2:D13, a fórmula é ajustada para cada linha. Use funções Excel em inglês.');f.placeholder='Ex.: =B2-C2';}
  if(k==='format'){add('Fundo','fill','#eeedff','color');add('Cor do texto','font_color','#273149','color');add('Negrito','bold','yes','text',[['yes','Sim'],['no','Não']]);}
  if(k==='clean')add('Regra','rule','trim','text',[['trim','Remover espaços externos'],['number_ptbr','Converter número pt-BR'],['date_dmy','Converter data DD/MM/AAAA'],['date_iso','Converter data AAAA-MM-DD']]);
  if(k==='replace'){add('Localizar texto','find');add('Substituir por','replacement');}
  batchInvalidate();batchSync();
 }
 kind.onchange=render;remove.onclick=()=>{box.remove();batchInvalidate();batchSync();};box.dataset.rule='1';box.addEventListener('input',batchInvalidate);render();
}
$('batchAddRule').onclick=batchRuleAdd;
function batchReadRules(){
 return [...$('batchRules').children].map(box=>{
  const kind=box.querySelector('select').value,get=k=>box.querySelector('[data-key="'+k+'"]')?.value??'',address=get('address').trim().toUpperCase();
  if(!address)throw Error('Informe o endereço em cada regra. Nenhum intervalo é preenchido automaticamente.');
  if(['formula','fill_formula'].includes(kind)&&!get('formula').trim().startsWith('='))throw Error('Informe uma fórmula começando com =, por exemplo =B2-C2.');
  if(['set','formula','clear'].includes(kind)&&!pdfCellValid(address))throw Error('Informe uma célula válida, como B2.');
  if(kind==='clear')return {op:'set',cell:address,value:null};
  if(kind==='set'){let value=get('value');if(get('type')==='number'){if(!value.trim()||!Number.isFinite(Number(value.replace(',','.'))))throw Error('Informe número sem separador de milhar.');value=Number(value.replace(',','.'));}else if(get('type')==='boolean'){if(!['true','false','verdadeiro','falso'].includes(value.toLowerCase()))throw Error('Informe verdadeiro ou falso.');value=['true','verdadeiro'].includes(value.toLowerCase());}return {op:'set',cell:address,value};}
  if(kind==='formula')return {op:kind,cell:address,formula:get('formula')};
  if(kind==='fill_formula')return {op:kind,range:address,formula:get('formula')};
  if(kind==='format')return {op:kind,range:address,fill:get('fill').slice(1),font_color:get('font_color').slice(1),bold:get('bold')==='yes'};
  if(kind==='clean')return {op:kind,range:address,rule:get('rule')};
  return {op:'replace',range:address,find:get('find'),replacement:get('replacement')};
 });
}
async function batchRefresh(){
 if(batchBusy)return;batchInvalidate();batchPath='';batchData={files:[],pdfs:[]};batchBusy=true;batchSync();
 const path=$('batchPath').value.trim();$('batchInventoryStatus').textContent='Lendo arquivos…';
 try{const d=await api('batch_inventory',{path});if(!$('batchDialog').open)return;batchData=d;batchPath=path;batchRecipes=(await api('learn_list')).procedures;$('batchInventoryStatus').textContent=d.files.length+' Excel · '+d.pdfs.length+' PDFs encontrados.';}
 catch(e){$('batchInventoryStatus').textContent=e.message;}finally{batchBusy=false;batchSetMode(batchMode);}
}
$('batchRefresh').onclick=batchRefresh;
$('batchPath').oninput=()=>{batchPath='';batchData={files:[],pdfs:[]};batchInvalidate();batchSelectRender();};
$('batchOpen').onclick=async()=>{if(running||scanning||batchBusy||!token)return;batchInvalidate();$('batchPath').value=$('path').value.trim();$('batchOverwrite').checked=false;$('batchDialog').showModal();if(!$('batchRules').children.length)batchRuleAdd();if($('batchPath').value)await batchRefresh();else{batchPath='';batchData={files:[],pdfs:[]};batchSetMode('direct');}};
$('batchClose').onclick=()=>{if(!batchBusy)$('batchDialog').close();};
$('batchDialog').addEventListener('cancel',e=>{if(batchBusy)e.preventDefault();});
for(const [id,checked] of [['batchSelectAll',true],['batchSelectNone',false]])$(id).onclick=()=>{for(const x of $('batchSelections').querySelectorAll('input'))x.checked=checked;batchInvalidate();batchSync();};
$('batchChooseFiles').onclick=()=>$('batchFiles').click();$('batchChooseFolder').onclick=()=>$('batchFolder').click();
async function batchUpload(files){
 if(batchBusy)return;const list=[...files].filter(f=>/\.(xlsx|pdf)$/i.test(f.name)&&!f.name.startsWith('~$'));
 if(!list.length)return batchStatus('Selecione arquivos XLSX ou PDF.');
 if(!confirm('Copiar '+list.length+' arquivo(s) para uma nova pasta no servidor? Use somente dados autorizados. Inclua os destinos Excel no mesmo lote.'))return;
 batchBusy=true;batchInvalidate();batchSync();$('batchInventoryStatus').textContent='Importando…';
 try{const form=new FormData();for(const f of list){form.append('files',f);form.append('paths',f.webkitRelativePath||f.name);}const res=await fetch('/api/studio/upload',{method:'POST',headers:{'X-Local-Token':token},body:form}),d=await res.json();if(!res.ok)throw Error(d.error||'Falha no upload.');$('batchPath').value=d.path;batchBusy=false;await batchRefresh();}
 catch(e){$('batchInventoryStatus').textContent=e.message;}finally{batchBusy=false;batchSync();}
}
for(const id of ['batchFiles','batchFolder'])$(id).onchange=async()=>{await batchUpload($(id).files);$(id).value='';};
$('batchDrop').ondragover=e=>{e.preventDefault();$('batchDrop').classList.add('dragActive');};
$('batchDrop').ondragleave=()=>$('batchDrop').classList.remove('dragActive');
$('batchDrop').ondrop=e=>{e.preventDefault();$('batchDrop').classList.remove('dragActive');batchUpload(e.dataTransfer.files);};
$('batchPreview').onclick=async()=>{
 if(batchBusy||!batchPath)return;batchInvalidate();let spec;
 try{const selected=[...$('batchSelections').querySelectorAll('input:checked')];spec={mode:batchMode,allow_overwrite:$('batchOverwrite').checked};
  if(batchMode==='direct'){spec.targets=selected.map(x=>({file:x.dataset.file,sheet:x.dataset.sheet}));spec.rules=batchReadRules();}
  else{if(!batchRecipeDetail||!$('batchRecipe').value)throw Error('Escolha o procedimento aprendido.');spec.procedure=$('batchRecipe').value;spec.files=selected.map(x=>x.dataset.file);if(batchMode==='pdf')spec.prefixes=Object.fromEntries([...$('batchRecipeDetails').querySelectorAll('[data-batch-role]')].map(x=>[x.dataset.batchRole,x.value.trim()]));}
 }catch(e){batchStatus(e.message);return;}
 batchBusy=true;batchSync();batchStatus('Preparando e simulando o lote…');
 try{const d=await api('batch_prepare',{path:batchPath,spec});if(!$('batchDialog').open)return;batchPlan=d;$('batchPreviewPanel').hidden=false;
  const stats=$('batchKPIs');stats.replaceChildren();for(const [v,t] of [[d.documents,'PDFs'],[d.files,'Excel alterados'],[d.operations,'Operações'],[d.changes,'Alterações'],[d.original_overwrites??d.overwrites,'Dados existentes alterados']]){const card=el('div');card.append(el('strong',String(v)),el('small',t));stats.append(card);}
  $('batchNotes').replaceChildren(...d.notes.map(n=>el('p',n)));$('batchRecords').replaceChildren(...d.records.map(x=>el('p',x.documents.join(' + ')+' · linhas '+Object.values(x.rows).join(', '))));
  const table=el('table'),head=el('tr');for(const v of ['Arquivo / aba','Célula','Antes','Depois / resultado'])head.append(el('th',v));table.append(head);for(const x of d.preview){const tr=el('tr');for(const v of [x.file+'/'+x.sheet,x.cell,x.before??'(vazio)',(x.computed!==undefined&&x.computed!==null?String(x.after)+' → '+String(x.computed):x.after??'(vazio)')])tr.append(el('td',String(v)));if(x.original_overwrite)tr.className='batchChangedOriginal';table.append(tr);}
  $('batchChanges').replaceChildren(el('p','Mostrando '+d.preview.length+' de '+d.changes+' alterações. A revisão final contém o registro completo.'),table);batchStatus('Prévia pronta. Confira e autorize carregar o fluxo.');$('batchPreviewPanel').scrollIntoView({block:'nearest'});
 }catch(e){batchStatus('Lote não preparado: '+e.message);}finally{batchBusy=false;batchSync();}
};
$('batchOverwrite').onchange=()=>{batchInvalidate();batchSync();};
$('batchConsent').onchange=batchSync;
$('batchApply').onclick=()=>{
 if(batchBusy||!batchPlan||!$('batchConsent').checked||!confirm('Substituir o fluxo atual pelo lote preparado?'))return;
 const g=batchPlan.graph;$('path').value=batchPath;inventory=batchData.files;$('inventoryText').textContent=inventory.length+' arquivo(s) identificado(s).';$('inventory').replaceChildren(...inventory.map(f=>el('div',f.file+' · '+(f.error||f.sheets.map(s=>s.name).join(', ')))));$('batchDialog').close();reset(g);$('fit').click();batchInvalidate();sync();
};

function openBatchCell(address){
 if(batchBusy||cellPicker||!batchPath)return;
 const first=$('batchSelections').querySelector('input:checked');if(!first){batchStatus('Marque uma aba antes de escolher a célula.');return;}
 const pos=cellPickerAddress(address.value)||{row:1,col:1};
 cellPicker={batch:true,address,path:batchPath,file:first.dataset.file,sheet:first.dataset.sheet,row:pos.row,col:pos.col,chosen:null};
 $('cellPickerSource').textContent=cellPicker.file+' / '+cellPicker.sheet;
 $('cellPickerField').textContent='Escolha o endereço de referência para todas as abas selecionadas';
 $('cellPickerGuide').textContent='Células preenchidas também podem ser escolhidas para atualização. A prévia mostra todos os valores anteriores e novos. Células mescladas são bloqueadas.';
 $('cellPickerJump').value=address.value;
 $('cellPickerDialog').showModal();loadCellPicker(Math.max(1,pos.row-2),Math.max(1,pos.col-2));
}

/* Guided workspace: progressive disclosure without replacing processing engines. */
(function guidedWorkspace(){
 const tasks=[
 ['batchOpen','Atualizar vários arquivos','Preencha, calcule ou formate planilhas de uma vez.','M3 7h18M3 12h18M3 17h18'],
 ['pdfOpen','Transferir PDF para Excel','Retire informações de notas e comprovantes e escolha onde preencher.','M5 3h10l4 4v14H5zM8 12h8M8 16h8'],
 ['learningOpen','Repetir uma automação salva','Use novamente um procedimento já conferido.','M4 12a8 8 0 1 1 8 8M4 12V5M4 12h7'],
 ['joinOpen','Cruzar duas planilhas','Encontre registros iguais por código, nota ou processo.','M4 5h6v14H4zM14 5h6v14h-6zM10 12h4'],
 ['qualityOpen','Corrigir dados de uma planilha','Organize textos, números e datas antes de usar os dados.','M5 12l4 4L19 6'],
 ['dashboardOpen','Criar relatório com gráficos','Compare valores e organize indicadores em um novo Excel.','M4 20V4M4 20h16M8 16v-5M13 16V7M18 16v-9'],
 ['ocrOpen','Ler texto de um PDF','Reconheça textos e valores sem precisar de uma planilha.','M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5M8 12h8'],
 ['scannerOpen','Digitalizar documentos','Recorte, melhore a imagem e crie um novo PDF.','M5 3h14v18H5zM3 12h18'],
 ['aiOpen','Descrever uma tarefa para a IA','Crie uma proposta de automação com suas próprias palavras.','M12 3l2 6 7 3-7 3-2 6-2-6-7-3 7-3z'],
 ['discoveryOpen','Explorar organização dos dados','Descubra as abas, colunas e tabelas disponíveis.','M4 4h16v16H4zM4 10h16M10 4v16'],
 ['scheduleOpen','Programar uma automação','Escolha quando simular um fluxo já configurado.','M4 6h16v14H4zM8 3v6M16 3v6M4 10h16']
 ];
 const sourceTasks={
  pdfOpen:{title:'Transferir PDF para Excel',requirePDF:true,description:'Inclua pelo menos um PDF de origem e uma planilha XLSX de destino. Você poderá escolher os campos e células depois.'},
  joinOpen:{title:'Cruzar duas planilhas',description:'Inclua os arquivos Excel que deseja relacionar. As duas tabelas podem estar em abas do mesmo arquivo.'},
  qualityOpen:{title:'Corrigir dados de uma planilha',description:'Selecione o Excel que contém os textos, números ou datas que deseja corrigir.'},
  dashboardOpen:{title:'Criar relatório com gráficos',description:'Selecione as planilhas Excel que contêm os dados que deseja apresentar.'},
  aiOpen:{title:'Descrever uma tarefa para a IA',description:'Inclua os arquivos Excel que serão utilizados na automação. Nenhuma informação é enviada à IA nesta etapa.'},
  learningOpen:{title:'Repetir uma automação salva',description:'Inclua as planilhas de destino e, se a automação usa documentos, também os PDFs novos. Preserve os nomes e abas exigidos pela automação salva.'},
  discoveryOpen:{title:'Explorar organização dos dados',description:'Selecione arquivos Excel para identificar abas, cabeçalhos e intervalos de dados.'}
 };
 let sourcePending=null,sourceData=null,sourceBusy=false,sourceGeneration=0;
 function sourceValid(){return !!sourcePending&&!!sourceData&&sourceData.files.some(f=>!f.error&&f.sheets?.length)&&(!sourcePending.config.requirePDF||sourceData.pdfs.length>0);}
 function sourceSync(){
  for(const k of ['sourceClose','sourceFilesBtn','sourceFolderBtn','sourceFiles','sourceFolder','sourceRead','sourcePath'])$(k).disabled=sourceBusy;
  $('sourceContinue').disabled=sourceBusy||!sourceValid();
  $('sourceFooter').textContent=sourceBusy?'Lendo arquivos…':sourceValid()?'Arquivos prontos. Continue para configurar a tarefa.':'Escolha os arquivos necessários para continuar.';
 }
 function sourceClear(){sourceData=null;$('sourceResult').hidden=true;$('sourceList').replaceChildren();sourceSync();}
 function sourceRender(data,path){
  sourceData={...data,path};$('sourceResult').hidden=false;
  const valid=data.files.filter(f=>!f.error&&f.sheets?.length),bad=data.files.filter(f=>f.error||!f.sheets?.length);
  $('sourceCounts').textContent=valid.length+' Excel válido(s) · '+data.pdfs.length+' PDF(s)'+(bad.length?' · '+bad.length+' Excel não utilizável(is)':'');
  $('sourceList').replaceChildren(...[...data.files.map(f=>({file:f.file,kind:f.error?'Excel indisponível':'Excel',note:f.error||f.sheets?.map(s=>s.name).join(', ')||'Sem abas'})),...data.pdfs.map(f=>({file:f.file,kind:'PDF',note:'Documento disponível'}))].map(f=>{const row=el('div',undefined,'sourceFile');row.append(el('strong',f.file),el('small',f.kind+' · '+f.note));return row;}));
  $('sourceStatus').textContent=!valid.length?'Nenhuma planilha Excel válida. Importe um XLSX junto dos demais documentos.':sourcePending.config.requirePDF&&!data.pdfs.length?'Falta um PDF de origem. Importe PDFs e Excel juntos ou escolha uma pasta que contenha ambos.':'Tudo pronto. Confira os arquivos abaixo e continue.';
  sourceSync();
 }
 async function sourceRead(path){
  if(!path)throw Error('Selecione arquivos ou informe o caminho de uma pasta.');
  return api('batch_inventory',{path});
 }
 async function sourceLoad(files=null){
  if(sourceBusy||!sourcePending)return;
  let list=null;if(files){list=[...files].filter(f=>/\.(xlsx|pdf)$/i.test(f.name)&&!f.name.startsWith('~$'));if(!list.length){$('sourceStatus').textContent='Selecione arquivos XLSX ou PDF.';return;}if(!confirm('Copiar '+list.length+' arquivo(s) para uma nova pasta no servidor? Use apenas dados autorizados.'))return;}
  sourceClear();sourceBusy=true;sourceSync();const seq=++sourceGeneration;
  $('sourceStatus').textContent=list?'Importando arquivos…':'Lendo arquivos da pasta…';
  try{
   let path=$('sourcePath').value.trim();
   if(list){const form=new FormData();for(const f of list){form.append('files',f);form.append('paths',f.webkitRelativePath||f.name);}const res=await fetch('/api/studio/upload',{method:'POST',headers:{'X-Local-Token':token},body:form});const d=await res.json();if(!res.ok)throw Error(d.error||'Falha na importação.');path=d.path;$('sourcePath').value=path;}
   const data=await sourceRead(path);
   if(seq!==sourceGeneration||!$('sourceWizard').open)return;
   sourceRender(data,path);
  }catch(e){if(seq===sourceGeneration)$('sourceStatus').textContent=e.message;}
  finally{if(seq===sourceGeneration){sourceBusy=false;sourceSync();}}
 }
 function openSource(id,original){
  if(sourceBusy||running||scanning||!token||$('sourceWizard').open)return;
  sourcePending={id,config:sourceTasks[id],original};sourceGeneration++;
  $('sourceTitle').textContent=sourcePending.config.title;$('sourceSubtitle').textContent='Prepare os arquivos para esta tarefa.';$('sourceRequirement').textContent=sourcePending.config.description;
  $('sourcePath').value=$('path').value.trim();$('sourceStatus').textContent='';sourceClear();$('sourceWizard').showModal();
  if($('sourcePath').value)sourceLoad();
 }
 $('sourceClose').onclick=()=>{if(!sourceBusy)$('sourceWizard').close();};
 $('sourceWizard').addEventListener('cancel',e=>{if(sourceBusy)e.preventDefault();});
 $('sourceWizard').addEventListener('close',()=>{sourceGeneration++;sourcePending=null;sourceData=null;sourceBusy=false;sourceSync();});
 $('sourceRead').onclick=()=>sourceLoad();$('sourcePath').oninput=()=>{sourceClear();$('sourceStatus').textContent='Clique em Ler pasta para conferir o novo caminho.';};
 $('sourceFilesBtn').onclick=()=>$('sourceFiles').click();$('sourceFolderBtn').onclick=()=>$('sourceFolder').click();
 for(const id of ['sourceFiles','sourceFolder'])$(id).onchange=async()=>{await sourceLoad($(id).files);$(id).value='';};
 $('sourceDrop').ondragover=e=>{e.preventDefault();$('sourceDrop').classList.add('dragActive');};
 $('sourceDrop').ondragleave=()=>$('sourceDrop').classList.remove('dragActive');
 $('sourceDrop').ondrop=e=>{e.preventDefault();$('sourceDrop').classList.remove('dragActive');sourceLoad(e.dataTransfer.files);};
 $('sourceContinue').onclick=()=>{
  if(sourceBusy||!sourceValid())return;
  const {original}=sourcePending,data=sourceData;invalidate();$('path').value=data.path;inventory=data.files;
  $('inventoryText').textContent=inventory.length+' arquivo(s) identificado(s).';
  $('inventory').replaceChildren(...inventory.map(f=>el('div',f.file+' · '+(f.error||f.sheets.map(s=>s.name).join(', ')))));inspector();sync();
  $('sourceWizard').close();original();
 };
 // Preserve the advanced shortcuts, but never strand a user at an empty editor.
 for(const id of Object.keys(sourceTasks)){
  const original=$(id).onclick;
  $(id).onclick=()=>{if(running||scanning||!token)return;if(guided||!$('path').value.trim()||!inventory.some(f=>!f.error&&f.sheets?.length)||id==='pdfOpen')openSource(id,original);else original();};
 }

 let guided=true;
 function showEditor(){document.body.classList.remove('guideLandingOpen');$('guideLanding').hidden=true;}
 window.guideShowEditor=showEditor;
 function showHome(){document.body.classList.add('guideLandingOpen');$('guideLanding').hidden=false;}
 function setMode(value){guided=value;document.body.classList.toggle('guideEnabled',guided);$('guideMode').textContent=guided?'Modo guiado':'Modo avançado';$('guideMode').setAttribute('aria-pressed',String(guided));if(guided)showHome();else showEditor();}
 $('guideHome').onclick=()=>{if(!running&&!scanning)showHome();};
 $('guideMode').onclick=()=>{if(!running&&!scanning)setMode(!guided);};
 $('guideEditor').onclick=()=>setMode(false);
 for(const [id,title,desc,path] of tasks){
  const button=el('button',undefined,'guideTask'),mark=el('span',undefined,'guideTaskIcon'),ico=svg('svg',{viewBox:'0 0 24 24',width:'23',height:'23',fill:'none',stroke:'currentColor','stroke-width':'1.6','stroke-linejoin':'round','stroke-linecap':'round','aria-hidden':'true'});ico.append(svg('path',{d:path}));mark.append(ico);const copy=el('span');copy.append(el('strong',title),el('small',desc));button.append(mark,copy,el('span','→','guideArrow'));
  button.onclick=()=>{if(!token||running||scanning)return;$(id).click();};
  $('guideTasks').append(button);
 }
 // Split existing panels into steps without duplicating controls or changing their IDs.
 const configs=[
  {id:'batchDialog',parts:[
   {title:'Escolha o que fazer',desc:'Selecione uma das três tarefas. Você poderá voltar sem perder as regras.',start:'.batchModes',end:'.batchModes',check:()=>true},
   {title:'Escolha os arquivos',desc:'Importe ou leia uma pasta e marque somente os arquivos que deseja processar.',start:'#batchDrop',end:'#batchInventoryStatus',extra:['.batchSection'],check:()=>!!batchPath&&!!$('batchSelections').querySelector('input:checked')},
   {title:'Defina o que vai mudar',desc:'Escolha uma automação salva ou adicione regras. Informe o endereço exato; A2 é coluna A, linha 2. Deixe a proteção contra substituições ligada.',start:'#batchRecipePanel',end:'#batchOverwriteLabel',exclude:['.batchSection'],check:()=>false,action:'batchPreview',ready:()=>!!batchPlan},
   {title:'Confira antes de executar',desc:'Veja os valores anteriores, os novos resultados e os arquivos selecionados. Autorize apenas se estiver tudo correto.',start:'#batchPreviewPanel',end:'#batchPreviewPanel',check:()=>false,final:'batchApply',ready:()=>!!batchPlan}],busy:()=>batchBusy,status:'batchStatus'},
  {id:'qualityDialog',parts:[
   {title:'Escolha os dados',desc:'Escolha a planilha, a aba e a coluna que precisa de correção. B2:B100 significa coluna B, linhas 2 a 100.',start:'.qualityFields',end:'.qualityFields',check:()=>!!$('qualityRange').value.trim()},
   {title:'Confira as correções',desc:'Leia o diagnóstico antes de criar uma automação. Nenhum dado foi gravado.',start:'#qualityAnalyze',end:'#qualityResult',extra:[],check:()=>false,action:'qualityAnalyze',final:'qualityApply',ready:()=>!$('qualityApply').disabled}],busy:()=>qualityBusy},
  {id:'joinDialog',parts:[
   {title:'Escolha as duas tabelas',desc:'Selecione os arquivos e abas. Detecte os cabeçalhos e indique quais colunas representam o mesmo identificador nas duas tabelas.',start:'.joinAssist',end:'.joinSources',check:()=>['joinLeftRange','joinRightRange','joinLeftKeys','joinRightKeys'].every(k=>$(k).value.trim())},
   {title:'Escolha como juntar os dados',desc:'Decida quais registros manter e dê um nome à nova planilha. Bloquear identificadores repetidos é a opção mais segura.',start:'.qualityFields',end:'.qualityFields',check:()=>!!$('joinOutput').value.trim()&&!!$('joinOutputSheet').value.trim()},
   {title:'Confira as correspondências',desc:'Veja os pares encontrados e registros sem correspondência. Se houver duplicidades, confira antes de avançar.',start:'#joinPreview',end:'#joinResult',check:()=>false,action:'joinPreview',final:'joinApply',ready:()=>!$('joinApply').disabled}],busy:()=>joinBusy},
  {id:'dashboardDialog',parts:[
   {title:'Escolha os dados do relatório',desc:'Adicione as tabelas de origem, a coluna de categoria e a coluna de valores. Não inclua cabeçalhos ou totais.',start:'#dashboardSources',end:'#dashboardAdd',check:()=>[...$('dashboardSources').querySelectorAll('[data-key]')].every(x=>x.value.trim())},
   {title:'Configure o relatório',desc:'Escolha o nome do novo Excel, o tipo de gráfico e como agrupar os valores.',start:'.qualityFields',end:'.qualityFields',extra:['#dashboardDifference'],check:()=>!!$('dashboardFile').value.trim()&&!!$('dashboardSheet').value.trim()},
   {title:'Confira os indicadores',desc:'Gere a prévia e confira os totais antes de preparar o relatório.',start:'#dashboardPreview',end:'#dashboardResult',check:()=>false,action:'dashboardPreview',final:'dashboardApply',ready:()=>!$('dashboardApply').disabled}],busy:()=>dashboardBusy},
  {id:'ocrDialog',parts:[
   {title:'Escolha o documento',desc:'Selecione um PDF. O modo automático usa texto digital ou reconhecimento em português. Clique em Reconhecer documento.',start:'#ocrEngineStatus',end:'.ocrDrop',check:()=>false,ready:()=>!$('ocrResults').hidden},
   {title:'Confira o texto reconhecido',desc:'Compare os campos com o original. Você pode copiar o texto ou exportar um relatório JSON.',start:'#ocrResults',end:'#ocrResults',check:()=>false}],busy:()=>ocrBusy},
  {id:'scannerDialog',parts:[
   {title:'Abra uma página',desc:'Importe uma imagem ou PDF, ou tire uma foto no celular. Escolha a página e clique em Abrir página.',start:'.scannerInputs',end:'#scannerStatus',check:()=>false,ready:()=>!$('scannerEditor').hidden},
   {title:'Melhore a imagem',desc:'Ajuste o recorte, rotação, contraste e nitidez. Compare com o original e adicione a página ao PDF.',start:'#scannerEditor',end:'#scannerEditor',check:()=>scanQueue.length>0},
   {title:'Monte e exporte o PDF',desc:'Confira a ordem das páginas. Volte para abrir outra página ou exporte a cópia tratada.',start:'.scannerQueue',end:'.scannerQueue',check:()=>false}],busy:()=>scanBusy},
  {id:'aiBuilder',parts:[
   {title:'Escolha o serviço de IA',desc:'Selecione o provedor e o modelo. A chave pode estar configurada no servidor; não precisa ser digitada novamente.',start:'.aiCols',end:'#copilotStatus',check:()=>!!$('aiModel').value.trim()},
   {title:'Explique a tarefa e autorize o envio',desc:'Descreva o resultado que deseja. Só envie dados que você tem autorização para compartilhar.',start:'#aiPrompt',end:'#aiStatus',check:()=>false,action:'aiGenerate',ready:()=>!$('aiApply').disabled},
   {title:'Confira a proposta da IA',desc:'O fluxo ainda é editável. Confira a proposta antes de carregar e simular.',start:'#aiProposal',end:'#aiProposal',check:()=>false,final:'aiApply'}],busy:()=>aiBusy},
  {id:'review',body:'.modalReviewBody',parts:[
   {title:'Confira o que mudou',desc:'Compare valores anteriores e novos. Abra a visualização das planilhas e a verificação técnica se precisar de mais detalhes.',start:'.reviewtools',end:'#livePreview',check:()=>!!result},
   {title:'Aprove e baixe as cópias',desc:'Se os resultados estiverem corretos, marque a aprovação e baixe o ZIP. Depois, você poderá salvar as regras como uma automação reutilizável.',start:'#reviewFinalGuide',end:'#reviewFinalGuide',check:()=>false}],reviewFooter:true,busy:()=>running||result?.ai_status==='running'},
  {id:'learningDialog',parts:[
   {title:'Escolha uma automação salva',desc:'Selecione Usar ao lado da tarefa que deseja repetir. Se não houver automações, execute e exporte uma tarefa primeiro.',start:'#learningList',end:'#learningList',check:()=>false,ready:()=>!!learnChoice},
   {title:'Escolha os novos dados',desc:'Para PDF, associe cada documento ao papel aprendido e informe a linha vazia do Excel. Para Excel, confira os arquivos exigidos.',start:'#learningConfig',end:'#learningConfig',check:()=>false}],busy:()=>learnBusy},
  {id:'discoveryDialog',parts:[
   {title:'Encontre a planilha',desc:'Pesquise pelo nome do arquivo ou pasta. Os cabeçalhos e intervalos detectados são sugestões.',start:'#discoveryStatus',end:'#discoveryGroups',check:()=>true},
   {title:'Explore as tabelas',desc:'Veja as abas e endereços identificados. Confirme se representam a tabela que deseja automatizar.',start:'#discoveryTree',end:'#discoveryTree',check:()=>false}]},
  {id:'learnSaveDialog',parts:[
   {title:'Dê um nome à automação',desc:'Use um nome que indique a tarefa, por exemplo Lançar notas fiscais.',start:'#learnName',end:'#learnName',check:()=>!!$('learnName').value.trim()},
   {title:'Confirme o que será guardado',desc:'A automação salva guarda regras e, no caso do Excel, pode guardar valores fixos. Autorize apenas dados permitidos.',start:'.modalGuide + label + p',end:'#learnSaveStatus',check:()=>false}]},
  {id:'libraryDialog',parts:[
   {title:'Salvar ou abrir automação',desc:'Dê um nome ao projeto para guardar o fluxo ou abra uma cópia já salva.',start:'.modalGuide + p',end:'#libraryItems',check:()=>true},
   {title:'Consultar histórico',desc:'Veja as execuções anteriores registradas neste ambiente.',start:'#historyItems',end:'#historyItems',check:()=>false}]},
  {id:'scheduleDialog',parts:[
   {title:'Escolha quando executar',desc:'Defina a frequência e o horário de Brasília. O servidor precisa estar ligado. A execução é apenas uma simulação.',start:'.qualityFields',end:'#scheduleSave',check:()=>true},
   {title:'Veja os agendamentos',desc:'Consulte e acompanhe as simulações programadas.',start:'#scheduleRefresh',end:'#scheduleList',check:()=>false}]}
 ];
 const controllers=[];
 for(const config of configs){
  const dialog=$(config.id),body=dialog.querySelector(config.body||'.aiBody'),guide=body.querySelector('.modalGuide');
  const top=el('div',undefined,'guidedSteps'),aside=el('div',undefined,'guidedContext'),foot=el('div',undefined,'guidedFooter'),back=el('button','Voltar'),next=el('button','Continuar','primary'),note=el('p','','guidedNote');
  const children=[...body.children],picked=new Set(),sections=[];
  const directNode=selector=>{let x=body.querySelector(selector);if(!x)return null;while(x.parentElement!==body)x=x.parentElement;return x;};
  // Resolve all ranges before moving any element.
  const lists=config.parts.map(part=>{const a=directNode(part.start),z=directNode(part.end);if(!a||!z)throw Error('Etapa ausente: '+config.id+' '+part.start);let nodes=children.slice(children.indexOf(a),children.indexOf(z)+1);
   for(const x of part.extra||[]){const n=directNode(x);if(n&&!nodes.includes(n))nodes.push(n);}
   for(const n of [...nodes])if(n.nextElementSibling?.classList.contains('modalHelpIcon')&&!nodes.includes(n.nextElementSibling))nodes.push(n.nextElementSibling);
   for(const x of part.exclude||[]){const n=directNode(x);nodes=nodes.filter(y=>y!==n);}
   return nodes;});
  let stage=0,wasOpen=false,previousReady=false;
  for(const [i,part] of config.parts.entries()){
   const card=el('section',undefined,'guidedSection');card.dataset.step=String(i);const heading=el('div',undefined,'guidedHeading');heading.append(el('span','Etapa '+(i+1)+' de '+config.parts.length),el('h3',part.title),el('p',part.desc));card.append(heading);
   for(const n of lists[i])if(!picked.has(n)){picked.add(n);card.append(n);}
   sections.push(card);body.append(card);
   const marker=el('span',undefined,'guidedStep');marker.append(el('b',String(i+1)),el('span',part.title));top.append(marker);
  }
  // Any remaining explanatory text stays available in the original body, but not in guided screens.
  for(const n of children)if(!picked.has(n)&&n!==guide&&n.id!==config.status)n.classList.add('guidedExtra');
  if(guide)guide.classList.add('guidedExtra');
  if(config.id==='qualityDialog'||config.id==='joinDialog'||config.id==='dashboardDialog'||config.id==='learningDialog'){const warning=children.find(n=>n.tagName==='P'&&!n.id);if(warning){warning.classList.remove('guidedExtra');sections[sections.length-1].insertBefore(warning,sections[sections.length-1].children[1]||null);}}
  if(config.status){const status=$(config.status);body.append(status);status.classList.remove('guidedExtra');}
  dialog.querySelector('.dialoghead').after(top);body.before(aside);
  back.classList.add('guidedNavigation');next.classList.add('guidedNavigation');foot.append(back,note,next);dialog.append(foot);dialog.classList.add('guidedDialog');
  function busy(){return !!config.busy?.();}
  function render(){
   if(!guided){delete dialog.dataset.guideStage;for(const s of sections)s.classList.remove('guidedInactive');for(const n of dialog.querySelectorAll('.guidedActionHidden'))n.classList.remove('guidedActionHidden');return;}
   const part=config.parts[stage];dialog.dataset.guideStage=String(stage);
   sections.forEach((s,i)=>s.classList.toggle('guidedInactive',i!==stage));
   [...top.children].forEach((n,i)=>{n.classList.toggle('current',i===stage);n.classList.toggle('complete',i<stage);if(i===stage)n.setAttribute('aria-current','step');else n.removeAttribute('aria-current');});
   for(const p of config.parts)for(const key of ['action','final'])if(p[key])$(p[key]).classList.toggle('guidedActionHidden',p!==part);
   back.disabled=stage===0||busy();
   next.hidden=stage===sections.length-1||!!part.action&&!part.ready?.();
   next.disabled=busy()||!(part.check?.()||part.ready?.());
   const n=busy()?'Processando…':stage===sections.length-1?'Confira as informações e use a ação disponível.':part.action?'Use o botão de conferência para prosseguir.':'Preencha as informações desta etapa para continuar.';
   if(note.textContent!==n)note.textContent=n;
   const a='Passo '+(stage+1)+' de '+sections.length+' · '+(batchPath&&config.id==='batchDialog'?$('batchFooter').textContent:'Seus arquivos originais não serão alterados.');if(aside.textContent!==a)aside.textContent=a;
  }
  function go(i){stage=Math.max(0,Math.min(sections.length-1,i));previousReady=!!config.parts[stage].ready?.();body.scrollTop=0;render();}
  back.onclick=()=>go(stage-1);next.onclick=()=>{const p=config.parts[stage];if(!busy()&&(p.check?.()||p.ready?.()))go(stage+1);};
  const update=()=>{const open=dialog.open;if(open&&!wasOpen){stage=0;previousReady=!!config.parts[0].ready?.();}wasOpen=open;if(!open)return;const part=config.parts[stage],ready=!!part.ready?.();if(guided&&ready&&!previousReady&&stage<sections.length-1&&!busy()){go(stage+1);}else{previousReady=ready;render();}};
  controllers.push(update);
  new MutationObserver(update).observe(dialog,{attributes:true,attributeFilter:['open']});
  dialog.addEventListener('close',()=>{wasOpen=false;stage=0;previousReady=false;});
  const nativeShow=dialog.showModal.bind(dialog);dialog.showModal=()=>{stage=0;wasOpen=false;previousReady=false;render();nativeShow();update();};
 }
 // The original PDF wizard already enforces document/fields/destinations. Its
 // final button remains gated by the Smart Mapping preflight.
 document.addEventListener('input',()=>controllers.forEach(fn=>fn()),true);
 document.addEventListener('change',()=>controllers.forEach(fn=>fn()),true);
 // Poll only while a dialog is open; existing async handlers own the result state.
 setInterval(()=>controllers.forEach(fn=>fn()),180);
 setMode(true);
})();
