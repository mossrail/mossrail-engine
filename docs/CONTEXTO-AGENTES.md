# Contexto enxuto para agentes

Use `./mossrail context --help` no checkout em execução. Escolha poucos
campos e uma página pequena antes de trazer cenas, arte ou documentação
inteiras para o contexto. Tudo roda localmente.

- [**query**](COMPACT-SCENE-QUERY.md): filtra o grafo e repete nomes de campo apenas uma vez.
  Continue usando o cursor opaco retornado, com a mesma seleção.
- [**summary/delta**](CONTEXTO-DELTA.md): resume a árvore em profundidade controlada ou
  compara duas revisões. Use um `agent_uid` explícito para ligar a
  identidade antes/depois de renomear. Sem esse UID, a troca do nome
  aparece honestamente como remoção e adição.
- [**index**](PROJECT-INDEX-CACHE.md): projeta só fontes selecionadas. Por padrão não grava; use
  `--cache` explicitamente para reaproveitar projeções em outro processo.
- **gather:** agrupa de 1 a 12 operações de leitura. Cada item escolhe
  ferramentas concretas, linhas de documentação indexada, ou resume
  erros repetidos de JSON Lines autorizado no workspace. Nem o plano nem
  o log são executados. A leitura de docs verifica o SHA-256 do índice.

## Documentação e diagnósticos em uma resposta

Salve um plano no workspace:

```json
{
  "schema": "mossrail.context-plan/v1",
  "operations": [
    {"op":"tools","names":["scene.inspect","scene.query"]},
    {"op":"doc","path":"docs/AGENT-OPERATIONS.md","line":1,"lines":8},
    {"op":"diagnostics","path":"erros.jsonl","limit":5}
  ]
}
```

Execute `./mossrail --workspace PROJETO context gather --plan plano.json --max-bytes 4096`.
No passo de diagnóstico, informe um arquivo JSONL local com objetos
`code,severity` e, opcionalmente, `message,detail,file,line,time,fields`.
A resposta só inclui grupos por código/severidade, contagens, primeira
e última linha do arquivo e SHA-256; não inclui texto bruto nem caminhos
copiados de dentro dos eventos. Não é uma recomendação de upload.
Campos extras não previstos são recusados. Se o orçamento não couber,
o comando falha sem emitir bundle parcial; reduza o recorte.

As provas medem bytes UTF-8 e, se informado pelo benchmark, uma
estimativa explicitamente rotulada. A contagem real de tokens depende
do tokenizer e do modelo. Menos bytes não prova latência ou preço.

## Reproduzir a prova

`make test-agent-context` cobre os cursores, a edição que faz um cursor
ficar antigo, o cache que atravessa dois processos, o limite de saída e
a compactação sem texto bruto. Veja [o benchmark](EFICIENCIA-AGENTES.md)
para medir uma tarefa antes de trocar a API.
