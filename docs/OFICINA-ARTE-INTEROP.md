# Produção artística e intercâmbio (§37)

```sh
./mossrail art-workflow sprites --sheet fixtures/workshop/courier-front.png \
  --plan fixtures/art-workflow/courier.json
./mossrail art-workflow mesh --recipe fixtures/art-workflow/cut.json \
  --texture fixtures/workshop/courier-front.png
```

O ateliê usa sprites já fornecidos ou gerados pela ferramenta visual
aprovada. Não desenha um substituto em código. O plano
`mossrail.sprite-workflow/v1` fixa SHA-256, origem, autor, licença declarada,
colunas e recortes com duração. Recortes copiam RGBA sem reamostrar,
inclusive RGB sob alfa zero; use o relatório de caixa alfa para iniciar
um colisor. A caixa não é contorno poligonal. SHA-256 comprova quais
bytes entraram, não atribuição ou direito de distribuição.

`sprites --format png` emite o atlas. `--format aseprite` emite o
JSON Hash de quadros sem giro e sem trim, para o atlas salvo como
`atlas.png`. Use `art-workflow inspect-aseprite --file F --sheet S`
para verificar retângulos e duração, e não seguir caminhos externos
indicados pelo JSON. `--format ora` emite OpenRaster com camadas PNG,
offsets e visão composta. `inspect-ora --file F` enumera hashes ou emite
uma camada original com `--layer NOME`. O leitor preserva camadas
planas com source-over e opacidade plena; recusa ZIP hostil, efeitos e
modos não modelados. São formatos de intercâmbio com Aseprite/Krita;
os testes não abriram esses aplicativos.

O comando de geometria usa o Blender em background e um script fixo
controlado pelo pacote. A receita informa dimensões e deslocamentos,
não código, arquivo executável ou links. O exemplo é geometria de
diagnóstico: diferença CSG, triangulação, redução de LOD, UVs e
normais/tangentes por face. Atribui amostras baricêntricas efetivas.
Opcionalmente, leia os texels de um PNG existente com `--texture`,
ou associe amostras ao receptor mais próximo de um
[lightmap local](ILUMINACAO-3D.md) com `--lightmap`. O resultado é um
bake amostral numérico, não uma textura de produção ou garantia de UV
sem sobreposição.

Use [Direção artística](DIRECAO-ARTISTICA.md) para composição/paleta,
o editor para tilemaps e cenas, [Animação 2D](ANIMACAO-2D-NATIVA.md) e
[3D](ANIMACAO-3D-FLUXOS.md) para curvas/rigs, [Shaders e materiais](SHADERS-MATERIAIS.md)
para grafos e gradientes e [VFX](PARTICULAS-VFX.md) para emissores.
São módulos do fluxo local, não um editor monolítico. Nenhum conector
externo ou upload de arte é disparado pelos testes.
