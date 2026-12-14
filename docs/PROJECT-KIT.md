# Estrutura e lock de projeto

O kit v1 normaliza um projeto existente ou inicia um jogo a partir de uma cópia
selada. Não redesenha assets nem publica nada. O manifesto TOML declara o arquivo
de entrada do jogo; o lock JSON fixa a versão dos arquivos de produção.
Consulte também [o carregador nativo](PROJETO-MANIFESTO-NATIVO.md).

```sh
./mossrail --workspace meu-jogo project migrate --id meu-jogo --entry project.json
./mossrail --workspace meu-jogo project check --strict
# Após revisar alterações intencionais:
./mossrail --workspace meu-jogo project seal

mkdir meu-jogo-novo
./mossrail --workspace meu-jogo-novo project init --id meu-jogo-novo --source meu-jogo
./mossrail --workspace meu-jogo-novo project check --strict
./build/engine --validate meu-jogo-novo
./build/engine --project meu-jogo-novo/mossrail.toml --headless 1 --frames 120 --out saida
```

- `migrate` exige um entrypoint existente. Cria as pastas de produção e as
  categorias de assets do tópico 71, documentos iniciais que faltam e os dois
  arquivos de controle, sem mover fontes nem sobrescrever documentos autorais.
- `init` exige um destino vazio já criado e uma semente local com lock sem
  alterações. Copia apenas bytes declarados e verificados, recria as pastas de
  trabalho, aplica o novo ID e sela a cópia. Não transfere saídas de build nem
  segredos excluídos; requer que a semente selecionada esteja autorizada.
- `check` apenas lê. `--strict` exige também `AGENTS.md`, `README.md` e os cinco
  arquivos estruturais de `design/`. Projetos do BYOA anterior continuam
  verificáveis sem essa opção; inicialize uma cópia para preencher o que falta. `--source` é relativo à pasta atual do terminal, não ao destino.
- `seal` recalcula o lock com substituição atômica após o scan. Rode com os
  arquivos estáveis, sem outro processo escrevendo no mesmo projeto. O lock
  não migra saves, não é assinatura nem prova de qualidade dos documentos.

O lock inclui tamanhos e hashes dos fontes nos diretórios de produção, manifesto
e arquivos explícitos de raiz. Não depende da data nem do caminho absoluto.
`builds/`, arquivos ocultos e nomes/extensões de segredos conhecidos ficam fora
do scan. Links e arquivos especiais nas fontes não ocultas são rejeitados, assim
como colisões de caixa e caminhos em outra partição. O limite de scan é 4.096
arquivos e 256 MiB. As operações são locais POSIX; não executam o que vier nos
documentos. Uma falha ordinária na inicialização/migração remove só os arquivos
criados por ela. A pasta deve permanecer sob posse de um único escritor.

`check` sai com 0 se confere, 3 por divergência e 2 por formato/layout inválido
ou 4 por falha de E/S. Cada classe de divergência contém uma contagem e até 24
caminhos. A estrutura não valida o conteúdo autoral do jogo, não resolve
dependências de terceiros e não representa disponibilidade de outros sistemas
operacionais ou lojas.

Teste: `python3 tests/test_mossrail_project_kit.py build/engine` migra uma cópia
de Ronda Neon, inicializa outra a partir do lock e joga o replay de 200 quadros
até o objetivo. Os testes negativos cobrem drift, caminho inseguro, preservação
de documentos, exclusões, falha sem gravação e rollback ordinário.
