# Régua, splines e volumes na edição de cenas

**Ferramentas → Medidas e geometria** abre um painel textual sobre o Palco
em **Cena**. Clique/toque no Palco para marcar um ponto mundial ou digite
X e Y e pressione **Adicionar**. O modo impede que essas marcações arrastem
nós. **Último ponto** retira a última âncora do rascunho; **Nova** limpa o
rascunho. **Fechar** abandona o rascunho, não o que já foi salvo.

- **Régua:** dois pontos determinam a distância euclidiana em unidades
  mundiais. Um terceiro ponto inicia outra medida. A medida é transitória.
- **Spline:** adicione até 32 âncoras em ordem; dois pontos formam um trecho
  reto, e com três ou mais pode ser fechada. As curvas Catmull–Rom são
  amostradas em 24 trechos por segmento; o comprimento é aproximado e pode
  exceder a soma das distâncias entre âncoras. Não é um caminho de navegação.
- **Volume 2D:** dois cantos opostos definem uma região retangular alinhada
  aos eixos. Exibe a área mundial. Não cria um colisor, trigger ou volume
  de física automaticamente.

Nomeie e **Salve** a spline ou a região. A lista **Geometrias salvas** da
ferramenta carrega o item para editar suas âncoras/cantos e nome, ou para
excluí-lo. As mudanças usam Desfazer/Refazer do editor e persistem no
JSON da cena e na recuperação normal. Não aparecem na aba Prévia/jogo.

## Dados de autoria

A extensão opcional `editor_geometry` do documento contém
`{ "version": 1, "splines": [], "volumes": [] }`. Cada spline tem
`id,label,closed,points`, e cada volume tem `id,label,min,max`.
Os IDs são únicos entre os dois tipos. Limites: 32 de cada tipo, 32
âncoras por spline, 72 caracteres por nome, coordenadas finitas no
intervalo ±1.000.000. O volume exige ambas as dimensões positivas.
O editor rejeita entradas inválidas antes de gravar. O módulo não
promete preservação por ferramentas externas que reescrevem cenas.
A forma não substitui o pipeline de terrenos, mapeamento 3D ou colliders.

O guia é sobreposição de autoria, renderizado matematicamente por cima
do Palco. Nenhum asset de arte, imagem ou ícone foi criado ou modificado.

## Prova

```sh
OFICINA_CHROMIUM=/caminho/chromium node tests/test_mossrail_editor_scene_geometry.cjs
```

A suíte entra no editor Chromium, mede pontos digitados e selecionados
no canvas, salva spline e volume, prova preservação dos nós e controla
exportação, recarga, importação válida/inválida e undo/redo. Testa também
o oráculo 3–4–5 e a volta exata da spline fechada à primeira âncora.
