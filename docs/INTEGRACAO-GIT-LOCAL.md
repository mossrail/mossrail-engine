# Integração Git local: planejar divergências sem gravar

O operador escolhe três commits locais e os caminhos que quer revisar.
O Mossrail classifica diferenças de arquivo inteiro. Não tenta mesclar
texto, produzir arquivos resolvidos ou criar commits. O resultado serve
para organizar uma revisão humana ou por agente, não para aprová-la.

## Preparar o repositório

Use um repositório Git **bare** local, dedicado e sob controle do
operador, com `refs/heads/mossrail/` provisionado e a ref direta
`refs/heads/mossrail/NAME`. O repositório local precisa conter, como
objetos SHA-1 soltos, os commits, a história necessária para provar a
ancestralidade, as árvores e os arquivos examinados. Não use checkout,
Git remoto, refs empacotadas ou objetos que só existam em packs ou
alternates. Não rode compactação, migração ou outra manutenção
estrutural simultaneamente. O Mossrail não executa Git para buscar
objetos nem aplica configuração, filtros ou hooks do repositório.

## Planejar e inspecionar

```sh
./mossrail --workspace BARE collab merge-plan \
  --branch NAME --base SHA_BASE --local SHA_LOCAL --incoming SHA_ENTRADA \
  --path rooms/demo.json --path docs/design.md > plano.json
```

Forneça três SHAs completos de 40 caracteres. A ponta da ref nomeada
deve coincidir com `--local` antes e depois das leituras. `--incoming`
identifica o outro commit, não uma ref que o Mossrail possa resolver.
`--base` é o ancestral comum explícito escolhido pelo operador:
o comando comprova a ancestralidade nas duas histórias, mas não procura
nem garante que essa seja a base de merge mais próxima. Mudanças de ref
concomitantes não são coordenadas por trava durante o planejamento.

Repita `--path` para cada arquivo relativo que precisar inspecionar,
até 128, com relatório limitado a 512 KiB. Não há descoberta de árvore completa, renomes ou comparação
por linhas. O plano `mossrail.collab-merge-plan/v1` lista hashes,
tipos e tamanhos de arquivos, sem conteúdo, e classifica cada caminho:

| Decisão | Significado no caminho examinado |
| --- | --- |
| `unchanged` | Os dois lados coincidem com a base. |
| `same-change` | Os lados coincidem entre si, mas diferem da base. |
| `local-only` | Só o lado local difere da base. |
| `incoming-only` | Só a entrada difere da base. |
| `conflict` | Ambos diferem da base e entre si. |
| `blocked` | O caminho não pode ser comparado como arquivo regular ou ausente, por exemplo quando é diretório, link simbólico ou submódulo, ou tem um ancestral incompatível. |

Uma diferença de modo executável também é considerada. Uma execução
bem-sucedida pode informar conflitos e bloqueios: consulte os campos
`conflicts` e `blocked`. Mesmo se ambos forem zero, o plano só descreve
os caminhos selecionados e a base escolhida. Isso **não** prova que a
árvore inteira integra sem conflitos, que o jogo funciona ou que a
gravação foi autorizada. No editor, o inspetor de colaboração apresenta
o plano como dados inertes, sem aplicar nada. O campo `plan_sha256`
ajuda a conferir integridade do relatório, mas não autentica quem o
produziu nem quem o revisou.

## Verificar um candidato já criado

Se o operador preparou um commit de merge fora do Mossrail, ofereça o
mesmo plano e escolha explicitamente um lado de arquivo inteiro para
cada conflito do plano:

```sh
./mossrail --workspace BARE collab merge-verify \
  --branch NAME --base SHA_BASE --local SHA_LOCAL --incoming SHA_ENTRADA \
  --path rooms/demo.json --path docs/design.md \
  --plan SHA256_DO_PLANO --candidate SHA_DO_MERGE \
  --resolve rooms/demo.json=incoming
```

O verificador exige os dois pais na ordem local e entrada, vínculo com
o digest revalidado e a versão escolhida em cada conflito, inclusive se
ela remove o arquivo. Caminhos automáticos precisam manter a mudança
do lado correto. Um caminho bloqueado, uma escolha extra ou um conflito
sem escolha impede a verificação. O recibo
`mossrail.collab-merge-verification/v1` cobre apenas os caminhos
enumerados. Não aceita conteúdo híbrido como resolução e não cria
objetos, executa Git ou promove refs. O restante da árvore ainda exige
revisão; esse resultado não é aprovação nem autorização.

## Resolver em separado; atualizar a ref só após revisão

Resolva casos divergentes em um ambiente separado, fora deste comando.
Revise o diff resolvido, verifique a história e rode os testes do projeto
antes de considerar qualquer avanço da ref. O plano não escreve commit
de merge, não escreve em refs e não serve de autorização para gravar um
commit com múltiplos pais. Para verificar a árvore suportada toda e
promover um candidato existente sob aprovação explícita, veja
[merge de árvore inteira](MERGE-ARVORE-INTEIRA.md). Esse caminho não cria
commits e não usa o relatório por escopo como autorização.

As operações existentes de ref são independentes. Ambas apresentam
prévia por padrão:

```sh
./mossrail --workspace BARE collab branch-create \
  --branch NAME --target SHA_INICIAL --operator editor-um
./mossrail --workspace BARE collab branch-advance \
  --branch NAME --expected SHA_ATUAL --target SHA_DESCENDENTE \
  --operator editor-um
```

Somente a decisão explícita do operador de repetir com `--commit`
pode atualizar a ref de destino. A criação exige que ela não exista;
o avanço compara a ponta observada com `--expected` sob trava
compatível com Git, e só aceita um alvo elegível, descendente da ponta
fixada. Se a ponta mudou, refaça a revisão; não há sobrescrita da
divergência. Nenhum desses comandos altera `HEAD`, faz checkout,
busca remoto ou publica. O rótulo `--operator` não autentica a autoria.

Veja também [Segurança e colaboração](SEGURANCA-COLABORACAO.md).
Este é um recorte local do §13, não um sistema completo de integração.
