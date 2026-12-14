# Oficina · Paridade 03

A Oficina permanece independente do Godot. Esta entrega abre quatro frentes
reutilizáveis; não declara equivalência com todos os recursos do Godot.

## Editar a hierarquia 2D

Abra `tools/scene-editor.html` em um navegador. Importe um JSON de cena ou
comece pela cena de exemplo. Use a árvore para escolher um nó, arraste no
palco ou ajuste posições, ângulo e escalas no inspetor. O editor exporta o
mesmo formato utilizado pela CLI:

```sh
build/engine scene-graph resolve fixtures/scene-graph/stage.json
```

O editor é de hierarquia e transformações: não edita código, materiais, sprites,
animações ou mapas. A prévia exibe os nós e suas relações, não o quadro final
de um jogo.

## Simular corpos rígidos 2D

`physics/rigid2d.hpp` contém a API de simulação nativa. Separe objetos estáticos
e dinâmicos, defina massa, gravidade, força, impulso, restituição, atrito e
máscara. As colisões AABB usam tempo de impacto dentro de passos fixos para
reduzir a passagem indevida através de paredes finas. A CLI
`build/engine rigid-2d SCENE.json` devolve posições e contatos reproduzíveis.
Exemplo: `build/engine rigid-2d fixtures/rigid2d/landing.json`.
Não use como substituto de física de produção para pilhas densas: há um limite
de resolução por passo. Não implementa rotação, juntas ou formas curvas.

## Trazer uma malha 3D

```sh
build/engine mesh import --in modelo.glb --out modelo.maquette.json --json
build/engine workshop maquette --in modelo.maquette.json --out prova
```

O importador converte a cena selecionada de um glTF 2.0 ou GLB estático,
triangulado e pequeno numa maquete da Oficina. Os testes cobrem transformações,
três larguras de índice, três maneiras de fornecer o buffer e render nativo.
O preset é voltado a modelos low-poly, não a uma engine 3D geral: 384 triângulos
por importação, só cor de base; texturas, rigs, animações, morfos, transparência
e shaders continuam fora deste importador.

## Exportar uma cena

```sh
python3 tools/export_scene.py web fixtures/scene-graph/stage.json --out cena.html --title 'Cena de teste'
python3 tools/export_scene.py linux-x64 fixtures/scene-graph/stage.json --out cena-linux.zip
```

Os dois exportadores validam primeiro com o mesmo núcleo C++. O HTML é um
visualizador interativo independente: mostra a hierarquia e as posições
globais pré-resolvidas, sem servidor. O ZIP leva a cena, o motor Linux x86-64,
um launcher da resolução nativa, licenças e hashes. Nenhum sobrescreve um
destino existente. Isso **não** exporta um jogo arbitrário nem compila o motor
para WebAssembly; também não é APK nativo, exportação Windows/macOS ou teste
em um celular físico.

## Verificação

```sh
make -j4
make test
make test-parity
python3 tests/export_scene.py build/engine --browser # Chromium + Playwright opcionais
# Editor: Node + Playwright/Chromium
node tests/scene_editor.cjs build/engine
```

Base preservada: pacote Oficina Paridade 02. O Trinca publicado não foi alterado.

Evidência nesta revisão: a suíte C++ e os oráculos opcionais existentes
passaram. A física passou 14 cenários e 10 entradas inválidas. A importação
passou os casos válidos com render nativo e rejeitou 27 entradas/mutações.
O exportador criou HTML determinístico e executou a cena via binário Linux
extraído do ZIP. O teste `node tests/editor_math.cjs build/engine` compara
960 transformações da implementação do editor com o C++; a execução do
roteiro de interface depende de um Chromium disponível.
