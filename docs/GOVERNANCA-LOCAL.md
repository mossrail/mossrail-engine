# Segurança e colaboração locais

```sh
./mossrail governance verify --plan fixtures/governance/review.json
./mossrail governance verify --plan fixtures/governance/review.json --part access
```

O plano versionado mossrail.governance-plan/v1 agrupa provas de permissão,
quarentena, cota, limites de processos e concorrência. O arquivo não dá
autorização ao agente: o verificador não aplica edições, não emite
aprovações e não escreve no projeto. As sondas de limite, concorrência
e staging usam temporários isolados e removidos. O verificador usa os
mesmos contratos dos fluxos nativos e não aceita um comando, binário ou
programa vindo do JSON.

- **access** avalia a política real por projeto, ator, ferramenta, pasta e
  operação. Distingue escrita não permitida e escopo suficiente mas ainda
  dependente de aprovação independente. O teste nativo aponta uma política
  fixa, usa executável pinado e comprova a resolução em RPC e MCP.
- **import** devolve tipo, forma, tamanho e SHA de dados JSON, texto e CSV.
  Não inclui strings/células, não segue links, não executa conteúdo e
  não manda arquivos para fora. Não é antivírus, sandbox para código ou
  purificação do arquivo de origem.
- **storage** usa inventário pinado e mede a soma aditiva. A sonda opcional
  só grava os arquivos novos na pasta temporária se o conjunto couber
  inteiro; não faz reserva de disco ou impõe cota global ao sistema.
- **limits** roda a operação nativa fixa sob limites Linux de CPU, espaço
  de endereçamento, descritores, arquivo e prazo monotônico. Lê limites
  aplicados e mede RSS via wait4. Não é isolamento por cgroups, cota de
  armazenamento agregada do SO ou medição de RSS como política aplicada.
- **concurrency** usa duas sessões gerenciadas e um revisor em bancada
  isolada. Um commit entra no journal; o escritor atrasado é recusado e
  uma revisão antiga não pode ser reaplicada. Nome de ator do processo e
  revisão são vínculos locais.
- **recovery** verifica a cadeia do journal, o snapshot exato, os rótulos
  de papéis distintos e a revisão viva. O recibo não autentica pessoas,
  não dá autorização ou substitui o rollback explicitamente aprovado.
- **attestation** revalida uma promoção Git local já gravada pelo CAS,
  reconstituindo árvore, ancestralidade e Ed25519. Vincula o rótulo local
  do ator e a impressão digital da chave usada; não afirma que sejam
  pessoas diferentes. Não imprime chave privada ou corpo assinado.

As provas não publicam ramos, não abrem conexões externas e não desativam
as restrições do sistema local.
