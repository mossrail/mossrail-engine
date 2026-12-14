# Regras verificáveis de arquitetura

O comando local de auditoria executa provas declarativas por área e
associa o resultado aos 15 princípios da especificação. Cada grupo gera
um recibo rastreável por SHA-256. Um recibo de escopo não equivale a uma
afirmação universal sobre recursos não exercitados.

```sh
./mossrail architecture verify --plan fixtures/architecture/release.json
```

O plano só escolhe verificações registradas; não aceita comandos arbitrários
nem executa comandos descritos em cenas, guias ou recibos. As verificações
podem usar pastas temporárias para provas locais, sem alterar o projeto.

## Superfícies e limites da prova

- **Autoria visual:** comprova o mesmo contrato de dados para hierarquia/transformação,
  mapa, atlas, PNG e amostras de timeline no editor e nas rotas
  programáticas exercitadas. Compara arte opaca no renderer nativo.
  Mudanças de periféricos e layouts do próprio editor não são operações
  de jogo. Comparar contrato não é prometer pixel idêntico entre o editor
  HTML e a implementação nativa em recursos não verificados.
- **Contratos e extensões:** compara as rotas vivas do CLI, RPC e MCP,
  versões de schema, módulos, ferramentas e catálogo de componentes.
  Extensões declarativas são descobertas sem carregar plugins nativos.
- **Dados e inspeção:** abre arquivos explícitos por índice ou hash, pagina
  símbolos e lista um diretório por vez. O teste instrumenta aberturas:
  conteúdos não selecionados não são lidos, mesmo se a pasta for listada.
- **Alterações:** uma edição validada recebe recibo/diff por revisão e ator.
  O teste recusa alteração inválida e escrita sem aprovação, e confirma
  recuperação byte a byte apenas após uma reversão autorizada.
- **Runtime:** testes nativos sem dependências gráficas obrigatórias;
  diagnósticos em JSON e medições do processo são independentes da
  disponibilidade do backend visual opcional.
- **Build:** inspeciona distribuição Web autocontida, hashes do WASM,
  HTML, replay Linux e documento do editor. A inspeção não executa
  inputs; a prova confiável separada constrói o exemplo do checkout e
  usa o Game View offline e o replay real no Chromium.
- **Produção:** todas as superfícies registradas têm produtor e guia
  resolvíveis; o CLI é validado contra a árvore real do parser. O gate
  executa a verificação do ledger e da estrutura modular. Experimentos,
  fixtures e recursos reservados não se tornam recursos distribuíveis
  só porque um arquivo tem nome conhecido.

```sh
./mossrail architecture verify --plan fixtures/architecture/contract.json
./mossrail architecture verify --plan fixtures/architecture/distribution.json
```

A segunda linha exige o pacote local novo em build-arch75/ronda-neon,
que não é parte do código-fonte empacotado. A validação de uso não instala
dependências, não chama servidores e não faz publicação.

O exportador Web confere as importações reais do WASM contra a lista do
player antes de montar o HTML. Uma dependência que o player não oferece,
como relógio WASI, agora causa erro estruturado no build em vez de produzir
uma distribuição que só falha ao abrir. O profiler de arquivos permanece
nativo; o player é determinístico e não precisa do relógio do host.
