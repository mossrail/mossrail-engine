# Gates de qualidade visual

O fluxo local verifica renders e interfaces reais, sem pontuar estética ou
gerar imagens de jogo. Use o resultado para localizar regressões antes de
publicar. O material artístico permanece no projeto.

```sh
make
CHROMIUM=/caminho/do/chromium make test-visual-quality PORTABLE_BUILD=/caminho/do/build-web
```

O build portátil precisa corresponder ao exemplo Ronda Neon. Gere-o por
[`tools/build_portable_runtime.py`](../PORTABLE-RUNTIME.md) com a toolchain WASI
configurada. Os gates de desktop dependem de Python e Pillow; a validação de
editor e Web precisa de Playwright, Chromium e Node configurados; o pré-voo de
shaders precisa de EGL/GLES no computador de validação. A ausência dessas
dependências não significa aprovação.

1. **Referências PNG.** O comparador emite contagem/área divergente, caixa das
   diferenças, tamanho esperado e tolerâncias de canal/alpha sem reamostrar.
   Veja o [comparador](VISUAL-DIFF.md).
2. **Cenas.** Dependências e contratos suportados pelo renderer são checados
   antes do render. As provas nativas medem visibilidade, recorte e cobertura
   entre sprites em vez de inferir tudo da posição do nó. Veja os
   [contratos de cena](SCENE-VISUAL-QUALITY.md).
3. **Interface.** Chromium mede fonte, visibilidade de texto, cortes, áreas
   seguras e layout em viewports distintos. A emulação não é teste em Android
   físico ou de recortes de câmera reais. Veja o [gate de interface](UI-QUALIDADE-CHROMIUM.md).
4. **Shader.** Compilação e link GLSL ES em uma ferramenta de pré-voo.
   Separado do renderer nativo de software; não indica que um shader arbitrário
   pode ser executado dentro da engine. Veja o
   [pré-voo de GLSL ES](SHADER-QUALITY.md).
5. **Paridade.** O replay Ronda Neon compara bytes RGBA do Linux e do canvas
   WASM em desktop, retrato e paisagem, preservando resolução e proporção.
   São cinco ticks por viewport, sem interpolar o raster.

O runner integrado falha se qualquer prova falhar e retorna um JSON com os
resultados. Tanto os casos positivos quanto as regressões são executáveis
localmente. Nenhum gate posta na rede ou substitui a revisão humana de arte.
