# Espaço 3D e 2.5D no editor

Abra `tools/scene-space-editor.html` no navegador, junto aos seus
arquivos `editor-scene-space.js` e `editor-scene-space.css`, ou use
**Ferramentas → Abrir editor espacial 3D** no editor principal. A ferramenta funciona
offline e não requer conta. Abra um JSON nativo existente; exemplos:

- `fixtures/workshop/scene-space-terrace.json`: Space3D v1 jogável,
  com caixas sólidas/de referência, spawn e um billboard. O billboard
  reutiliza `paper.png`, já existente no diretório da fixture.
- `fixtures/workshop/scene-space-maquette.json`: Maquette v1,
  com caixa, malha triangulada e âncora. Saídas Maquette do importador
  glTF ou da autoria de terreno podem ser abertas dentro dos mesmos limites.

Clique numa parte visível da geometria ou use a lista de elementos.
Arraste a vista para orbitar, alterne ortográfica/perspectiva e
enquadre ou aproxime. A órbita é só para autoria: não grava na
câmera de gameplay nem nas vistas de exportação.

O Inspetor mostra posição mundial e, para caixas e malhas, dimensões.
Edite e use **Aplicar transformação**, que cria uma entrada de
Desfazer/Refazer. Caixas ficam alinhadas aos eixos, como no formato
nativo. A rotação incremental Y da Maquette é gravada nos vértices,
sem alterar a indexação dos triângulos, UVs ou materiais. Spawns,
billboards e âncoras editam posição; tamanho/frames do billboard ficam
intactos. A validação local recusa caixas degeneradas, coordenadas fora
da faixa e alterações que colocam o jogador dentro de uma caixa sólida.

A vista usa guias geométricas, incluindo o retângulo de billboard,
não carrega texturas nem executa simulação. Os caminhos de assets
são preservados no JSON para a execução nativa; salve o export ao lado
dos recursos relativos originais, ou copie-os com o export. O motor
nativo permanece sendo a validação final dos dados/recursos. O editor
não adiciona hierarquia 3D, rig, shaders, documentos de imagem, nem
substitui o renderizador ou a física.

```sh
printf '{"action":"idle"}\n{"end":true}\n' | \
  build/engine workshop session3d --in meu-espaco.editado.json
build/engine workshop maquette --in minha-maquete.editado.json --out maquete-render
CHROMIUM=/caminho/chromium node tests/scene_space_editor.cjs \
  tools/scene-space-editor.html build/engine
```

O gate abre e edita arquivos na interface Chromium offline, exporta os
dois formatos e usa as respectivas CLIs nativas. Inclui seleção no
canvas, rotação de malha, movimento de billboard e âncora, undo/redo,
recusa de spawn em colisão e telefone emulado. Em duas sessões de 60 ticks,
o personagem encontra a mesma caixa sólida no eixo X, mas a parada se
desloca de X=1,7 para X=2,7 após editar a caixa no navegador. O gate
não certifica Android físico nem todo o tópico 49.
