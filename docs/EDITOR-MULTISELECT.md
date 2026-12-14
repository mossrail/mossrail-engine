# Seleção múltipla na Hierarquia

Clique em um nó para selecionar só ele. **Ctrl/Cmd + clique** alterna
um nó no grupo; **Shift + clique** seleciona o intervalo entre a âncora
e a linha clicada. Com Ctrl/Cmd + Shift, o intervalo soma ao grupo. A
seleção por intervalo usa as linhas **visíveis**, inclusive quando há
filtro, e não inclui nós ocultos pelo limite da lista. No celular,
ative **Seleção múltipla** e toque nos nós. Tanto no desktop quanto no
toque, o editor mantém um nó principal e indica os demais selecionados.

O **Inspetor** edita posição, rotação e escala **locais** em conjunto.
Campos com valores diferentes aparecem em branco com indicação de
diferença; sair do campo sem editar não zera nada. Cada nova alteração
é um único commit com validação da cena toda. Erro em qualquer nó ou
descendente (por exemplo, um colisor que se tornaria degenerado)
reverte a tentativa inteira, inclusive a seleção. **Desfazer/Refazer**
restauram o grupo e a cena. A seleção também é preservada no
armazenamento local, sem alterar o esquema de exportação da cena.

Use o campo **Pai**, ou no desktop arraste um nó sobre outro na
Hierarquia. Quando arrasta um nó já selecionado, o editor move todos
os ramos selecionados; se pai e filho estiverem no grupo, o ramo se move
uma vez só e mantém seus vínculos internos. Os valores de transformação
local são preservados; a posição mundial pode mudar com o novo pai.
Descendentes e nós do próprio grupo não podem receber o grupo como
filho. No toque, use **Pai** para reparentear sem arrastar.

**Ações**, clique direito ou **Shift+F10** abrem as ações contextuais;
**Escape** fecha e devolve o foco à linha. **Só este nó** troca para uma
seleção única; **Mover para raiz** remove o pai dos ramos selecionados.
A exclusão segue a hierarquia e pode ser desfeita. Nome, sprite,
colisor, exportação de ramo e gravação de pose continuam operando
sobre um nó por vez. Arrastar no canvas continua sendo uma operação
individual.

```sh
CHROMIUM=/caminho/chromium node tests/scene_editor_multiselect.cjs \
  tools/scene-editor.html build/engine
```

A prova usa Chromium offline em desktop e toque emulado. Exporta o
resultado e valida o grafo no motor nativo. Não é teste físico Android.
