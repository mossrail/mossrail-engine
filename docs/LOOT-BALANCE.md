# Balanceamento de loot nativo · protocolo 1

Implementa uma parte do [tópico 65](../MOSSRAIL_SPECIFICATION.md): análise probabilística e Monte Carlo determinístico da tabela de loot nativa. É uma ferramenta local para autores e agentes externos, não modifica o projeto nem requer um modelo de IA.

~~~sh
build/engine --new /tmp/mossrail-rogue --template roguelike
python3 tools/loot_balance.py --table /tmp/mossrail-rogue/loot.json --project-seed 73 --palette-size 32 --draws 200000 --first 8
python3 tests/loot_balance.py build/engine
~~~

Passe a tabela JSON referenciada pelo campo `loot` do manifesto nativo; o tamanho da paleta precisa ser o do projeto (16, 32 ou 64). O formato de entrada é o array real da engine, 1–64 linhas com chaves `id`, `weight` e `color`. IDs únicos têm 1–64 bytes UTF-8, pesos inteiros 1–1000, e índices de cor são inteiros da paleta. O utilitário não resolve manifestos nem lê TOML; nem todo arquivo que usa JSON equivalente é válido para outros sistemas do projeto.

## Distribuição e reprodutibilidade

- Usa a mesma inicialização do `Scene`: estado `project_seed XOR 0x991a`, com estado zero remapeado a um. A cada posição, Xorshift32 nativo (deslocamentos 13/17/5), módulo soma total dos pesos, intervalo cumulativo na ordem da tabela. `--first N` retorna prefixo de até 64 atribuições iniciais; não são necessariamente os primeiros itens que o jogador coleta.
- `ideal_probability` é a fração peso/soma. `engine_probability` é a fração exata do ciclo completo de estados não nulos de Xorshift32: cada estado `1..4294967295` produz um resíduo modulo a soma dos pesos, e o numerador é o número de estados nos resíduos atribuídos ao item. Assim, inclui o pequeno viés real do módulo sem percorrer 4 bilhões de estados. Frações são pares [numerador, denominador], sem redução, mantendo os denominadores comparáveis.
- `observed` é a quantidade no prefixo solicitado de sorteios. `error_ppb` é observado/trials menos a probabilidade exata da engine, em partes por bilhão. `total_variation_ppb` é metade da soma das diferenças absolutas, também em partes por bilhão. Ambos arredondam para inteiro, meio para longe de zero, calculados por aritmética inteira. Não são testes de significância ou limites de qualidade automática.
- A análise usa o algoritmo e estado inicial do motor, lê somente um arquivo explícito, e repete os mesmos resultados na mesma versão para a mesma tabela/seed/sorteios. `table_sha256` identifica os bytes analisados, inclusive espaços. Com mais sorteios do que posições do projeto, a análise explora o fluxo do RNG, não uma trajetória real de gameplay. Não prevê loot dinâmico, quantas vezes um item será encontrado, taxas por jogador, economia, batalhas, crafting ou estratégias dominantes.

## Contrato

Uma linha JSON: `version:1`, `ok`, `sampler`, bytes identificados por hash, parâmetros e linhas em ordem original. Entrada JSON UTF-8 em arquivo regular de até 32 KiB, com chaves repetidas, constantes não finitas e frações JSON rejeitadas. Entre 1 e 1.000.000 de sorteios; preview opcional de 0–64. Exit 0 para êxito, 2 para erro. Diagnósticos estáveis: `MR_LOOT_POLICY`, `MR_LOOT_IO`, `MR_LOOT_JSON`, `MR_LOOT_LIMIT`, `MR_LOOT_TABLE`, `MR_LOOT_ROW`, `MR_LOOT_ID`, `MR_LOOT_WEIGHT`, `MR_LOOT_COLOR`. Erros de linha indicam o índice base zero. Erros sintáticos da própria CLI seguem argparse.
