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
