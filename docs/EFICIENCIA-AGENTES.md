# Eficiência de resposta por tarefa

Meça o que o agente precisa ler, não só quantos comandos enviou.
Da raiz, com a engine já compilada:

```sh
python3 tools/mossrail_efficiency_bench.py --engine build/engine
python3 tests/test_mossrail_efficiency_bench.py
```

O benchmark executa a CLI real num diretório temporário. Antes de
comparar custos, exige que os dois caminhos respondam à mesma pergunta,
com IDs, revisão e valores equivalentes. Emite
`mossrail.agent-efficiency/v1`: mensagens com fonte, SHA-256 e bytes,
contadores separados de chamadas de CLI e leituras de arquivo, resposta
normalizada com SHA-256 e economia calculada por tarefa. Não mantém
métricas do usuário, requer modelo ou acessa rede.

| Pergunta | Verboso | Seletivo | Bytes da execução de referência |
|---|---|---|---:|
| Quais as matrizes mundiais dos três nós com sprite? | Uma consulta de todos os campos e nós, filtragem local | Dois lotes de até dois itens, filtro `has sprite`, campos `id,world` | 997 → 425 |
| O que mudou nos transforms locais da Clareira? | Duas leituras dos snapshots autorais, comparação local | Duas páginas de diff com revisão pinada, limite 1 e campo `local` | 201.893 → 1.062 |
| Quais os três rótulos selecionados do mundo ECS nativo? | Uma chamada com resultados e mundo serializado | Mesma chamada com `--summary`, omitindo só o mundo | 8.275 → 342 |

A primeira alternativa seletiva faz uma chamada extra. A segunda troca
duas leituras de arquivo por duas chamadas de CLI; a edição em cópia
temporária é preparação comum e não entra na conta. Na terceira a saída
compacta não serve para quem precisa reutilizar o mundo serializado.

**Unidades.** Conta-se UTF-8 exato de stdout e arquivos lidos, inclusive
formatação e nova linha. O indicador auxiliar é `ceil(bytes/4)` por
mensagem, somado por caminho: não é um tokenizer, não estima com
fidelidade JSON, texto em português ou atlas inline, e não é contagem de
tokens de um provedor. `tokenizer` e `provider_tokens` são nulos. Não
mede entrada/request, latência, inferência, cache, compressão, overhead
MCP/RPC ou cobrança. Redução de bytes não garante ganho de tempo ou
economia em tokens. Estes resultados descrevem as três tarefas, não uma
média do motor ou de todas as sessões de agentes.
