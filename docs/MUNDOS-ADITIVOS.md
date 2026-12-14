# Mundos aditivos com âncora (§4)

O compositor monta cenas locais a partir de fragmentos fixados por
SHA-256. Só lê as peças selecionadas, pode reutilizar uma fonte em
várias instâncias e preserva o JSON de origem.

```sh
D=$(mktemp -d)
python3 tools/mossrail_anchored_world.py \
  --manifest fixtures/anchored-world/world.json --plan fixtures/anchored-world/plan.json \
  --engine build/engine --out "$D/mundo"
```

A saída inclui `scene2d.json`, `space3d.json` e `report.json`. O
comando acima também roda o resolvedor 2D nativo e rasteriza
`space3d.png` a partir do mesmo snapshot. O 2D usa X/Z como X/Y.
O 3D desenha caixas com câmera e pawn técnicos; grupos, volumes e nós
não representados pelos adaptadores continuam no relatório. Não é um
renderizador híbrido único. O Space3D existente integra billboards
PNG às caixas nativas; veja [editor espacial](EDITOR-SCENE-SPACE.md).

O manifesto v1 contém `instances:[{id,path,sha256,origin}]` e mapa
`global`. Fragmentos v1 declaram nós, caixas e volumes. Um nó sem pai
usa a origem de sua instância; se tem pai, o vetor `at` é relativo a
esse pai. Use `instancia.no` para um pai em outro fragmento ativo.
Ciclos, pais ausentes, IDs inválidos e arquivos alterados são recusados.
Caixas e volumes são relativos à origem da instância.

Declare a origem XYZ com inteiros ou strings decimais, seis casas,
limite de ±10¹⁶. A subtração exata em Decimal precede a conversão
para o motor. Por exemplo, diferenças de um milionésimo próximas
a 10¹⁵ sobrevivem ao rebase. Os adaptadores ainda impõem seus limites
locais; os IDs qualificados que chegam ao grafo 2D cabem em 128 bytes.
O compositor novo trabalha com translação; as outras transformações
de autoria permanecem nos adaptadores existentes.

Um plano começa com `load`, com `active` e `origin`. Alterar a
seleção monta ou retira partições; o diff lista nós adicionados,
removidos e mudanças relativas à origem. Isso não é streaming
automático por câmera. Um `load` posterior pode declarar
`transition:{ticks:12}`; com `--engine`, a prova de transição
mostra o quadro intermediário determinístico entre duas imagens
nativas. Não é reprodução contínua.

Use `update` para mapas globais ou de objetos persistentes. Ao
desmontar uma peça, o estado já conhecido sobrevive. `save` retorna
um snapshot parcial com versão, pin do manifesto e hash; `restore`
confere os três e aceita IDs persistentes vistos na execução.
Esse snapshot não restaura posições, geometria, timers ou áudio.
Prefabs, variantes e templates usam seus contratos de autoria;
veja [prefabs vinculados](PREFABS-VINCULADOS.md).
