# Automation Plan

Laboratório local de automação de planilhas, com interface em português. Implementação independente em Python, inspirada na categoria de agentes de planilhas. Não é fork do AutoSheet, não contém o motor proprietário nem usa seus servidores. [Projeto de referência](https://github.com/run-autosheet/autosheet-mcp) · [licença original](https://github.com/run-autosheet/autosheet-mcp/blob/main/LICENSE).

## Executar no Windows
Requer Python 3.11+.
```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python app.py
```
Abra http://127.0.0.1:8765. Em Linux/macOS, use python3 -m venv .venv e .venv/bin/python.

1. Informe o caminho de uma pasta local ou unidade de rede autorizada. A aplicação inventaria arquivos XLSX (sem macros), incluindo subpastas.
2. Inspecione as abas e as primeiras linhas. Edite o plano JSON ou gere uma proposta com Ollama local (opcional, instalado separadamente; escolha um modelo já instalado). A IA recebe apenas metadados do inventário e sua instrução, não valores de células automaticamente.
3. Simule. O motor valida as operações e produz cópias em memória; nenhuma alteração é gravada nos arquivos de origem.
4. Revise cada célula alterada, inclusive valores anteriores e formatação. Aprove para baixar um ZIP contendo somente as planilhas modificadas e a trilha de auditoria TXT/JSON. Não há substituição automática de originais.

## Plano
Objeto com lista operations. Identificadores file e source_file são caminhos relativos exatos do inventário. As abas devem existir. Exemplo:
```json
{"operations":[
 {"op":"copy","source_file":"entrada.xlsx","source_sheet":"Dados","source_range":"A2:C10","file":"relatorio.xlsx","sheet":"Resumo","cell":"A2"},
 {"op":"formula","file":"relatorio.xlsx","sheet":"Resumo","cell":"C11","formula":"=SUM(C2:C10)"},
 {"op":"format","file":"relatorio.xlsx","sheet":"Resumo","range":"A1:C1","fill":"173D31","bold":true,"font_color":"FFFFFF"}
]}
```
Operações: set (cell/value), formula (cell/formula), fill_formula (range/formula relativa à primeira célula), copy (source_file/source_sheet/source_range/cell; valores e fórmulas, com referências relativas traduzidas), format (range, fill/font_color em RGB, bold, number_format), sum (cell/source_range na mesma aba; gera fórmula). As fórmulas usam nomes ingleses do formato XLSX. Operações sequenciais podem ler as mudanças de etapas anteriores. Sem execução de código arbitrário.

## Limitações e segurança
- MVP local de usuário único, não preparado para hospedagem pública. Não execute com host 0.0.0.0. O acesso à pasta é o do usuário do processo Python.
- Repositório público: não envie planilhas, logs, credenciais, dados pessoais ou institucionais. Use somente arquivos autorizados e observe a política do órgão. Não há chamadas remotas automáticas; Ollama é opcional, via loopback. Não inclua dados restritos em prompts. 
- XLSX simples: openpyxl pode perder extensões não suportadas, objetos, formas e alguns recursos avançados. Não suporta XLS/XLSM, Power Query ou edição de pivôs. Não recalcula resultados; fórmulas serão recalculadas no Excel. Não valida regras contábeis. Faça testes em cópias e confira os totais.
- Limites de proteção: 200 arquivos, 20 MB por arquivo, 100 operações, 10 mil alterações e 60 mil células por workbook para inspeção/uso, 80 MB de origem por execução. Reiniciar o servidor descarta a simulação. Evite arquivos de origem não confiável, inclusive fórmulas e links externos. A auditoria contém valores das células e deve ser protegida.
- Não integrado ao serviço AutoSheet MCP: o código do servidor não é público e o serviço é voltado ao Google Sheets. Uma integração autorizada com Google Sheets/MCP é uma extensão futura, não requisito para executar localmente.

## Testes
```bash
python -m unittest discover -s tests -v
```

## Automation Studio 0.2

Abra http://127.0.0.1:8765/studio ou use o link Automation Studio no menu original. Editor independente, sem dependência de CDN. Adicione nós, arraste, conecte portas ou use os seletores de conexões. O fluxo inicial possui uma operação vazia; inventarie a pasta, selecione o nó e adicione uma operação. O modelo de formatação em lote é executável em arquivos XLSX simples.

- Início: inventaria recursivamente a pasta autorizada em cada execução.
- Operações Excel: edição guiada e JSON avançado; utiliza o motor anterior.
- Lote: repete uma operação por arquivo e aba que correspondam aos filtros glob.
- Condição: existência de arquivo/aba ou quantidade mínima; conecte Sim e Não.
- Junção: reúne os ramos ativos, executando cada nó uma vez; não cria paralelismo.
- IA: usa modelo Ollama local instalado, recebe metadados e instrução e devolve operações. Não executa comandos nem recebe conteúdo de células automaticamente. Modelos remotos não são aceitos pelo novo Studio; configure o Ollama sem funcionalidades cloud e confirme as políticas institucionais.
- Revisão: final obrigatório, simulação em memória e aprovação humana antes do ZIP. O histórico por nó e o grafo integram a auditoria JSON.
- Salvar/importar JSON: fluxos reutilizáveis por arquivo local (podem conter informações sensíveis, não envie ao GitHub).
- Execução com atualização de estado, cancelamento cooperativo entre etapas; não interrompe imediatamente uma chamada Ollama ou simulação em andamento. A aplicação mantém apenas uma execução Studio em memória.
- Limites: 40 nós, 160 conexões, 100 operações; sem ciclos. O grafo é ordenado topologicamente; dependências que precisam de ordem devem ser conectadas explicitamente. Ramos ativos são compilados antes de simular e não leem resultados intermediários para decidir condições; as operações Excel são então aplicadas sequencialmente às cópias em memória. O status por nó indica planejamento, não gravação de células. 
- Não é substituto geral do n8n: ainda não possui webhooks, agendamento, conectores externos, execução arbitrária de código ou histórico persistente. Não hospede publicamente. As limitações XLSX do motor original continuam.

### Resultado de fórmulas (0.2.1)
Somas diretas SUM(A1:A10) com valores literais, sem dependências de fórmulas ou erros, recebem cache numérico no XLSX e aparecem na revisão. Fórmulas não suportadas continuam pendentes de recálculo no Excel; não há motor universal de cálculo. O cache é calculado sobre o estado final da cópia, e nunca substitui a fórmula. A revisão agora apresenta valor e formatação em texto legível.

## GitHub Codespaces
No terminal do Codespaces existente, na raiz do repositório, execute:
```bash
git pull --ff-only origin main
bash start-codespaces.sh
```
O script instala dependências em .venv, cria cinco planilhas fictícias sem sobrescrever as existentes e inicia o Flask. Abra o link HTTPS exibido e use a chave temporária do terminal para entrar. Em Ports, confirme que a porta 8765 é Private. A porta usa o encaminhamento autenticado do GitHub mais a autenticação da aplicação. Não torne a porta pública. A chave é regenerada ao reiniciar o servidor. Use workspace_data/demo para o teste (caminho absoluto também exibido); o inventário na nuvem fica limitado a workspace_data. Arquivos nessa pasta são ignorados pelo Git. A execução ocorre no ambiente remoto, não no PC. Não carregue dados do DETRAN sem autorização. Ollama não é instalado automaticamente; as automações manuais não exigem IA. Para parar o servidor pressione Ctrl+C e depois pare o Codespace para evitar consumo da franquia. Não é hospedagem de produção.

### Login no Codespaces
Se o proxy omitir ou reescrever Origin, o login continua funcionando com um desafio assinado, cookie HTTPS exclusivo do host e chave temporária. As operações de API exigem cookie autenticado e token secreto em cabeçalho; não há CORS. Após atualizar, reinicie o servidor e abra /login em uma nova aba HTTPS para obter um desafio novo. Copie apenas a chave mais recente. A porta deve permanecer privada.

### Fechamento anual (0.2.2)
Importe examples/fechamento-anual.json no Studio para executar receitas, despesas, saldo, rótulo e formatação. Corrigido cache quando uma célula vazia formatada precede a fórmula. Suporta SUM com referências numéricas e dependências simples e operações binárias entre duas células da mesma aba (+, -, *, /). Ciclos, erros, fórmulas complexas e resultados não suportados continuam sem cache. Não é motor universal.

### AI Workflow Builder (0.3)
No Studio, inventarie a pasta e clique Criar com IA. Escolha Gemini, Groq ou OpenAI e informe o ID de um modelo habilitado para JSON. Chave temporária no formulário (não persistida) ou variável de ambiente GEMINI_API_KEY, GROQ_API_KEY, OPENAI_API_KEY. Autorize o envio externo; por padrão só nomes, dimensões e instrução, opcionalmente amostra limitada de uma aba. Use apenas dados fictícios ou autorizados. O sistema cria nós de operações/lotes com revisão obrigatória, valida uma simulação em memória, apresenta contagem de alterações e sobrescritas e permite carregar a proposta no canvas. A execução posterior não precisa chamar a IA novamente. Nenhuma alteração original é gravada. APIs podem ter custo, disponibilidade depende do modelo e da conta. Os testes usam respostas simuladas, não chamadas pagas. A IA não implementa novas funções do motor; conectores, consolidação em novos arquivos e fórmulas complexas seguem pendentes.

### AI Workflow Builder (0.3.1)
O normalizador aceita operações múltiplas no mesmo lote, separando-as em nós sequenciais, com filtros explícitos e validação de cada operação. Erros de formato indicam a etapa e o requisito. Campos desconhecidos ou filtros ausentes continuam bloqueados. Não há nova chamada paga automática.

### Consolidation + Excel Live Preview (0.4)
Use Modelo: consolidar receitas para gerar Consolidado.xlsx em memória, uma linha por arquivo, com somas, saldo e total geral. As origens não são alteradas; o novo arquivo só é entregue no ZIP. A IA também pode propor consolidate em um nó de operações explícitas. Suporta source_file, sum de intervalo numérico, cell e difference entre colunas numéricas anteriores. Não aceita colisões de nome, origens inválidas ou fórmulas não calculáveis. A revisão permite alternar auditoria e Visualizar planilhas, escolher arquivo/aba e janela de 40×16 células, comparar original e simulado com valores, cores RGB, negrito e fórmulas no tooltip. Não é editor Excel completo nem execução célula por célula ao vivo; não renderiza gráficos, mesclagens ou formatação condicional. Novos arquivos não têm original. Use apenas dados autorizados.

### 0.5 — Importação, fórmulas e auditoria
Importe XLSX ou uma pasta pelo navegador: cópias isoladas em workspace_data/imports, ignoradas pelo Git, até 200 arquivos, 20 MB cada, 80 MB por lote e 20 lotes. Não envia originais a APIs automaticamente. No Codespaces os arquivos ficam na nuvem; use apenas dados autorizados. Remova lotes antigos pelo terminal quando não forem necessários. Novo consolidado utiliza a largura da revisão. Cache numérico ampliado para AVERAGE, MIN, MAX, COUNT, COUNTIF, SUMIF, SUMIFS, IF numérico simples, VLOOKUP exato, XLOOKUP exato de três argumentos e aritmética simples com constantes/percentuais. Subconjunto de sintaxes na mesma aba; não é Excel completo. Casos não suportados ficam pendentes. Auditor técnico confere células finais exportadas e reconcilia por Decimal somas de consolidação de origens não modificadas elegíveis. Divergências técnicas bloqueiam exportação; pendências e substituições geram avisos. Auditor IA opcional, amostra de até 100 alterações, valores só com autorização separada, parecer consultivo sem alterar arquivos. Relatórios no JSON de auditoria. APIs reais requerem validação pelo usuário. Biblioteca persistente e dashboards seguem pendentes.

### 0.5.1 — Auditoria externa resiliente
O auditor IA inicia uma tarefa no servidor e consulta seu estado sem manter uma requisição web longa nem bloquear a revisão. O timeout de socket da API é 150 segundos; diagnósticos distinguem DNS, TLS, timeout, desconexão e HTTP. Não há novas chamadas pagas automáticas nem desativação de TLS. Uma falha não invalida a simulação técnica. Aguarde o parecer antes de exportar se desejar incluí-lo no ZIP. A chave não é persistida; informe novamente caso não exista variável de ambiente. Testes simulam falhas e não validam a disponibilidade real do provedor.

### 0.6 — Pacote completo e workspace
O ZIP inclui XLSX, relatório HTML/TXT com parecer IA quando concluído, auditoria JSON, plano e automacao.json importável para execuções do Studio. A exportação aguarda auditoria em curso; falhas exigem confirmação para exportar sem parecer. Meus fluxos salva cópias e projetos em SQLite dentro de workspace_data (ignorado pelo Git); histórico contém apenas metadados das últimas 200 execuções, não arquivos ou pareceres completos. Persistência vale enquanto a pasta do ambiente existir. Copilot (Criar com IA) envia o fluxo linear atual mediante consentimento e propõe substituição editável; não é chat persistente. Auditor distingue vazios e cache, faz recálculo independente de agregações numéricas literais e critérios numéricos simples; demais funções não são independentemente validadas. Dashboard: chart:true em consolidate gera gráfico de colunas no Excel, não renderizado na prévia. Use dados fictícios/autorizados, inclusive em fluxos salvos.

### 0.6.1 — Copilot
Corrige o controle de estado dos campos do formulário de IA: todos são desbloqueados após sucesso ou falha e ao reabrir o painel. O modo Copilot indica o fluxo atual e solicita nova autorização quando alterado. Teste de regressão JavaScript cobre as duas saídas da geração e o envio do fluxo atual.

### 0.7 — Auto Discovery e explorador de estruturas
Após inventariar, abra Explorar estruturas para leitura local da hierarquia, tabelas Excel declaradas, cabeçalhos prováveis, intervalos, tipos e grupos de estrutura idêntica. Ative Auto Discovery em Criar com IA e autorize envio dos rótulos detectados, endereços e contagens por tipo (sem valores das linhas de dados; rótulos candidatos podem conter informação sensível). O contexto é reconstruído no servidor a cada geração. A heurística procura cabeçalhos textuais nas primeiras 80 linhas, interrompe blocos em linhas vazias/totais reconhecidos/possíveis notas e sinaliza ambiguidades. Até 40 arquivos, 100 abas, 300 mil células e 240 KB de relatório; abas com mais de 40 colunas não são analisadas. Estruturas complexas, cabeçalhos múltiplos, textos sem indicadores numéricos e tabelas não reconhecidas exigem conferência manual. Nenhuma alteração de arquivo na descoberta. A IA continua restrita ao motor atual; cruzamentos, execução ao vivo, chat persistente e dashboard avançado permanecem pendentes.

### 0.8 — Conciliação financeira por código
O inicializador cria workspace_data/demo_conciliacao com três XLSX fictícios (Previsao, Pagamentos, Cadastro) sem sobrescrever arquivos existentes. Inventarie essa pasta e use Modelo: conciliação financeira ou Criar com IA + Auto Discovery. A operação reconcile relaciona códigos textuais exatos, mantém zeros à esquerda, agrega todos os valores numéricos literais (até duas casas), inclui registros sem correspondência e sinaliza múltiplos registros, categorias conflitantes e cadastro ausente. Não elimina duplicatas nem normaliza códigos silenciosamente. Cadastro opcional; códigos exclusivos do cadastro sem movimento não entram no resultado. O relatório inclui contagens, diferença pago menos previsto e rastreabilidade dos intervalos/células. Auditor confere totais de origem elegíveis e estados de células; não é uma segunda implementação completa do join. Alertas de negócio não bloqueiam exportação. Limite geral de 10 mil alterações. Fórmulas na origem, chaves numéricas e limpeza automática não são suportadas. Valores fictícios esperados: previsto 6350, pago 5250, diferença -1100; 7 códigos, 6 com alertas. Live Execution e chat persistente continuam pendentes.

### 0.9 — Live Execution e Copilot 2.0
Abra Execução ao vivo na barra de execução e Iniciar simulação para acompanhar eventos reais do motor, contagem de operações, alterações registradas, fórmulas calculadas e janela de células recentemente alteradas. A interface consulta o servidor; execuções rápidas podem concluir entre duas consultas. Não há animação artificial nem renderização integral da planilha durante o processamento. Os últimos 240 eventos são mantidos em memória. Cancelamento cooperativo entre operações, células e arquivos; não interrompe imediatamente funções internas do Excel ou chamadas de IA. Nenhum original é gravado. Copilot na barra superior oferece conversa de sessão, proposta validada com comparação de configurações, aplicar e restaurar a versão imediatamente anterior. Envia fluxo atual e até cinco instruções aprovadas com autorização explícita, estruturas opcionais; chaves não persistidas. Histórico de conversa e versão anterior não sobrevivem à atualização da página. Para persistir fluxos, use Meus fluxos. Suporta fluxos lineares, não chat genérico. Data Cleaning, joins compostos e dashboard avançado permanecem pendentes.

### 0.9.1 — Studio interface / Copilot dock
Copilot é um painel não modal, fixável, minimizável e redimensionável em desktop; em telas menores fica abaixo da área de trabalho. Configurações ficam na engrenagem. Somente preferências de interface e provedor/modelo são armazenadas no navegador (não chave, mensagens ou dados das planilhas). Mudanças de fluxo/pasta invalidam propostas antigas. Tema neutro em static/studio-theme.css, com tokens de identidade, cores por tipo de nó, transições, redução de movimento e avisos de ações. Motor e API preservados. O chat continua sendo de sessão.

### 1.0 — Data Cleaning Engine
Qualidade dos dados oferece diagnóstico local por arquivo, aba e intervalo, com contagens, amostra de até 100 ocorrências e detecção opcional de chaves repetidas exatas (texto/número distintos). Não exclui duplicatas. A operação clean aceita trim, number_ptbr, date_dmy e date_iso; pode ser criada pelo diagnóstico, pelo editor ou por IA. Use apenas colunas de dados explicitamente selecionadas. Espaços apenas nas extremidades, moeda pt-BR com até duas casas (ponto de milhar exige vírgula decimal), datas em formato explicitamente escolhido, sem inferir mês/dia. Preserva fórmulas, erros, mescladas, valores incompatíveis, espaços sem conteúdo e textos com zeros iniciais. Valores numéricos já existentes e datas reais não são reformatados. Simulação e auditoria obrigatórias, cópias no ZIP, relatórios de limpeza no JSON/TXT/HTML. O reconhecimento de chaves repetidas é diagnóstico, não uma operação de limpeza. A análise usa até 10 mil células por intervalo, 100 ocorrências na amostra. Pasta fictícia workspace_data/demo_limpeza criada pelo inicializador sem sobrescrever dados. Limites: não repara datas ambíguas, não normaliza códigos automaticamente, não recalcula todas as fórmulas preexistentes. Smart Join 2.0 e dashboard avançado seguem pendentes.

### 1.0.1 — Sidebar compacta e descoberta de formatos textuais
Biblioteca, Pasta de trabalho e Modelos de automação são grupos recolhíveis nativos, sem desmontar controles ou perder o inventário. A descoberta passa a reconhecer indícios textuais de valores numéricos e datas, inclusive datas com aparência válida mas calendário inválido; registra contagens separadas em text_hints, sem incluir valores de dados intencionalmente. Mantém alertas de ambiguidade e exige conferência de cabeçalhos candidatos. Não transforma dados durante a descoberta. A IA pode propor limpeza mesmo quando parte dos valores é incompatível; as regras preservam esses casos. Quando o modelo retorna um plano vazio, a mensagem informa se foram detectados blocos estruturais e como proceder. O suporte a tabelas totalmente textuais sem indícios de estrutura continua limitado.

### 1.1 — Smart Join 2.0
Cruzamento de duas bases por até cinco chaves exatas, tipos preservados, inner/left/full, política reject ou expand explícita. Chaves incompletas não correspondem. Duplicidades não são descartadas; expand pode multiplicar valores e gera avisos. Prévia local com contagens, sugestões de equivalência por nomes de cabeçalhos (linha anterior ao intervalo), sem inferência semântica. Até 40 colunas por origem e 10 mil células de saída; fórmulas, erros e mesclagens no intervalo são rejeitados. Novo XLSX, colunas de origem e coordenadas no log, resumo nos relatórios. Auditor verifica estados finais, não reimplementa o join independentemente. Demo em workspace_data/demo_join: 6+6 registros, 7 pares, 1 exclusivo de cada lado, 9 linhas full com expand. Live Execution formata datas e números pt-BR sem modificar o XLSX. Auditor distingue conversões planejadas de outras substituições. Análise automática de qualidade de aba inteira, cache de fórmulas preexistentes e dashboards avançados permanecem pendentes.

### 1.2 — Dashboard Builder 2.0
Crie dashboards por modelo, ferramenta local ou IA. Até quatro séries originais explicitamente selecionadas, agrupadas por mês, ano ou texto literal; gráfico Excel de colunas, linhas, pizza ou rosca (últimos dois exigem uma série não negativa). Diferença opcional: segunda menos primeira. Prévia com indicadores e gráfico, exportação XLSX com apresentação, Dados agrupados e Fontes. Não agrega saídas criadas ou alteradas no mesmo fluxo; use as bases originais para evitar multiplicação do join. Arquivos previamente exportados/importados não têm linhagem verificável automaticamente: o usuário deve selecionar originais. Valores literais com até duas casas, até 120 grupos, sem totais no intervalo. Auditoria independente dos totais de cada série, não de cada grupo. Modelo reutiliza demo_join: previsto 2100, pago 1130, diferença -970. Smart Join ganha detecção manual acionável de intervalo único, botões de cabeçalho e inversão de bases; não escolhe chaves automaticamente. Agendamento, aprendizagem e relatórios automáticos de inconsistências ainda pendentes.

### 1.3 — Document Intelligence (primeira entrega)
Importe XLSX e PDF juntos ou selecione uma pasta autorizada. PDF → Excel extrai texto local, sugere campos por rótulo, permite selecionar trechos literais e opcionalmente consultar Gemini com consentimento explícito. Mapeie para até dois arquivos XLSX pela interface, células vazias; selecione tipo texto, moeda pt-BR ou data brasileira. Uma sessão aceita mapeamentos de vários PDFs (até 100 operações); a análise é por documento. O fluxo reextrai e verifica hash, página, linha e trecho antes de simular. Exportação guarda hash PDF e evidência no log, sem sobrescrever originais. PDFs de até 20 MB e 20 páginas; OCR opcional para páginas sem texto, usando Poppler e Tesseract por+eng instalados no host (Ubuntu: sudo apt-get install poppler-utils tesseract-ocr tesseract-ocr-por tesseract-ocr-eng). PDFCraft CLI opcional, detectada no PATH, usando comando text FILE --page N documentado em https://github.com/storytold/pdfcraft; não compilada automaticamente. Fallback pypdf; código não contém cópia do motor Rust. Demo workspace_data/demo_pdf criada no início. Não é um extrator universal de tabelas nem valida autenticidade fiscal. OCR e associação semântica devem ser revisados. O agendador inicial é documentado abaixo; o mapeamento PDF ainda não é agendável. Dados reais do órgão somente em ambiente autorizado; envio ao Gemini opcional.

Mapeamentos armazenam trechos literais no JSON do fluxo e na auditoria: trate esses arquivos como documentos sensíveis. A análise de IA usa a secret GEMINI_API_KEY e precisa de consentimento por consulta.

### 1.3 — Agendador local inicial
Agendamentos diários, semanais ou mensais (dias 1–28), horário America/Sao_Paulo, definições SQLite. Agendar cria cópia do fluxo atual; sem credenciais. Processo app.py ativo, verifica a cada 10 segundos; atraso acima de 10 minutos é ignorado, sem recuperar horários perdidos. Uma execução por vez, nunca substitui uma revisão pendente automaticamente. Abra Agendamentos > Atualizar lista > Acompanhar/revisar; resultados em memória, não sobrevivem a reinício. Pode pausar/excluir agendamentos, descartar resultado ou exportar após revisão. Fluxos PDF atuais e nós IA não são agendáveis. Não há gatilho por arquivo, fila persistente, notificações externas ou tentativas automáticas nesta entrega.

### 1.3.1 — OCR de documentos independente
Pasta de trabalho > OCR de documentos: upload de um PDF sem XLSX, 20 MB / 10 páginas. Instale a CLI oficial do PDFCraft uma vez no Codespaces com `bash scripts/install-pdfcraft.sh` (release v0.23.2, SHA-256 fixado para Linux x86_64/aarch64). O adaptador chama `js_enabled` false, `doc_open`, `ocr_words` com force_ocr, idioma pt, 250 dpi, raiz temporária e relatório JSON. Usa OCRS/Tesseract/auto do PDFCraft, sem fallback silencioso. Tesseract português depende de instalação no host. Resultados: campos por rótulos, candidatos monetários literais sem soma automática, página/linha, confiança da palavra e caixas no JSON, texto copiável, relatório JSON. O agrupamento geométrico de linhas é aproximado e não reconstrução universal de tabelas. Arquivo temporário removido, nenhum envio a Gemini neste módulo. Não armazena PDF nem modifica planilhas. Testes de contrato usam respostas simuladas; CLI real e qualidade OCR exigem teste no host. O instalador usa pacote pré-compilado, não recompila na inicialização.

Teste de integração real (Linux): instale Tesseract português e fontes DejaVu, depois `python scripts/smoke-pdfcraft.py` com as dependências do projeto. Workflow separado PDFCraft OCR integration executa o teste em PDF fictício contendo apenas imagem. O status usa o campo `available` retornado pela CLI e desabilita opções de motores indisponíveis.

### Correção 1.3.2 — PDFCraft v0.23.2
A release da CLI não inclui os dois modelos OCRS. O instalador agora baixa ambos das URLs registradas em ATTRIBUTION.toml da release, verifica SHA-256 e instala inclusive se a CLI já estiver presente. A API ocr_words desta versão limita language a en (sem acentos); OCRS nativo usa en. O modo Tesseract português renderiza com PDFCraft page_render e lê a imagem localmente com Tesseract por/TSV; não afirma usar o OCRS para português. Automático prioriza Tesseract por se instalado, senão OCRS. Status verifica idioma instalado e modelos, indica o motor real. Sem fallback silencioso durante execução. O teste de integração verifica os três modos em PDF digitalizado fictício. Erros mostram etapa da CLI sem incluir conteúdo documental. Não valide valores de OCR sem revisão humana.

### Correção 1.3.3 — faturas e OCR resiliente
Automático prioriza camada textual com layout via pypdf quando todas as páginas possuem texto legível (heurística; imagens podem conter informações adicionais). Modos explícitos continuam OCR real PDFCraft/Rust ou PDFCraft render + Tesseract. Palavras com caixas inválidas não interrompem o documento: texto sem posição preservado separadamente, registros vazios/malformados contados e confiança inválida marcada desconhecida. Candidatos monetários aceitam espaços simples junto à pontuação sem substituir caracteres; porcentagens explícitas excluídas. Campos monetários/datas em colunas adjacentes e próxima linha são sugestões, com evidência e aviso de conferência. Não soma valores, não reconstrói todas as tabelas nem valida classificação contábil. Texto digital não recebe confiança artificial. Testes abrangem fatura fictícia, caixas degeneradas, confiança inválida e leitura digital.

A identificação de cabeçalhos acima de valores usa posições de segmentos (geometria OCR ou espaços da camada textual) e exige candidato único, alinhado e de tipo compatível. Sugestões permanecem marcadas para conferência. Teste adicional cobre fatura em duas colunas.
