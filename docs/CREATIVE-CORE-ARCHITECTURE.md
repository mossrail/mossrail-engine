# MossCanvas e MossGraph: núcleo do Creative Studio

O mesmo módulo `tools/creative-studio/core.js` roda em Node e navegador. O editor técnico `tools/creative-studio/core-editor.html` abre o JSON por seleção de arquivo; use uma origem estática local com os recursos da mesma pasta. A interface de linha de comando é `node tools/creative-studio/cli.cjs fixtures/studio-grade/creative-core/ronda-document.json fixtures/studio-grade/creative-core/ronda-edits.json`. Ambas usam o registro de documentos tipados, serialização canônica e a mesma avaliação de pixels.

- **MossCanvas:** RGBA original e edição de pixel transacional. **MossGraph:** nós declarativos de fonte, deslocamento, plano ortográfico e composição. O workspace 2D abre o canvas, o 3D mostra a projeção do plano e o híbrido compõe plano espacial e overlay.
- Um lote inválido não deixa alteração parcial. Undo e redo guardam deltas inversos; há snapshot no início e a cada oito ações. A renderização reutiliza nós cujas entradas continuam iguais. Ciclos e referências de tipo incorreto são negados antes de efetivar o lote.
- A régua de paridade usa Node CPU, o canvas do navegador e um passe de WebGL2 com textura RGBA8 inteira. A cena é calculada na CPU e o passe GL valida endereçamento e leitura da apresentação, não computação integral do grafo em GPU. Na prova headless, o driver foi SwiftShader por software, não hardware acelerado.

Para repetir, execute `node tests/acceptance_creative_core.cjs` com Playwright/Chromium e WebGL2 disponível. A variável `MOSSRAIL_CHROMIUM` pode selecionar um binário local com ANGLE/SwiftShader. O caso reutiliza personagens anteriores do Ronda Neon sem reamostragem. Esta é a fundação compartilhada do documento, não o editor unificado final nem um modelador 3D completo.
