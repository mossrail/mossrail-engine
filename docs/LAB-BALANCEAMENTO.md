# Laboratório de balanceamento local (§65)

A ferramenta testa tabelas de design sem publicar alterações nem iniciar o jogo.
O modelo resolve batalhas por turno; não é um teste do runtime de combate nem
uma previsão do comportamento de jogadores.

```sh
./mossrail balance run --spec fixtures/balance-lab/baseline.json \
  --candidate fixtures/balance-lab/candidate.json --seed 42 --trials 128
./mossrail balance run --spec fixtures/balance-lab/baseline.json \
  --candidate fixtures/balance-lab/candidate.json --format csv > comparacao.csv
```

Cada trajetória começa com o mesmo saldo, inventário vazio e 0 XP. Um poder
declara duas fórmulas afins inteiras `[base, por_rank]` (dano e guarda) e
uma curva de acerto em ppm com interpolação linear inteira entre ranks
1–32. A guarda reduz o dano inimigo até zero. Cada turno usa dois sorteios,
mesmo quando o golpe do jogador já encerrou o combate. O teto de turnos
conta como derrota sem fingir uma vitória. Dano/precisão do poder
substituem os valores do jogador no bloco de combate de compatibilidade;
`arena_ticks_per_turn` mede tempo simulado, não desempenho da máquina.

A XP da vitória ou derrota usa o rank pré-rodada. O primeiro alcance do
rank máximo entra na distribuição de rodadas. Tentativas não concluídas
ficam em `unreached_count`, fora dos percentis. O relatório também mostra
a proporção de alcance para não esconder as falhas através da média.
As trajetórias continuam até o limite de rodadas para observar o saldo,
craft e loot em uma janela comparável.

Vitórias sorteiam um item da tabela de pesos. Uma estratégia pode vender
a unidade recebida ou estocá-la; pode fabricar uma receita com ingredientes
existentes e comprar os faltantes se permitir. Ingredientes e taxa são
cobrados juntos apenas se o saldo cobrir tudo. Referências inexistentes,
ciclos no grafo de receitas e venda acima do preço de compra são rejeitados.
O relatório separa a probabilidade exata por vitória da frequência
observada. A ferramenta independente `tools/loot_balance.py` continua
comparando a distribuição com o RNG nativo para loot de templates.

A/B exige o mesmo conjunto de IDs e usa fluxos separados de combate,
loot e mercado por tentativa e rodada. Uma batalha mais longa não
desloca o sorteio da rodada seguinte. O JSON compara métricas de cada
estratégia; o CSV contém baseline, candidato e diferença. Os limites
dão saída 3 com `--require-pass` se o cenário selecionado falhar
(o candidato, se fornecido). Máximos: 128 KiB por tabela, oito estratégias,
4.096 trajetórias por estratégia e dois milhões de turnos somando cenários.
O recorte de dominância compara proporção de vitória, alcance da meta e
saldo mediano. Um cenário na fronteira não é uma estratégia universal:
tempo, crafting e outros objetivos podem levar a escolhas diferentes.
