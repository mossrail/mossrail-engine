# Sistema de build local

```sh
./mossrail build-system plan --profile headless --target engine --jobs 3
./mossrail build-system run --profile headless --target engine --mode full --jobs 3 > build-full.json
./mossrail build-system run --profile headless --target engine --mode incremental --jobs 3 > build-cached.json
./mossrail build-system compare --left build-full.json --right build-cached.json
make test-build-system
```

`run` compila apenas o checkout confiável que fornece a CLI. O projeto de dados
selecionado por `--workspace` não fornece código, Makefile ou flags executáveis.
Use um diretório de cache privado e controlado pelo operador. O caminho do relatório
`artifact` é relativo ao workspace. Os perfis são `debug`, `development`,
`release`, `profiling`, `server` e `headless`; estes dois últimos usam o
mesmo binário sem GUI do perfil release, não um servidor de partidas separado.
`probe` é um build real do teste nativo ECS, não um build completo da engine.

O cache usa arquitetura, perfil, compilador, ferramentas e hash do conteúdo
das fontes incluídas. A mesma entrada pode reutilizar produtos; mudanças em
fontes criam outro slot. O build forçado recompila mesmo que o slot exista.
Os recibos detectam corrupção acidental no cache, não um operador malicioso.
Diretórios importados ou compartilhados não servem de cache. Não há promessa
de builds idênticos entre versões diferentes do compilador, binutils, bibliotecas
ou SO. `compare` verifica entradas relatadas e bytes dos artefatos sem considerar
timestamps, modo ou duração. Não certifica um container hermético.

`--toolchain linux-cross --arch i686 --target probe` gera um objeto ELF32
freestanding usando GCC multilib, sem rodar o binário nem exigir sysroot.
`--arch aarch64` requer GCC/sysroot AArch64 instalado no host; não há fallback.
Nada aqui confirma que o jogo roda em um dispositivo ARM, Windows ou macOS.

`build-system inspect --file PATH` lê ELF ou WebAssembly sem executar código,
mostra formato, arquitetura, SHA-256, tamanho, dependências ELF/WASM declaradas
e IDs/símbolos quando presentes. `split-debug --file PATH --output NOVO --debug
NOVO.debug` exige nomes distintos, inéditos e no mesmo diretório. O original fica
intacto; o ID de build, dependências e CRC do debuglink são checados.

Para empacotar, crie JSON com `{"version":"1.2.0","files":["foo"],"executables":[]}`
e passe `build-system package --plan ARQUIVO --private-key CHAVE`, redirecionando
a saída binária `.tar.gz`. A chave Ed25519 permanece no workspace privado e não
entra no pacote. `build-system verify --file PACOTE --public-key CHAVE_PUBLICA`
só aceita manifesto canônico e assinatura conferida contra a chave confiável
fornecida pelo operador. Não extrai, envia ou publica. A implementação exige
Linux e OpenSSL com Ed25519, comprimindo em um único gzip e limitando o pacote
a 256 arquivos e 48 MiB de conteúdo.
