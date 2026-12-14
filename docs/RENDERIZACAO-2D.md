# Renderização 2D e 2.5D

O renderizador offline aceita uma cena JSON e um tick. Não precisa de servidor
gráfico, internet nem dispositivo de áudio. Ele pode renderizar uma composição
nova com arte existente ou receber um frame PNG do renderizador nativo,
recompondo-o numa cadeia de texturas. Não altera a cena, a arte de origem,
a interface do editor nem o estado da simulação.

```sh
./mossrail render2d render --scene fixtures/render2d/workshop.json --tick 4
./mossrail render2d render --scene fixtures/render2d/workshop.json --tick 4 --format png > /tmp/workshop.png
```

Python e Pillow são necessários para o passe CPU e para leitura/gravação de
PNG. O passe opcional GLES usa EGL Mesa local (OpenGL ES ≥3.1), inclusive
llvmpipe sem GPU física. Use `MESA_SHADER_CACHE_DISABLE=true` quando a pasta
de cache do usuário não for gravável.

## Contrato da cena

- `schema: "mossrail.render2d/v1"`, `passes` em ordem e `present` com o
  nome de um alvo concluído. Máximo de 12 passes, 8.192 comandos expandidos
  e quatro milhões de pixels por saída. IDs são únicos; só passes já
  concluídos podem ser amostrados. O relatório informa dimensões, contagens,
  SHA-256 RGBA e, quando aplicável, lote e driver GLES.
- `sprites` aceita PNG estático RGBA (ou convertido a RGBA), `path` relativo
  ao projeto e opcional `sha256` pinado. `sheets` aceita os mesmos campos
  e `sprites` internos com retângulos inteiros `[x,y,w,h]`. Cópia exata,
  sem alterar as cores, sem filtragem ou reamostragem.
- Um passe recebe `id`, `size:[w,h]` e, opcionalmente, `clear:[r,g,b,a]`,
  `camera:{x,y,zoom}`, `parallax`, `pixel_snap` e `y_sort`.
  A posição no raster é `(mundo - origem * parallax) * zoom`. Zoom inteiro
  1–8, nearest neighbor; snap arredonda ao inteiro mais próximo, metade
  para cima. Sem snap, mantém subpixel na projeção e usa piso ao rasterizar.
- Em `commands`, cada sprite/alvo recebe `sprite` e `at:[x,y]`; os
  campos opcionais `layer`, `depth`, `sort_y` e `elevation` separam
  camada, profundidade e altura visual. A altura desloca só o desenho:
  o ponto de contato no chão continua definindo a ordem Y. O desempate é
  a ordem do comando. A projeção isométrica está no tilemap; o 2.5D deste
  passe não simula câmera perspectiva ou colisões em malhas.
- `tiles` recebe grupos `{map,layer?,depth?}` com mapa
  `{layout,origin,size,rows,tiles}`. O layout é `orthogonal`,
  `isometric` ou `hex` (flat-top, colunas ímpares deslocadas para baixo).
  `rows` é retangular, usa IDs ou nulo; definições têm `sprite` e podem
  ter `animation:[{sprite,ticks}]`, `terrain` e `variants`.
  A regra de adjacência por terreno usa máscaras decimais: N/E/S/W ou
  N/NE/SE/S/SW/NW em hex. A variante do vizinho prevalece sobre a
  animação do tile; sem correspondência usa a animação ou sprite base.
- CPU: `flip_x`, `flip_y`, `alpha` (0–255), `clip:[x,y,w,h]` em
  pixels do destino, `mask` RGBA com as mesmas dimensões da fonte e
  `blend: normal|add|multiply|screen`. Máscara multiplica a cobertura
  pelo canal alfa, sem deslocar a máscara junto com o recorte. O compositor
  usa alfa reto e arredondamento inteiro, sem reordenar o resultado por lote.
- `material:{tint:[r,g,b,a],shader?}` seleciona `tint` (padrão),
  `monochrome` (pesos 77/150/29) ou `invert`. CPU implementa a referência
  dos três; `backend:"gles-batch"` usa um vertex/fragment shader real e
  `glDrawArraysInstanced` para uma textura atlas 1.024². Essa via só aceita
  sprites cutout (alfa 0/255), blend normal, sem máscara, clip explícito,
  flips ou alfa de material parcial. O CPU cobre composições que não cabem
  nela. Não há execução de código GLSL enviado pela cena.
- `primitives:[{shape,layer?,depth?}]` aceita polígono simples sólido
  `{type:"polygon",points,fill}`, linha `{type:"polyline",points,rgba,width}`,
  trilha com pontos `{at,tick}` e `window`, decal com `sprite`/posição,
  e partículas de sprite com `points:[{at,tick,life}]`. A trilha desenha
  pares vivos com redução de alfa pela idade; linhas consecutivas podem
  compor duas vezes na junção. Não se trata de importador SVG ou simulação
  de partículas; o emissor pode fornecer posições por tick.
- `lighting:{ambient,lights,blockers}` opera depois da composição.
  As luzes são `{x,y,radius,height,color,intensity}` em pixels de tela
  (intensidade 0–1000), bloqueadores são retângulos `{x,y,w,h}`.
  `normals` aponta para textura da mesma dimensão, em que RGB codifica
  normal XYZ (Y para baixo, Z para a câmera) e alfa zero usa a normal plana.
  Sombras traçam o segmento da luz ao pixel; as cores são tratadas em
  espaço de bytes sem HDR. Não se misturam normais de vários sprites
  automaticamente: a textura pode ser um alvo concluído em passe anterior.
- `postprocess` aceita lista ordenada de `palette` (`colors` RGB),
  `grade` (`light_rgb`, `light_strength_ppm`, `saturation_pct`,
  `contrast_pct`) e `scale` (`factor` inteiro 1–8). O pós mantém alfa;
  `scale` replica pixels sem interpolação. O render também aceita resolução
  nativa alta dentro do orçamento, inclusive 1.920×1.080 sem redimensionar.

## Testes locais

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p 'test_render2d_*.py'
MOSSRAIL_TEST_ENGINE=/caminho/engine PYTHONDONTWRITEBYTECODE=1 python3 tests/test_mossrail_render2d.py
```

O segundo comando verifica o CLI, arte de exemplo existente, recortes
pixel a pixel, três grids, alteração temporal, sobreposição e rejeições.
Também compara CPU e GLES RGBA a RGBA, e passa Clareira nativa de 480×270
por duas texturas sem alterar nenhum canal. Integração por PNG: não é
substituição do loop de rasterização do executável C++, e não foi validada
em GPU física ou num APK.
