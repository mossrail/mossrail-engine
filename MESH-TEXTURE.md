# Texturas estáticas glTF → maquetes da Oficina

Esta extensão amplia a importação base descrita em MESH-IMPORT.md: o caminho de maquete já texturiza superfícies que declarem uma textura PNG de cor-base e TEXCOORD_0. O rasterizador ortográfico é o da Oficina, não uma aparência simulada no navegador.

```sh
build/engine mesh import --in modelo.glb --out maquete.json --json
build/engine workshop maquette --in maquete.json --out vistas
python3 tests/gltf_texture.py build/engine
```

## O que funciona
- PNG em arquivo relativo contido na pasta do projeto, em Data URI PNG ou em bufferView MIME image/png. A maquete produzida é autocontida; não mantém caminhos de textura. O relatório devolve contagem de texturas e hash dos bytes PNG usados.
- UVs TEXCOORD_0 VEC2 float ou normalizados unsigned u8/u16, inclusive com byteStride. Origem do PNG em cima à esquerda, interpolação afim dentro dos triângulos (projeção ortográfica), nearest-neighbor e modos Repeat, Mirrored Repeat e Clamp to Edge.
- Multiplica a amostra RGB sRGB pelo fator de cor-base glTF em luz linear, aplica a intensidade escura/média/clara da maquete (.55/.82/1.0) conforme a normal da face e a luz direcional, reconverte para sRGB e resolve profundidade antes de gravar o pixel. Alpha do PNG não recorta material OPAQUE.
- Editável: em textures cada entrada fornece size em pixels, uma sequência RGB8 hexadecimal em ordem de leitura e wrap_s/wrap_t. Cada mesh aponta seu texture, declara texcoords pareados às posições e, opcionalmente, base_color RGB linear. Os materiais legados continuam em ramps; caixas e malhas sem mapa continuam iguais.
- Limites: até 256×256 / 512 KiB por PNG, 16 texturas, 131.072 texels de origem, 524.288 amostras preparadas para combinações de texturas e malhas. Sem rede ou leitura de imagens externas ao projeto.

## O que ainda falta
Não é PBR: metálico/rugosidade, emissivo, oclusão de material, normal maps, normals suaves do glTF, iluminação dinâmica, sombras, mipmaps e filtros bilineares ainda não entram neste raster. Filtros de blend recebem nearest-neighbor com aviso; textura sem TEXCOORD_0 mantém rampa sólida com aviso. UV alternativo, KHR_texture_transform, imagens JPEG/KTX e transparência alpha MASK/BLEND estão fora do recorte. Esta frente é do caminho estático maquette; não reproduz materiais no modo session3d.

## Prova
Cinco combinações de transporte/UV reproduzem a mesma maquete e quatro RGBA exatos do raster nativo. Um segundo raster, de luz invertida, comprova a atenuação no material. Três modos de contorno são verificados fora de 0..1. Doze casos inválidos não escrevem saída. Também há a prova separada de profundidade e a suíte de maquetes sem textura.

Referência: [glTF 2.0, dados de textura e samplers](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html#textures).
