# Diferenças e auditoria locais de cena

As revisões da cena são SHA-256 dos **bytes**. Uma alteração de
formatação troca a revisão mesmo sem mudar o grafo. Estes comandos
de leitura não gravam nem recuperam o diário.

```sh
./mossrail --workspace game scene diff scenes/lake.json \
  --base-revision "$BEFORE" --expected-revision "$CURRENT" \
  --fields world,collider2d_world --kind changed --limit 10
./mossrail --workspace game scene audit scenes/lake.json --expected-revision "$CURRENT"
./mossrail --workspace game scene watch scenes/lake.json --after-revision "$CURRENT" --timeout-ms 1500
```

- **Diff:** a base deve ser a revisão atual ou corresponder a um snapshot
  anterior ainda retido no diário **daquela cena** (`before` de uma transação).
  Um hash `after` que nunca serviu de base e não está mais no arquivo pode
  não ser recuperável. Use `scene history` para inspecionar recibos. A outra
  revisão precisa ser a atual. A comparação não lê assets externos.
- A saída classifica nós por ID em adicionados, removidos e alterados.
  Transformações locais normalizadas e mundiais nativas, AABBs e
  parentesco são observáveis; sprites e trilhas aparecem **só por digest**,
  sem dados de imagem. Renomear aparece como remover/adicionar, não como
  associação inferida. Propriedades desconhecidas, câmera, mapa, ordem
  dos nós e outros metadados também são detectados por digest. Quando
  `--fields` é especificado, `counts` conta mudanças nessa projeção.
  Use `--contains`, `--kind` e `--offset` para paginar; repita os mesmos
  hashes e campos. `byte_identical` é independente do diff semântico.
- **Audit:** valida cada recibo e hash do snapshot retido, e verifica
  ambas as revisões em recibos de revert. Reporta `pending`, a revisão
  da ponta, se a ponta confere com o arquivo atual e lacunas entre
  recibos. Lacuna indica bytes não explicados pela sequência registrada,
  por exemplo após edição fora da CLI; não identifica quem editou.
  Não há assinatura de agente nem proteção contra um administrador que
  reescreva coerentemente todos os arquivos. O lock é cooperativo.
- Enquanto houver escritor ativo, a leitura do diário falha com
  `MR_BUSY`. No caso de recibo pendente, audit apenas indica o estado;
  diff histórico espera uma recuperação por escritor autorizado. O
  comando não resolve conflitos sozinho. `MR_JOURNAL` indica snapshot,
  recibo ou lock inválido. `MR_REVISION_NOT_RETAINED` não indica corrupção.
- **Watch:** compara a revisão atual a cada 250 ms por até 5 s. Retorna
  `changed:false` no timeout. Não grava arquivos e não executa ações. É
  observação amostrada; mudanças revertidas entre duas leituras podem não
  aparecer. Use conexão separada se não quiser bloquear outra chamada.
- Disponível em JSON-RPC como `scene.diff` `scene.audit` e `scene.watch`, e em MCP
  local como `scene_diff` `scene_audit` e `scene_watch` inclusive sem `--allow-write`.
  Para agents, descubra argumentos por `./mossrail capabilities`.

```sh
python3 tests/mossrail_scene_audit.py build/engine
```
