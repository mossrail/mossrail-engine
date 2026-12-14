# Edição de cenas no editor local 2D

O arquivo `tools/scene-editor.html` continua autônomo e offline. As
ferramentas desta rodada acrescentam ações e controles interativos, sem
criar uma nova arte ou redesenhar a interface de referência.

| Operação | Onde usar | O que faz |
| --- | --- | --- |
| Gizmos | Palco → Posição, Rotação, Escala → Local/Global | Arraste a alça ou use as setas quando focada. A edição é uma única operação de undo. A engine não armazena cisalhamento; uma transformação global que o exigiria é recusada. |
| Pivô | Inspetor → Renderizador de Sprite | Ajusta X/Y em pixels do quadro e exporta o pivô no mesmo formato usado pelos sprites. |
| Encaixe | Palco → Encaixe | Grade com passo definido, canto de sprite/colisor e borda projetada. Alt suspende temporariamente. Veja [encaixe](EDITOR-SCENE-SNAP.md). |
| Organizar | Editar → Organizar seleção | Alinha/distribui origens mundiais, agrupa irmãos, duplica subárvores com IDs/colisores/poses remapeados, materializa um prefab JSON no pai selecionado. Não há link vivo ao prefab. |
| Selecionar e proteger | Hierarquia → Tipo / Região / Isolar / Ocultar / Bloquear | Região usa limites projetados ou pivô do nó vazio, Shift soma. Bloqueio protege o ramo e impede mutações de seus ancestrais que o moveriam. São estados locais da sessão; não alteram o JSON ou jogo. |
| Medir e desenhar guias | Ferramentas → Medidas e geometria | Régua em unidades mundiais, splines Catmull–Rom e regiões AABB de autoria. Veja [geometria](EDITOR-SCENE-GEOMETRY.md). |
| Terreno | Assets → Editar terreno 2D | Cria ou redimensiona mapa de tiles, edita paleta, preenche áreas contíguas e usa o pincel existente. Veja [terreno](EDITOR-SCENE-TERRAIN.md). |
| Colisores | Inspetor / Ferramentas → Mostrar colisores | Edita propriedades e exibe as AABBs mundiais resolvidas. O jogo nativo já consome esses colisores estáticos. |
| Efeitos e animação | Editar → Prévia de efeitos / aba Prévia / Linha de animação | Configura uma luz radial e uma emissão de partículas com tempo determinístico; a linha de animação controla a pose e o tempo da emissão. O botão Ouvir toca uma nota quadrada configurável por MIDI e volume, apenas por gesto explícito. |

Os dados de guia `editor_geometry` e a receita `editor_effects` vão no
JSON e são validados antes de importação, reaproveitando undo, autosave
e recuperação. O overlay de edição não é o renderer do jogo. As guias
spline continuam de autoria; volumes e efeitos agora também têm consumo
no runtime 2D. Não há teste de áudio em hardware ou Android físico.

## Prova reproduzível

```sh
CHROMIUM=/caminho/chromium make test-editor-scene-authoring
```

A suíte passa pela interface real em Chromium offline. Os casos relevantes
validam o JSON exportado com `engine scene-graph resolve`. As suítes de runtime reproduzem cenas jogáveis e verificam a saída nativa e portátil.

## Integração com as cenas jogáveis

- Para jogos de plataforma e RPG top-down, indique o arquivo exportado em
  `collision_scene` no manifesto do projeto. O resolvedor nativo carrega
  colisores estáticos, volumes de evento e a receita de efeitos; o arquivo
  não precisa ser reescrito. Splines continuam sendo guias de autoria.
- Volumes emitem entrada e saída do jogador e aparecem na telemetria.
  Não são sólidos e não substituem scripts de resposta do jogo.
- A luz usa aproximação com 16 intensidades na paleta da engine; partículas
  são calculadas a partir do tick, sem afetar física. O Mixer nativo
  toca a nota definida na cena. A edição Canvas/Web Audio é uma prévia
  rápida, não uma promessa de pixels ou amostras idênticos à prévia do jogo.
- **Editar → Planejar instâncias ligadas** registra arquivos e SHA-256.
  `mossrail prefab validate` valida e `mossrail prefab materialize` resolve
  o manifesto em uma cena. Quando a fonte muda, é preciso revisar e
  atualizar a revisão; não existe sincronização viva durante o jogo.
- **Ferramentas → Abrir editor espacial 3D** trabalha com a sessão 3D
  e a maquete nativas. O heightfield editável pela CLI exporta malha
  para a maquete. Não é um novo sistema de terreno físico 3D.
