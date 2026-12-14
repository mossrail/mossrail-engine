# Ronda Neon, edição de arte gerada

Variante do projeto de demonstração. O original em ../ronda-neon continua
sendo a fixture de regressão. O mapa de colisões, a rota e os controles
são os mesmos; a rua, o telhado, a viajante e o guardião usam arte ImageGen.

- art/original: três originais em resolução maior, sem sobrescrita.
- art/game: preparo de entrada para a grade nativa e transparência dos sprites.
- art/editable: quatro arquivos .pxo de uma camada, reabertos e comparados
  no Pixelorama oficial 1.2.4.
- art/pixelorama: PNG e sidecars JSON exportados. O importador Mossrail pode
  validar estes arquivos e gerar atlas programaticamente.
- art/import: definições para o importador nativo, com mapa de paleta
  explícito. Os recortes não foram desenhados por código.
- art/PROVENIENCIA.json: hashes das artes originais.

Da raiz da engine:

```sh
build/engine --validate demos/portable/ronda-neon-gerador --input demos/portable/ronda-neon-gerador/input.json
build/engine --project demos/portable/ronda-neon-gerador --frames 200 --input demos/portable/ronda-neon-gerador/input.json --out /tmp/ronda-neon-arte 
./mossrail --workspace demos/portable/ronda-neon-gerador pixelorama import --plan art/pixelorama-import.json
```

A edição de arte não adiciona fases, animações de caminhada ou missões.
O sprite de cada personagem tem uma pose de referência; seus movimentos
e interações ainda são conduzidos pela engine.

A versão HTML foi gerada pela mesma CLI do motor. O replay de 200 quadros
chegou à saída e mostrou igualdade de estado, pixels RGBA e áudio PCM
entre Linux e WebAssembly. Entrada foi validada por teclado e toque
emulado; o teste não foi num Android físico. O HTML funciona offline.
