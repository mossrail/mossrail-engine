# Produção local

O plano versionado da Mossrail junta o roadmap, marcos, tarefas e dependências
a requisitos, arquivos, commits, provas de testes, assets e cenas. Registra
decisões, problemas, riscos e regressões separadamente. O exemplo
[`fixtures/production/mossrail.json`](../fixtures/production/mossrail.json)
usa evidências do desenvolvimento da própria engine, não resultados inventados.
O [schema](../schemas/production.schema.json) descreve o formato.

```sh
python3 tools/mossrail_production.py --plan fixtures/production/mossrail.json status
python3 tools/mossrail_production.py --plan fixtures/production/mossrail.json trace
python3 tools/mossrail_production.py --plan fixtures/production/mossrail.json export --format csv
python3 tools/mossrail_production.py --plan WORK.json export > CANDIDATE.json
python3 tools/mossrail_production.py --plan WORK.json preview CANDIDATE.json
```

O status mostra tarefas concluídas por marco, dependências pendentes, riscos,
problemas, resultados de qualidade e regressões em aberto. O relatório de
vínculos usa os 75 tópicos oficiais. Os hashes da prova demonstram integridade
do arquivo citado, não executam o teste. Use `trace --require-git` quando uma
verificação exigir confirmar commits na história Git local, sem acesso remoto.
Arquivos, cenas e assets mantêm status próprio, independente do status da tarefa.
Veja a [prova de rastreabilidade](PRODUCTION-TRACE.md).

Para atualizar o status de uma tarefa, passe a revisão atual retornada por
`status`. Por padrão é só uma prévia. A opção `--apply` grava sob lock local
e recusa se outra edição já mudou a revisão. Concluir uma tarefa exige ainda
que as evidências do plano não tenham erros de rastreabilidade.

```sh
python3 tools/mossrail_production.py --plan WORK.json transition \
  --task TASK-ID --status doing --expect REVISAO
# Com --apply, torna efetiva a mudança validada de status.
```

A troca externa é por arquivos JSON e CSV; o leitor valida e compara um
instantâneo sem escrevê-lo, e não abre serviços de terceiros. Um projeto
pode importar contexto de outro sistema via envelope, com revisão antes de
qualquer edição. A ferramenta não autentica um provedor externo nem afirma
que a inspeção do arquivo prova sua origem. Limites de entrada: 512 KiB para
planos e 1 MiB para envelopes. O checkout público não é alterado.

Testes de ponta a ponta: `python3 tests/test_mossrail_production.py`.
