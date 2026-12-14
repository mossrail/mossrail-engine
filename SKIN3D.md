# Skin3D: malha ponderada em CPU

```sh
make
python3 tests/skin3d.py build/engine
python3 demos/skin3d/render_frond.py build/engine /tmp/oficina-frond
build/engine pose3d skin --in /tmp/oficina-frond/frond.skin.json --time 0 --time 0.5 --time 1
```

Envelope JSON de versão 1:

- `clip`: documento `pose3d` existente, com hierarquia, pose de repouso e chaves de translação/rotação/escala.
- `vertices`: objetos com `position:[x,y,z]` no espaço global da pose de repouso do esqueleto (não no espaço local de uma junta), e `weights:[["id-da-junta", peso], ...]`. De 1 a 4 pesos positivos por vértice, sem duplicatas; o motor os normaliza.
- `triangles`: triplas de índices inteiros base zero; a topologia não muda.
- Cada amostra devolve as posições deformadas no mesmo sistema de coordenadas da malha original, incluindo o movimento animado da raiz. Fórmula: soma ponderada de `mundo_animado × inversa(mundo_de_repouso) × posição_original`. O bind é calculado sem chaves animadas. Escala não uniforme herdada pode gerar cisalhamento; não se trata o bind como rotação pura. Bases de repouso singulares ou muito mal condicionadas são rejeitadas quando usadas.

O exemplo original é uma folha com 60 vértices compartilhados, 88 triângulos e 3 juntas. A CLI calcula a deformação; o script dá as posições deformadas ao renderizador nativo de maquetes, sem inventar ou animar geometria por quadro em Python. Veja a prova em `evidence/skin3d/` (quadros 112×112 e ampliação por inteiro sem filtragem). Tests: 6 amostras em comparação analítica, pose de repouso com cisalhamento e negativo, separação entre repouso e primeira chave, normalização, repetibilidade e 14 entradas inválidas.

É deformação linear em CPU por amostra, não renderização 3D em tempo real. Ainda faltam importação de skin e pesos glTF, normais/tangentes de vértice animadas, materiais de skin no renderizador ao vivo, skinning na GPU, IK, mistura entre clipes e integração no editor. A prova usa iluminação por face recalculada pela maquete. Não há resultado de comparação com Godot para a malha deformada.
