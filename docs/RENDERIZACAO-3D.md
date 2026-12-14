# Renderização 3D headless

A CLI roda no Linux com Mesa EGL/OpenGL e não precisa de servidor gráfico.
A rota nativa Space3D original permanece para o jogo. O pipeline abaixo é um
renderer offscreen opt-in para produzir e conferir cenas, materiais e frames
3D, sem misturar sua inicialização ao runtime 2D.

```sh
./mossrail render3d visibility --job fixtures/render3d/maquette-deferred.json
./mossrail render3d present --job fixtures/render3d/maquette-stereo-p3.json --format png > estereo.png
./mossrail render3d post --job fixtures/render3d/maquette-post.json --format png > efeitos.png
./mossrail render3d displays --job fixtures/render3d/maquette-displays.json --format zip > monitores.zip
python3 tests/acceptance_render3d.py
```

A prova integrada usa os mesmos documentos do checkout. A execução opcional
de pose/skinning requer `build/engine`; as janelas de verificação requerem
SDL2. Instale as dependências locais Linux já listadas no projeto, incluindo
Mesa EGL/OpenGL e Pillow. A prova não faz download, não usa conta e não altera
os arquivos de origem.

## Cena, materiais e grafo

- A matriz de câmera é OpenGL clip-from-world em 16 números por coluna. O olho,
  a distância máxima e um alvo de até 1.024 × 1.024 são explícitos. Os jobs
  recebem uma maquete v1, um stream de páginas pinadas, uma árvore virtual,
  um heightfield ou um frame já avaliado de um plano de animação.
- Forward GGX/Smith/Schlick em RGBA16F linear. O mesmo contrato no deferred
  grava posição e normal no G-buffer e faz uma passagem fullscreen de luz;
  compara seus pixels com o forward. Forward+ usa listas de luzes por cluster
  produzidas por compute, verificadas contra um oráculo CPU e de fato lidas no
  fragment shader. Esse modo exige câmera perspectiva transladada sem rotação.
- Cor-base linear, emissivo, metalicidade, rugosidade, clear coat e lobos
  anisotrópico, cabelo, tecido e pele. A textura de cor é sRGB e a vegetação
  pode descartar pixels por alfa. O resolve subsuperficial usa um AOV difuso
  separado do Mesa, difusão Gaussiana por canal e máscara de objeto/profundidade;
  não espalha especular ou emissivo e não é dispersão volumétrica de pele.
- Visibilidade em compute por distância e seis planos, compactação estável e
  `glDrawArraysIndirect`; com paginamento de meshlets há registros de compute
  consumidos por `glMultiDrawElementsIndirect`, além de posições e índices
  compartilhados. As listas atravessam um readback/upload entre contextos EGL,
  não é um sistema zero-copy nem uma medição de ganho em GPU física. Seleção
  opcional de ocultação usa profundidade opaca atual do Mesa e Hi-Z conservador
  de máximo na CPU. Não usa profundidade obsoleta.
- O grafo seleciona passes válidos de produtor único e coloca barreiras
  GL de SSBO, comandos e leituras. Não alega execução concorrente/aliasing.
- Declarações de transparência, vidro e água compõem cor linear com teste
  de profundidade; a refração só amostra o buffer opaco em espaço de tela.
  Decalques reconstroem posição 3D e projetam textura pinada num volume.
  Volumes homogêneos usam extinção e espalhamento de fonte constante; não
  simulam sombras volumétricas, múltiplos espalhamentos ou ótica espectral.
  O pipeline de efeitos compõe decalques na base opaca, depois a ótica e por
  fim o meio volumétrico recortado pela profundidade opaca. Não resolve
  interseções de superfícies transparentes dentro de volumes de forma geral.
- Ray tracing e path tracing são opcionais na especificação e não são
  apresentados como modos deste renderer.

## Recursos residentes

- LOD/HLOD com peças autoradas, limites espacial e de triângulos, além de
  hierarquia de páginas com erro projetado e corte: um pai só é trocado quando
  **todos** os filhos cabem. Pin SHA-256, orçamento por bytes, revalidação de
  bounds e falha fechada sem desenhar meia geometria. Uma árvore transladada
  por draw no modo virtual; o exemplo detalha a mesma maquete de 4 para 16
  triângulos. O trabalho usa malhas existentes ou subdivisão técnica, não
  cria arte final automaticamente.
- No mesh stream, revisão antiga e página corrompida não publicam novo
  estado. O exemplo carrega, despeja e relê a mesma página e preserva o
  render. A residência contabilizada é do arquivo pinado na CPU, não
  memória total de GPU.
- Virtual texture usa páginas PNG pinadas em uma tabela GPU e array sRGB;
  o shader resolve o texel virtual a partir da página residente e seu
  deslocamento. Tiles não mapeados são transparentes. O cache CPU tem LRU e
  amostragem explícita de mip superior quando a página não foi declarada;
  neste job GPU o conjunto de páginas/mip é configurado, não predito pelo
  hardware. Os exemplos carregam uma ou duas páginas reais existentes.

## Câmeras, cor e janelas

- Câmeras independentes, layout/PiP, duas vistas estéreo paralelas e destinos
  distintos. HDR linear conservado no framebuffer; saída PNG RGBA8 com
  exposição e mapeamento tonal, linear sRGB, sRGB ou Display-P3. Conversão
  baseada em [CSS Color 4](https://www.w3.org/TR/css-color-4/#color-conversion-code);
  o PNG P3 usa [cICP](https://www.w3.org/TR/png-3/#cICP). PNG não equivale
  a HDR habilitado num monitor.
- `displays --format zip` exporta saídas independentes. Para apresentar
  numa sessão desktop local, use `--show-seconds 4 --display-index left=0
  --display-index right=1` conforme índices SDL disponíveis. Sem opção,
  nenhum desktop é acionado. O teste usa **duas janelas SDL dummy**, não
  dois monitores físicos. O caminho SDL recebe sRGB; exporte outros espaços
  como arquivo. Sem headset, sem validação física e sem publicação.
