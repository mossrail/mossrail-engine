# Espaços de trabalho do editor

Abra **Ferramentas → Layout do editor**. O primeiro acesso mantém o tema,
a geometria, os assets e a composição originais. É possível:

- Trocar Hierarquia, Inspetor e Projeto entre os encaixes esquerdo,
  direito e inferior; encaixar sobre outro painel troca seus lugares.
  O Palco só se encaixa no centro. Os encaixes seguem a grade responsiva.
- Soltar qualquer um dos quatro painéis como janela flutuante. Arraste
  sua barra ou dê foco à barra e use as setas (Shift move em passos
  maiores). **Fixar** retorna ao encaixe sem desmontar o formulário ou o
  canvas. Janelas acompanham os limites da tela. Em telas abaixo de
  641 px de largura ou 481 px de altura, elas voltam aos encaixes, e
  recuperam a preferência quando há espaço.
- Escolher Original, Grafite ou Alto contraste. Só muda a interface,
  sem recolorir pixels de cena. Os nomes de tema não significam uma
  certificação WCAG do editor completo.
- Salvar, carregar ou excluir até 12 layouts nomeados por navegador/origem.
  **Restaurar layout original** volta ao desenho original sem excluir as
  configurações nomeadas. O arquivo JSON da cena é independente da
  configuração do editor. Se o navegador bloquear armazenamento local,
  as mudanças valem só na sessão.
- **Espelhar Palco em janela** abre uma prévia ao vivo e somente leitura,
  com os mesmos pixels do canvas do editor. Mova a janela pelo sistema
  operacional para outro monitor, se houver. Um navegador pode abrir em
  aba ou bloquear a janela; não solicita acesso à topologia de telas.
  Não distribui janelas editáveis entre monitores. Não usa rede.

Os fontes `tools/editor-workspace.css` e `tools/editor-workspace.js` são
embutidos depois do estilo padrão e do script original de
`tools/scene-editor.html` para permitir uso local no HTML único.
Scripts auto-inicializam se os quatro painéis estão na grade original.
A configuração vive em `mossrail-editor-workspaces-v1` no localStorage,
independente de scene saves. Nenhuma nova arte foi usada.

## Prova

```sh
OFICINA_CHROMIUM=/caminho/chromium node tests/test_mossrail_editor_workspace.cjs
```

O teste usa o editor de verdade em Chromium/Playwright: grid original,
troca dos encaixes, mover por teclado e mouse, persistência após recarga,
aplicar/excluir layout, flutuar/fixar o Palco e Projeto, espelho em popup
com comparação dos pixels, e retorno ao encaixe em viewport compacta.
Há também teste de tema e encaixe em viewport móvel emulada, sem aparelho
nem monitor físico. Não é prova de arrastar a janela entre monitores reais.
