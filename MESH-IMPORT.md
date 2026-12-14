# Importação de malha 3D para referência pixel
Frente avançada da Oficina:

```sh
build/engine mesh import --in meu-modelo.glb --out maquete.json --json
build/engine workshop maquette --in maquete.json --out prova
python3 tests/gltf_import.py build/engine
```

O resultado é uma maquete editável e utilizável pela Oficina, não um renderizador PBR ou um jogo 3D completo. A segunda linha usa o raster ortográfico nativo com profundidade, três vistas e PNGs transparentes a 1×/4×, para a equipe de pixel art revisar o volume sem abrir um editor fora da Oficina. A primeira linha não sobrescreve arquivo existente.

## Escopo
- glTF 2.0 com buffer local simples e dentro do diretório do modelo, com Data URI base64, ou GLB 2.0 com BIN embutido. Sem rede, lib externa nem decodificação de texturas.
- Instância por nó, cena default ou primeira, composição pai/filho, matriz afim ou TRS de quaternion unitário, escala espelhada com winding restaurado. Triangulação não automática: primitivas TRIANGLES indexadas ou não, índices u8/u16/u32, POSITION VEC3 f32 inclusive intercalado.
- O material da maquete vem do fator de cor-base linear convertido em rampa de três tons sRGB. Há aviso se textura de cor-base/cores por vértice seriam necessárias. Não é reprodução completa do material original.
- Medidas originais registradas em source_bounds; posição final em maquete é (origem - center) × scale, do relatório normalization. A caixa fica centrada, maior dimensão de quatro unidades, sempre enquadrada nas vistas padrão. Não modificar o arquivo de origem.
- Limites nativos: até 384 triângulos, 32 primitivas e 32 rampas, 256 posições efetivamente referidas por primitiva. Até 1 MiB JSON, 16 MiB de buffers em conjunto e 32 níveis na árvore visitada.
- Sem skins, animação, morph, alpha blend/mask, materiais PBR/texturizados, UV/peso/normal preservado na maquete, Câmeras/luzes glTF, extensões obrigatórias, compressão, sparse ou download de dependências. A geometria renderiza com normais de face e pintura em rampa, não sombras projetadas. A prova de importação não valida paridade 3D com Godot.

O relatório tem hash do documento glTF/GLB, dos buffers na ordem declarada e do arquivo maquete, além das dimensões, contagens, normalização e avisos. O teste usa arquivos autorais gerados na hora e depois consome a saída com a CLI nativa de maquetes.

Referência de formato: [Especificação glTF 2.0, Khronos](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html).
