# UI/UX e design system (SG-96)

O mockup pinado do ImageGen orienta o título de alto contraste, o aviso
âmbar, os dois painéis e a hierarquia dos botões. A imagem da rua no
painel é preservada do estudo visual do ImageGen. O protótipo web usa
tokens CSS, componentes em HTML semântico e o mesmo controlador de
estados para teclado, touch e gamepad. O primeiro erro é uma simulação
local de falha de operação; a segunda tentativa conclui sem rede.
O foco fica visível e o modo de movimento reduzido suprime animações.

```sh
# Playwright + navegador Chromium instalado, sem rede durante o cenário.
node tests/acceptance_studio_ui.cjs /tmp/ronda-ui
# Para navegador autônomo, MOSSRAIL_CHROMIUM=/caminho/binario
node tests/acceptance_studio_ui.cjs >/tmp/ronda-ui-observed.json
python tools/mossrail_studio_ui_benchmark.py /tmp/ronda-ui-observed.json
```

O aceite em Chromium verifica desktop, retrato e paisagem, estados de
ponteiro, foco, teclado, toque emulado, gamepad injetado, região de aviso
e erro, consistência da hierarquia, texto sem overflow e encaixe com áreas
seguras CSS simuladas. A comparação ao mockup usa posições do raster
confrontadas com a geometria DOM, não equivalência de pixels. Este painel
não foi publicado nem conectado a contas, saves ou dispositivo físico.
