# Matriz de referências 151.2
Os estados são por operação e formato, não por número de botões; apenas os recortes testados contam. Reproduza com `tests/acceptance_creative_parity.py` e aponte as instalações de referência pelos argumentos CLI. Guarde a versão de cada executável, o relatório e os limites.

| Referência | Versão | Operação / formato | Fluxo | Qualidade e estado |
| --- | --- | --- | --- | --- |
| Blender | 4.3.2 | Triângulo estático + UV / glTF | Exporta Mossrail e abre em Blender headless | 3 vértices, 1 face, 3 UVs validados; rig, composição e dezenas de operadores não comparados |
| Pixelorama | 1.2.4 | Reexportar PNG RGBA nativo | CLI oficial abre sprite 14×30 e exporta em escala nativa | zero diferença RGBA; launcher não saiu sozinho no modo testado; não valida .pxo, tilemap, animação ou experiências 3D |
| Aseprite | 1.3.18.6 trial | Ler camada / .aseprite | CLI de teste lista camada do arquivo produzido pelo codec Mossrail | leitura restrita, sem teste de exportação pelo trial. Codec Mossrail valida RGBA e cels vinculadas internamente; não suporta grupos, tilemaps, ICC ou tags nesta versão |
| Krita | 5.2.9 (Debian) | OpenRaster → PNG | Abriu a camada ORA e exportou PNG usando display virtual local autenticado | PNG exportado com zero diferença RGBA no sprite 14×30; não valida .kra, filtros, pincéis ou animação |

A tentativa anterior no AppImage 5.3.4.1 ficou bloqueada pelo backend Qt; não conte essa versão como testada. Estados de fluxo e qualidade só cobrem as quatro operações acima.

Ausentes neste escopo: leitura/escrita .pxo e .kra, grupos de camada, blend e tilemaps ASE, verificação visual cruzada de animações e UI. Não anunciar paridade geral. Fontes primárias: [releases do Pixelorama](https://github.com/Orama-Interactive/Pixelorama/releases), [ASE especificação de arquivo](https://github.com/aseprite/aseprite/blob/main/docs/ase-file-specs.md), [limitações do trial](https://aseprite.org/trial/), [Krita OpenRaster](https://docs.krita.org/pt_BR/general_concepts/file_formats/file_ora.html) e [manual glTF do Blender](https://docs.blender.org/manual/en/latest/addons/scene_gltf2.html).
