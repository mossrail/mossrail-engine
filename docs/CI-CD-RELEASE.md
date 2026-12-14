# Pacote local de release

O empacotador de CI recebe artefatos já produzidos pelo build, por caminhos
relativos ao workspace e com SHA-256 informado pelo pipeline. Ele não compila,
não executa os binários recebidos, não publica e não faz upload.

- `mossrail_ci_release.package(workspace, output, spec)` cria um `.tar.gz` novo.
  O diretório de destino deve existir; um arquivo anterior não é substituído.
- `mossrail_ci_release.verify(workspace, path, expected_sha256=None)` confirma
  o manifesto e os checksums sem extrair o arquivo. Informe a SHA-256 obtida
  pelo seu CI se precisar verificar contra uma referência externa.

A entrada `spec` contém `version` (SemVer), `changelog` (`path`, `sha256`)
e `artifacts` (lista de `name`, `kind`, `path`, `sha256`). `kind` escolhe
`binary` (ELF, PE, Mach-O ou WebAssembly identificados pelo cabeçalho) ou
`source` (arquivo produzido pelo `tools/source_release.py`, cujo índice
interno também é conferido). `commit` é opcional e declarativo; não prova
existência ou aprovação de um commit.

O arquivo contém `release.json`, `CHANGELOG.md`, `SHA256SUMS` e os artefatos.
Ordem, modos, horários e cabeçalhos são fixos: as mesmas entradas e a mesma
versão da ferramenta de compressão geram o mesmo pacote. Os checksums não são
uma assinatura digital e não conferem autoridade ao pacote. Não há deploy,
assinatura de loja, atualização de canais remotos nem publicação automática.
