# Mossrail Creative Studio: guia de entrega

A expansão auditada cobre **§76–153**, com 593 requisitos indexados. O código-base anterior fica preservado na mesma entrega; isso não revalida todos os capítulos da especificação original nem estabelece paridade geral com outros editores.

## Rodar

No checkout completo, compile make -j4 em Debian e execute build/engine --help. Use ./mossrail para consultar capacidades. A API autoral local expõe seu esquema com python tools/mossrail_creative_api.py STORE schema. Para abrir o editor, sirva o checkout por um servidor HTTP local e acesse tools/creative-studio/workbench.html. A referência visual aplicada está em fixtures/studio-grade/unified-editor/user-reference.png. Leia [AGENTS.md](../AGENTS.md) antes de editar.

- [Seis projetos reproduzíveis](MOSS-PRODUCTION-REFERENCES.md), [provas](evidence/studio-152-projects/manifest.json) e [matriz comparativa](MOSS-REFERENCE-PARITY.md).
- [Índice de operação, código, teste, documentação e evidência](MOSS-STUDIO-DELIVERY-INDEX.json).
- [Bibliotecas e avisos](MOSS-NATIVE-MODULES.md), [licença do código](../LICENSE) e [proveniência de arte](../ASSET_PROVENANCE.md).

## Ordem de trabalho

1. Visão antes de congelar formatos, paleta e regras.
2. Documento e raster antes de edição de pixel, tiles, animação e intercâmbio.
3. Malha, volumes, UV e texturas antes de rigs, animação e simulação.
4. Render e composição antes de integrar fluxos híbridos no runtime.
5. Validação independente e release depois das provas no jogo.

O grafo no índice descreve dependências técnicas, não a ordem histórica dos commits. Arte inicial vem de gerador de imagens; não sobrescreva originais. Registre resultado, comando, riscos e falhas. A licença do código não relicencia componentes externos, imagens ou outros assets.

## Aceite

Rode python tools/studio_delivery_check.py --final --execute para conferir ledger, dependências, integridade dos recibos e smoke integrado. Some --ui com Playwright e Chromium instalados; MOSSRAIL_CHROMIUM aceita o caminho de um executável headless. Tire --execute para inspeção estática. Os comparadores externos não estão distribuídos no pacote; versões e operações estão na matriz. O gate não mede uso em aparelhos físicos nem resultado artístico humano.
