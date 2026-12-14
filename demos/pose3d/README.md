# Poses 3D na Oficina
Amostrador C++ reutilizável de um clip para um conjunto de juntas com hierarquia. Tradução e escala usam LERP; rotação aceita quaternions [x,y,z,w], normalizados, e usa SLERP pelo arco curto. Canais STEP são suportados. A ordem das juntas no resultado corresponde à ordem do documento, mesmo quando o pai foi listado depois. As matrizes 4×4 são column-major e a hierarquia é multiplicada sem decomposição, preservando cisalhamento induzido por escala não uniforme. A transformação local é T×R×S e a convenção é vetor coluna.

```sh
make -j4
build/engine pose3d sample --in demos/pose3d/arm.json --time 0 --time .5 --time 1 --json
python3 tests/pose3d.py build/engine
python3 demos/pose3d/render_character.py build/engine /tmp/oficina-onda-novo
```

## Formato v1
O JSON requer `version: 1`, `duration` positiva e um array não vazio `joints`. `loop` é opcional (padrão falso). Juntas têm um `id` único e `parent` opcional (nulo para raiz); um objeto `rest` opcional descreve `translation`, `rotation` e `scale`, com identidade por padrão. `tracks` é opcional. Cada entrada aponta para `joint` e define um ou mais dos três canais, sem duplicar a junta. Canal é `{"interpolation":"step"|"linear","keys":[[tempo,valor],...]}`; o padrão é linear. Tempos em segundos estritamente crescentes, dentro de [0,duração]. Um canal não declarado preserva o repouso. Canal declarado mantém sua chave inicial antes dela e sua chave final a partir dela. O clip não loopado satura nos extremos; o loop usa tempo positivo módulo duração, sem interpolar automaticamente entre fim e início. Para um loop sem corte, iguale explicitamente as poses do primeiro e último ponto.

A prova visual `render_character.py` usa a saída do amostrador, transforma cubos xyz ligados a sete juntas (incluindo antebraço filho do braço) e dá os triângulos resultantes ao render de maquete já existente. A roupa, rosto, braço e mochila têm materiais de cor, sem texturas. O teste exige ao menos 12 PNG distintos das 16 amostras. A projeção principal é calculada pela Oficina; o GIF ampliado e sua folha, quando Pillow está presente, destinam-se só à inspeção. A miniatura demonstra geometria rígida ligada às juntas, não skinning de vértices, importação glTF de animação, IK, blend de clipes ou integração ao renderer em tempo real.
