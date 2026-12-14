# Feedback visual verificável (§10)

O feedback visual registra quadros e metadados locais em condições
controladas. Ele serve para revisar uma alteração e acompanhar
regressões, não para substituir julgamento de composição, leitura
ou animação. Os PNGs produzidos são capturas técnicas; o fluxo não
gera arte, não altera o editor e não atualiza a cena original.

## Capturar gameplay nativo 2D

~~~sh
./mossrail --workspace ROOT --engine ABS feedback capture \
  --project PROJETO_RELATIVO.json --input ENTRADA_RELATIVA.json \
  --frames 10,60 --out SAIDA_NOVA
~~~

Use um executável nativo confiável, projeto e entrada já conhecidos.
A captura é offscreen. Para reproduzir um quadro, registre a revisão
dos arquivos, a seed do projeto, o roteiro e o número do quadro.
Os metadados e overlays permitem relacionar o que o motor registrou
com a imagem, por exemplo limites de colisores e cobertura de
elementos, sem confundir caixa delimitadora com contorno por pixel.
A cobertura distingue pixels desenhados, pixels no topo, pixels cobertos
por outros sprites, clipping e filtragem por neblina de guerra. A
localização de tela usa o mesmo quadro e deslocamento da câmera. Quando
existe comparação de iluminação, a evidência é a diferença medida para
um quadro neutro pareado no mesmo tamanho, não luz inferida do PNG.

O seletor `--frames` recebe índices de tick nativo separados por vírgula.

Opções:

- `--region X Y W H`: recorte em pixels da captura nativa. O fluxo
  não redimensiona nem interpola; não compare com recorte feito
  em outra escala.
- `--route ARQUIVO_RELATIVO.json`: rota para sobreposição a partir
  das posições de mundo declaradas na evidência, por exemplo
  `{"points":[[131,120],[160,120],[180,100]]}`. Uma linha na tela
  não prova que um personagem percorreu o caminho, a menos que a
  fonte da rota seja a própria trajetória observada.
- `--reference REFERENCIA_RELATIVA.png`: compara o último quadro nativo completo da lista em RGBA
  com um PNG local anterior. Dimensões devem corresponder; não há ajuste de
  resolução ou reamostragem. Fixe o quadro completo correspondente
  antes de interpretar a diferença.
- `--lighting`: pede uma comparação pareada com o render nativo
  neutro alinhado, não a visualização de uma luz que o motor não calculou.

O relatório `feedback.json` liga cada quadro a arquivos e metadados;
a gravação nativa curta, quando produzida, sai em `animation.gif`.
Guarde quadros e overlays separados. Um limite de colisor não prova
dano, acerto ou visibilidade de um sprite; leia o metadado junto
com a imagem e o teste de gameplay.

## Inspeção espacial no renderer CPU

~~~sh
./mossrail --workspace ROOT --engine ABS feedback spatial \
  --scene CENA_RELATIVA.json --out SAIDA_NOVA
~~~

O fluxo usa a sessão nativa `workshop session3d` com `debug:true`.
O protocolo da sessão pode devolver, além do quadro, tamanho e
contexto, os buffers `depth_u8`, `normal_rgb8` e `overdraw_u8`.
São dados diagnósticos do renderer CPU. Leia profundidade, normais
e sobreposição de acordo com a codificação do relatório; não
confunda o byte de profundidade com metros, nem overdraw com tempo
de GPU. Se o renderer está em modo unlit, a informação sobre
iluminação é justamente essa condição explícita, não uma estimativa
de luz inferida pela cor.

## Inspeção do editor no navegador

~~~sh
node tools/mossrail_feedback_ui.cjs --out SAIDA_NOVA
~~~

Com Node.js, Playwright e Chromium disponíveis (opcionalmente
indique o executável em `CHROMIUM`), o coletor visita o editor real localmente e gera prova de tela e
semântica em viewport de desktop e celular. A emulação do navegador
não comprova um aparelho físico. A árvore é uma aproximação de papéis e nomes pelo DOM,
não a árvore de acessibilidade do sistema operacional. Leia geometria
e semântica como observações do estado capturado, sem presumir que todos os
controles, temas e trajetórias foram examinados. Não há publicação
ou modificação do editor.

## Exemplo reproduzível

Da raiz do pacote, com a engine já construída, use uma captura
da Ronda Neon e uma inspeção espacial da fixture de terraço:

~~~sh
set -eu
lab=$(mktemp -d)
engine="$PWD/build/engine"
./mossrail --workspace . --engine "$engine" feedback capture \
  --project demos/portable/ronda-neon/project.json \
  --input demos/portable/ronda-neon/input.json \
  --frames 10,60 --out "$lab/ronda"
./mossrail --workspace . --engine "$engine" feedback spatial \
  --scene fixtures/workshop/scene-space-terrace.json --out "$lab/espaco"
printf 'Capturas e relatórios: %s\n' "$lab"
~~~

Para conferir uma regressão, rode a mesma captura com o roteiro
alterado e use uma referência do mesmo quadro. Não escolha a
referência a partir da própria versão em revisão. Compare o dado
de cobertura e as caixas de controle com a cena, não uma sobreposição
técnica misturada ao PNG final.
