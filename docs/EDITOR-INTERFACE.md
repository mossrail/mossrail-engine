# Interface principal do editor

O editor local abre sem rede em `tools/scene-editor.html`. Os controles
de base, a cena e a arte existentes permanecem. As novas opções textualizadas
são integradas ao próprio HTML, sem depender de carregar outro site.

- **Cena / Prévia / Jogo:** Cena edita a base, Prévia toca a animação,
  Jogo recebe o `index.html` de um build portátil Mossrail criado por
  [`build_portable_runtime.py`](../PORTABLE-RUNTIME.md). Escolha apenas builds
  locais confiáveis. O editor extrai somente o módulo WASM, valida a interface
  exportada e inicia o player revisado em iframe sandbox sem origem
  compartilhada, com política offline. Não executa o HTML ou scripts trazidos
  no arquivo. Sair da aba encerra o player; a cena em edição não é alterada.
- **Organização:** mantenha a hierarquia, a seleção e o inspetor enquanto
  muda os painéis, tema ou workspace. O [modo de layout](EDITOR-WORKSPACE.md)
  oferece encaixe, flutuação e espelho de leitura do Palco em outra janela.
- **Comandos e busca:** a [paleta e o terminal](EDITOR-COMANDOS.md) acionam
  operações permitidas do editor. Não são shell do sistema.
- **Edite grupos:** Ctrl/Cmd, Shift ou o modo de toque para
  [selecionar e editar vários nós](EDITOR-MULTISELECT.md). Ações de contexto,
  arraste na hierarquia e uma unidade de undo para edição em lote preservam
  as regras da cena.
- **Histórico e recuperação:** no menu Ferramentas, inspecione ações aceitas
  desta sessão e acione undo/redo ou restaurar o backup anterior. Uma
  restauração manual é reversível. Se o autosave primário chegar inválido,
  o editor tenta recuperar a revisão anterior validada. Backup depende da
  quota de armazenamento local; exportação continua a opção para projetos
  grandes, arquivos e compartilhamento.

O HTML é autocontido. Após editar os módulos `tools/editor-*.js` e CSS da
interface, rode `python3 tools/embed_editor_workbench.py`. A opção
`--check` verifica reprodução do HTML sem sobrescrever.

```sh
CHROMIUM=/caminho/chromium make test-editor-workbench PORTABLE_BUILD=/caminho/build-web
```

O gate roda no Chromium offline, usa a cena real e um build real WASM de
Ronda Neon, verifica controles, exportação, edição, recuperação e layouts
emulados. Ele não mede Android físico ou um segundo monitor físico, nem
representa redesenho completo do editor.
