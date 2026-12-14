# CLI de operações da Mossrail (§5)

A interface é local, não interativa e não usa um modelo externo. Consulte
`./mossrail --version`, `./mossrail capabilities`,
`./mossrail tool list` e `./mossrail tool schema NOME`. O catálogo
distingue ferramentas que o roteador executa de domínios que têm um
comando dedicado. Um encaminhamento não equivale a executar esse
comando. A referência inclui os dois: `./mossrail docs index`.

```sh
./mossrail tool run NOME --request PEDIDO.json
./mossrail batch --plan PLANO.json --format jsonl
./mossrail completion bash > mossrail-completion.bash
./mossrail completion zsh > _mossrail
```

Pedidos e planos são relativos ao workspace. A lista e os schemas
orientam as entradas. As operações nativas usam recursos locais
verificados e não executam comandos arbitrários recebidos como dados.
O autocomplete é estático; gerar ou carregar o script não roda
um plano, não altera um projeto e não consulta serviços.

## Lotes e transações

Um plano v1 declara `steps` em ordem com `id`, `method` e `params`.
Consultas e validações não escrevem por padrão. Um plano que termina
em `scene.apply` exige autorização explícita `--apply` ou
`--dry-run`; neste último modo a operação calcula a proposta sem
gravar. Uma escrita terminal usa a revisão esperada e um ator
explícito. Versão desatualizada não sobrescreve a cena. Consulte
`mossrail scene history` e use `scene revert` com a revisão atual
e o recibo, quando for necessário desfazer uma transação.

`--timeout-ms` e `--cancel-file` são verificados entre passos;
cancelar não despublica uma transação já confirmada. O arquivo
marcador é relativo ao workspace. A consulta existente aceita filtros,
campos, limite e offset. O lote aceita JSON, JSONL e texto compacto,
com resumo em `--quiet` e códigos em texto detalhado em `--verbose`.
Os erros têm códigos estáveis. O comando retorna sucesso ao terminar,
124 por prazo ou 130 por cancelamento; conflitos e entradas inválidas
são resultados distintos.

## Entradas especializadas

Os nomes de domínio da especificação são conceituais. Para inicializar
um template nativo, use `build/engine --new NOVO --template topdown-rpg`.
O kit de projeto é `./mossrail project init --id ID --source SEED`.
`make` compila as fontes. O fluxo `mossrail cycle review` prepara um
candidato auditável; `cycle export` requer aprovação pelo hash e um
destino novo. `tools/scene_bundle.py` empacota dependências de uma
cena, não um jogo instalável. `tools/build_portable_runtime.py` é o
build Web nativo; `tools/export_game.py` exporta um build existente
conforme seu manifesto. Use o comando dedicado indicado pelo catálogo
para cada efeito esperado e confira o artefato antes de publicar.

Exemplo de consulta paginada no lote:

```json
{"version":1,"steps":[{"id":"sprites","method":"scene.query","params":{"path":"demos/scene-visual/clareira.json","has":"sprite","fields":["id","world"],"offset":0,"limit":2}}]}
```

Se a resposta se perder depois de uma gravação solicitada, consulte a
revisão e o histórico antes de tentar de novo. O hash do plano identifica
o pedido, mas não é uma chave global de idempotência.
