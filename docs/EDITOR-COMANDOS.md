# Paleta e terminal de comandos do editor

Abra **Ferramentas → Paleta e terminal** ou pressione
`Ctrl+Shift+P` (`Cmd+Shift+P` no macOS). O diálogo fica pequeno o
suficiente para retrato e paisagem, com conteúdo rolável quando necessário.
`Escape` ou **Fechar** devolve o foco ao ponto de entrada. No celular,
o menu é suficiente; o atalho não é necessário.

A **Paleta** encontra uma ação pelo nome, sem diferenciar acento, maiúscula
ou minúscula. Também aceita termos como `palco`, `ativos`, `histórico` e
`zoom`. A tecla `↓` entra na lista, `↑` volta à busca no primeiro item,
e `Enter` aciona a seleção. Ações desativadas no editor, como desfazer
sem histórico, não ficam disponíveis.

No **Terminal**, use um identificador por vez. O texto de entrada não é
interpretado como código, HTML, endereço ou argumento. O terminal aciona
exclusivamente controles já existentes do editor, com a mesma disponibilidade,
histórico e saída; ele não reinventa as operações.

| Comando | Ação |
| --- | --- |
| `scene`, `preview` | Mudar entre Cena e Prévia do editor. |
| `assets`, `timeline`, `console` | Abrir a aba correspondente do projeto. |
| `fit` | Enquadrar a cena. |
| `undo`, `redo` | Desfazer/refazer no histórico do editor. |
| `export` | Baixar o JSON da cena pela exportação existente. |
| `help`, `clear` | Listar comandos permitidos ou limpar a saída. |

O terminal é **do editor**, não um shell do sistema nem um executor de
scripts. Não aceita caminhos, parâmetros, concatenação de comandos ou
injeções HTML. O log é textual e guarda até 32 linhas, só na sessão.
Não há rede, nem execução ou configuração externa.

## Integração e teste

O HTML autocontido inclui [estilos](../tools/editor-command-workbench.css)
e [script](../tools/editor-command-workbench.js) após o script principal
do editor, sem depender de carregamento externo. O registro de ações usa
uma lista explícita de seletores para os controles conhecidos. O módulo
tenta instalar uma vez, e `MossrailEditorCommands.install()` é idempotente
se chamado novamente.

```sh
CHROMIUM=/caminho/para/chromium node tests/test_editor_command_workbench.cjs
```

Por padrão o teste abre o editor real em Chromium offline. Se o editor
ainda não tiver os módulos embutidos, o teste integra os mesmos CSS/JS
numa cópia temporária, sem alterar o arquivo-base. Pode passar um HTML
autocontido diferente como primeiro argumento. Perfis de telefone são
emulados; isso não certifica aparelho físico.
