# Câmera e timeline da Mesa no renderizador nativo

```sh
make -j2
build/engine scene-visual render demos/scene-visual/clareira.json --out /tmp/clareira-frame --time-ms 600
```

A Mesa exporta JSON com `version`, `nodes` e `visual`. O comando amostra `visual.motion` (quando há poses), resolve o mesmo grafo hierárquico e enquadra `visual.camera`. Compõe tiles e PNGs na ordem do documento, com alpha e amostragem por vizinho mais próximo, sem limitar as cores a uma paleta de 64. O estágio é renderizado em resolução lógica. Gera `frame.png` e `render.json` num diretório novo, sem sobrescrever. A composição é limitada por dimensões, quadros, quantidade de poses e orçamento de pixels.

O tempo da CLI é em milissegundos e é limitado ao fim de uma timeline existente; não há loop implícito da câmera. Quadro de sprite = parte inteira do tempo em segundos × FPS, módulo quantidade de quadros. Mapas com símbolos desconhecidos deixam transparência. O teste nativo verifica pixels, um pivô rotacionado, posições hierárquicas interpoladas, RGBA e rejeição de folhas/poses inválidas. O teste do editor exporta pelo botão da Mesa e pode conferir a mesma pose na CLI via `OFICINA_NATIVE=build/engine CHROMIUM=/caminho/chromium python tests/scene_editor_production.py`. Não é exportação de gameplay ou promessa de equivalência pixel a pixel com Canvas em qualquer rotação.

A Clareira de exemplo é um trecho de poses de teste com os PNGs originais do Trinca de Barro, trazidos da prévia local autorizada. Não é uma arena publicada, nem uma migração da campanha.
