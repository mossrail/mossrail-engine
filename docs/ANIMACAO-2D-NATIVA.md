# Animação 2D nativa (§22)

O editor de cena permite revisar poses de sprites na timeline. O sampler
nativo avalia rigs, mistura, transições e apoios com entradas reproduzíveis.
Uma prévia não instala automaticamente uma máquina de animação em todo pawn.

```sh
D=$(mktemp -d)
build/engine animation-2d sample fixtures/animation2d/harpia.json \
  --rig demos/studio/harpia-mesh.rig.json \
  --palette demos/studio/ponte-mesh.scene.json --out "$D/harpia"
build/engine timeline sample fixtures/timeline/field-signal.json 2.75 2
```

O perfil v1 exige `motion`, `frames`, `retarget`, `preview` e
`onion`. Aponte cada estado para um clip ou para uma mistura 1D dirigida
por parâmetro. Transições cruzam amostras em ticks; o JSON por frame mostra
pesos, estado, cursor, pose e eventos. Um cue não executa comandos. Se o
mesmo clip aparece dos dois lados, o cursor da amostra dominante conduz
seus cues. A timeline nativa suporta propriedades numéricas e curvas
step, linear, ease, ease-in e ease-out.

O motor mistura ângulos locais com braços de comprimento fixo. A ordem é:
mistura, camadas e máscaras (até quatro por frame), retarget opcional,
então IK procedural. Com `--target-rig`, declare o mapa de ossos
alvo→origem; preserve a hierarquia correspondente. O retarget preserva
dimensões e limites do destino. Use `retarget:null` quando inexistente.
O IK resolve cadeias adjacentes de dois segmentos, mede o erro e indica
se o contato ficou a até um pixel. Não é um solver corporal geral.

`--palette` e `--out` formam um par. O preview usa artes já aprovadas
para produzir PNGs de 320×180. O quadro corrente mantém as cores; onion
skin sobrepõe os adjacentes tingidos. Não há vizinho inventado nos
extremos. O perfil suporta 360 amostras e 32 prévias selecionadas.

No editor, vincule um PNG ao nó e ajuste quadros se for spritesheet.
Grave poses de posição, escala e rotação e mova o cursor de tempo.
Essa aba usa interpolação linear e não sobrescreve a base. A interface
nativa também troca cels por relógio (e respeita movimento reduzido).
O sampler não muda o desenho do editor, a UI do jogo nem implanta um
editor visual de curvas, blend ou retarget.
