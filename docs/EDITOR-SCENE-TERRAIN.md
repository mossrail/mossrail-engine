# Terreno 2D no editor

Abra **Assets → Editar terreno 2D**. Em uma cena sem mapa, configure
colunas, linhas e unidades por tile (1 a 256 de cada) e use **Criar grade
vazia**. A grade tem um símbolo inicial `#` cadastrado no pincel; as
células começam transparentes, não preenchidas.

- **Aplicar grade** preserva células nas interseções das dimensões antigas
  e novas e preenche a expansão com um símbolo fora da paleta. A origem
  mundial do tilemap não muda. Alterar as unidades por tile muda a área
  mundial coberta, mas não reamostra a matriz. Para cortar células
  coloridas durante a redução, marque **Permitir cortar tiles**.
- **Salvar cor** adiciona ou recolore um símbolo ASCII visível com
  hexadecimal `#RRGGBB`. Células que já têm o símbolo passam a usar a
  nova cor, inclusive se anteriormente esse símbolo era transparente.
  Uma cor só pode ser excluída quando nenhuma célula usa seu símbolo.
- **Preencher** muda a região contígua ao ponto de coluna X, linha Y
  (os índices começam em 0), com vizinhança de quatro lados. Para
  limpar uma região, escolha a opção vazia. Para pintar tiles
  individuais, feche a janela e use o pincel já existente no Palco.

O módulo só altera `visual.map` e usa o contrato existente
`{tile,rows,palette}`, o histórico e a mesma renderização do editor.
**Abrir mapa** e o JSON da cena continuam interoperáveis. Para matrizes
importadas com linhas de tamanhos diferentes, redimensionar estabelece
a nova largura e preenche as lacunas com transparência. Se uma linha
importada usa símbolos Unicode de duas unidades, os comandos novos
não a editam; o modelo de pintura existente indexa por unidade UTF-16.
Uma grade tem até 65.536 células. Nenhum novo asset visual é gerado:
paleta e matriz são dados funcionais do tilemap.

Não implementa terreno 3D, heightmap, alturas, mesclagem de textura
ou física. Pintar um símbolo não cria colisores automaticamente.

## Prova Chromium

```sh
OFICINA_CHROMIUM=/caminho/chromium node tests/test_mossrail_editor_scene_terrain.cjs
```

A suíte entra na Mesa, cria e colore uma grade, testa preenchimento
conectado, recorte protegido e remoção de cor em uso, pinta com o pincel
original no canvas real e confere exportação, undo/redo, recarga e
importação de um mapa JSON avulso com expansão.
