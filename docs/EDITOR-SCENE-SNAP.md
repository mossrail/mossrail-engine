# Encaixe durante o arrasto no editor 2D

O grupo **Encaixe** no palco escolhe o modo para arrastar o pivô do nó:

- **Sem encaixe** preserva o arrasto existente. Shift continua a
  preservar os valores fracionários da edição livre.
- **Grade** alinha aos múltiplos do passo em coordenadas mundiais. O
  passo é de 1 a 1.024 unidades, padrão 16.
- **Vértice** escolhe o pivô de outro nó ou um canto de sprite/colisor
  a até 12 pixels CSS da trajetória. Os cantos de sprite seguem o quadro
  e a transformação mundial, não a caixa do inspetor.
- **Superfície** projeta o pivô na aresta finita mais próxima a até
  12 pixels CSS. Usa bordas da caixa física 2D (AABB mundial) e do
  contorno geométrico do quadro de sprite. Não é colisão de pixel
  transparente, relevo 3D ou colocação automática do corpo inteiro.

Os três modos operam no espaço mundial e convertem o ponto de volta
para o pai, inclusive sob rotação e escala não uniforme. O nó que se
move e seus descendentes não são alvos. **Alt** suspende o encaixe
enquanto pressionado. O alvo marcado é apenas guia; não entra no JSON da
cena. O arrasto aceito continua sendo uma edição única do histórico
e passa pelas mesmas validações de transformações/colisores.
A geometria é capturada no começo do arrasto; a guia é limpa ao
terminar. Vértice e Superfície não forçam encaixe fora do raio.

```sh
CHROMIUM=/caminho/chromium node tests/scene_editor_snap.cjs \
  tools/scene-editor.html build/engine
```

O teste cobre arrastos no editor em desktop e toque emulado, exporta as
transformações para a resolução nativa de grafo e verifica Desfazer.
Não é teste físico Android nem fechamento integral do tópico 49.
