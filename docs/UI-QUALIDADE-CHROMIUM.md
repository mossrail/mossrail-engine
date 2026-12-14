# Gate visual do editor Web em Chromium

Este gate verifica a UI HTML real do editor Mossrail, em arquivo local
e sem acesso à rede. Não se baseia em uma mockup. Abre a cena e aciona
a aba **Prévia** pelo controle do editor; a prévia continua sendo do
editor, não um teste do jogo exportado.

```sh
CHROMIUM=/caminho/para/chromium \
  node tools/mossrail_ui_visual_quality.cjs --self-test > qualidade-ui.json

# Teste do CLI, inclusive código de saída de uma regressão persistida em cópia.
CHROMIUM=/caminho/para/chromium \
  node tests/test_mossrail_ui_visual_quality.cjs
```

Requer Node.js, Playwright e Chromium. Pode usar `--editor /caminho/editor.html`
para outro bundle local do mesmo editor e `--chromium BIN` no lugar da
variável. O gate retorna 0 se passar, 1 para regressões e 2 para falha
de ambiente/uso. A saída JSON inclui versão do Chromium, SHA-256 do
arquivo, caixa medida dos controles, fontes reais, findings por perfil
e o resultado das injeções de teste. O arquivo original não é alterado.

## Contratos medidos

| Recorte | Oráculo no navegador |
| --- | --- |
| Texto | Retângulos de texto retornados por DOM Range e limites de ancestrais que cortam o conteúdo. Abrange marca, abas de cena/prévia/projeto e navegação fixa de retrato. |
| Fonte | Famílias com glifos efetivamente usados, via DevTools; FontFaceSet para faces declaradas; indicador de fallback indevido ou carregamento falho. As famílias genéricas do CSS são intencionais. |
| Overflow | Largura de conteúdo do documento deve caber no viewport CSS esperado. Rolar na vertical é permitido no layout móvel. |
| Tamanho e proporção | O palco tem mínimo por perfil, o canvas preenche seu viewport e o buffer segue largura/altura CSS e DPR limitado a 2, sem distorção da proporção. Controles medidos têm mínimos explícitos. |
| Safe area | Em retrato, simula 24 px na base: os quatro atalhos medidos devem ter pelo menos 44×44 px e ficar fora da faixa. O dock deve reservar a área com padding e a meta viewport deve conter `viewport-fit=cover`. |

São **seis capturas de estado DOM**: Cena e Prévia em desktop
1280×850 (DPR 1), telefone retrato 390×844 (DPR emulado 3) e telefone
paisagem 844×390 (DPR emulado 2). Não são capturas de
dispositivos físicos. Sem suporte à API de insets do Chromium, o teste
substitui apenas `env(safe-area-inset-*)` no CSS em memória pelo valor
sintético correspondente, mantendo a regra de layout. O relatório
marca `css-synthetic` ou, se a API for funcional e confirmada por
leitura de CSS, `cdp-environment`. No perfil de paisagem atual o gate
não simula recorte lateral: testa overflow e geometria, não notch.

`--self-test` injeta sete falhas em contextos descartáveis:
clipping de um texto, fonte declarada inválida, overflow na raiz, buffer
do canvas deformado, palco reduzido, alvo móvel pequeno e perda do recuo
do dock. Cada caso exige o diagnóstico esperado no seletor certo.
O teste de CLI repete também clipping numa cópia em disco e exige
saída não zero. O recorte não julga nomes intencionalmente truncados
na árvore/notas, visão de leitor de tela, fontes de todos os idiomas,
render de GPU nem artes de jogo fora do editor.
