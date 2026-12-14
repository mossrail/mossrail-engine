# Oficina · Paridade 05

## Jogo e exportação

A arena isolada da Clareira do Lago abre direto no modo solo fácil. Preserva
a arte e regras do Trinca e executa Arena e Combat da Oficina **em JavaScript**;
não é uma nova porta C++ ou Wasm. A partida não publica resultados. O HTML
foi testado offline com toque em retrato e paisagem, incluindo pausa, rotação
sem perder a jogada, partida completa e revanche no Chromium. Sem teste em
dispositivo físico. O jogo publicado não foi modificado.

O exportador de jogo leva HTML e os recursos declarados para um ZIP Web ou
um projeto Android Studio offline. Não compila automaticamente um APK. Leia
[GAME-EXPORT.md](GAME-EXPORT.md).

## Física e animação

`engine rigid-shape-2d SCENE.json` simula círculos e caixas orientadas, com
inércia, impulso angular, atrito e juntas de distância. O solver usa
subpassos discretos: não garante colisão contínua para formas rápidas. Para
caixas sem rotação, o antigo `rigid-2d` ainda oferece CCD. O teste cobre
16 cenários funcionais e nove entradas inválidas.

`engine pose3d sample --in demos/pose3d/arm.json --time 0.5` amostra
translação, escala e orientação (quaternion), propagadas pela hierarquia.
A prova com personagem aplica a rotação a partes rígidas; não deforma a
malha com pesos nem reproduz clipes glTF ao vivo. A amostragem teve 11
instantes × três matrizes globais compatíveis com o Godot em tolerância
de 1e-5 no caso de referência.

## Medição

O relatório de orçamento mede mediana e p95 por decisão ou tick, com
aquecimento descartado e identidade do traço. A
[prova da CPU da Clareira](docs/evidence/arena-cpu.md) mede somente a
decisão síncrona. Não mede FPS, responsividade física ou o mesmo jogo
rodando em Godot. Ainda não há uma comparação ponta a ponta do Trinca
entre os dois motores.

## Texturas 3D

O importador glTF/GLB carrega PNG de cor base e UVs (`TEXCOORD_0`) nos
modelos aceitos pelo renderer de maquetes. O raster usa pixels mais próximos
e iluminação direcional por face; o material pode tingir a textura. Os
testes conferem valores de pixel exatos, repetição/limite/espelho e dados
inválidos. Não inclui PBR, mapas de normais, animação glTF ou deformação
de malha. Consulte [MESH-IMPORT.md](MESH-IMPORT.md).

## Arte no editor de cenas

A Mesa de cenas importa PNGs locais e desenha as imagens ligadas aos nós,
com pivô, transformação e ordem da cena. Spritesheets em linhas podem
trocar de quadro no palco, com opção de pausar e ocultar guias. A câmera
salva o enquadramento e dá uma prévia da região. Mapas básicos em grade
podem ser importados e pintados com os símbolos da sua paleta.

O bloco opcional `visual` preserva imagens, mapas e câmera no mesmo JSON.
A CLI de hierarquia aceita o documento e calcula as transformações;
essa CLI não rasteriza sozinha as camadas visuais. Não é um editor completo
de atlas, cutscenes ou scripts de jogo. A amostra separada da Clareira usa
a imagem e duas folhas de sprites do Trinca privado. O navegador com
toque emulado verificou desenho real do fundo, troca dos quadros, pintura
de um tile, desfazer e exportação de um JSON aceito pelo núcleo da Oficina.
