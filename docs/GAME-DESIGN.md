# Game design estruturado (§62)

Use o analisador para revisar uma proposta antes de implementá-la ou
comparar com testes do jogo. A análise é local e não altera o projeto.
Não é uma execução da cena, da física, do combate nativo ou da IA do jogo.

~~~sh
./mossrail --workspace DIR design analyze --spec ARQUIVO.json --seed 73 --trials 1024
~~~

A seed é inteira de 0 a 4.294.967.295; escolha de 1 a 4.096 ensaios.
São ensaios por nível; o total por análise tem teto de 16.384
ensaios e dois milhões de turnos de orçamento. A entrada tem até
256 KiB. Guarde seed, número de ensaios, revisão do pacote e especificação.
Mantenha esses dados fixos para comparar duas propostas. Use `--require-pass` para que restrições não satisfeitas resultem em
código de saída 3, mantendo o relatório JSON. Uma simulação
com seed é reproduzível dentro do contrato; não é uma estimativa
universal de como jogadores agirão.

## Estruturar a proposta

A entrada é um JSON `mossrail.game-design/v1`, com `title` e estes
campos. Use IDs estáveis e caminhos relativos ao workspace.

| Campo | Conteúdo |
|---|---|
| `mechanics` | Lista de `{id, summary}`: o que o jogador pode fazer. |
| `rules` | Lista de `{id, mechanic, summary}`: regras ligadas a IDs de mecânicas. |
| `objectives` | Lista de `{id, rule, summary}`: critérios ligados a IDs de regras. |
| `progression` | Lista de `{objective, rank, unlock_xp}`: objetivos e degraus explícitos da curva de desbloqueio. |
| `difficulty` | Lista de `{id, combat_pct, reward_pct}`: níveis com modificadores percentuais de combate e recompensa. |
| `economy` | `starting_money`, `purchases` com `{id, price, probability_ppm}` e `rewards` com `{id, amount, weight}`. Peso de recompensa é relativo aos demais, não percentual. |
| `combat` | `player_hp`, `enemy_hp`, `player_damage`, `enemy_damage`, `player_hit_ppm`, `enemy_hit_ppm`, `turn_limit` e `seconds_per_turn`. |
| `restrictions` | Lista de `{id, metric, min, max}`: faixa aceitável para cada métrica. |
| `trace` | Lista de `{id, objective, implementation, test}`: vincula a exigência a um objetivo e aos arquivos reais de implementação e teste. |

Valores em ppm são partes por milhão: 500.000 correspondem a 50%.
O relatório resume distribuições por nível, para interpretar tendência
e cauda separadamente. Os percentis p50/p95 usam o posto mais
próximo; as tabelas esparsas são pares exatos `[valor, contagem]`.
Os vetores `curves.progression` e `curves.difficulty` dão,
respectivamente, os pares rank/XP e as métricas por nível. O combate
e a economia usam fluxos pseudoaleatórios separados. As restrições podem usar `money_median`
(mediana de saldo), `win_ppm` (vitórias por milhão), `reward_p95`
(recompensa no percentil 95), `turns_p95` (duração em turnos no
percentil 95) e `seconds_p95` (duração em segundos no percentil 95).
A duração em segundos é simulada (`turnos × seconds_per_turn`),
não medida no relógio. O jogador age primeiro; uma vitória encerra o
turno antes do contra-ataque. O modificador de combate muda vida e
dano do inimigo, não o acerto. Só há sorteio de recompensa em vitória;
depois o simulador avalia cada compra na ordem declarada, se o saldo
a comportar. Uma cauda alta pode exigir mudar regra, distribuição ou duração mesmo
que a mediana pareça satisfatória.

## Interpretar sem confundir proposta e jogo

- As mecânicas, regras e metas são declarações para revisão. O simulador
  usa apenas o modelo formal fornecido. Não interpreta o texto de
  `summary` como código e não transforma a curva de XP em missões
  automaticamente.
- Pontos de vida, acerto, dano e duração simplificados servem para
  detectar hipóteses ruins de equilíbrio. Não validam colisões,
  animações, IA, renderização, lojas ou comportamento de jogadores.
- A trilha identifica os arquivos por conteúdo: até 64 vínculos,
  4 MiB por arquivo referenciado e 16 MiB no conjunto. Um hash vincula o
  relatório aos bytes, mas não prova que o código satisfaz o requisito
  nem que o teste passou. Execute os testes reais da mecânica e compare
  seus resultados antes de adotar os parâmetros.

## Exemplo reproduzível: proposta para Ronda Neon

Da raiz do pacote, analise a proposta v1 fornecida:

~~~sh
./mossrail --workspace . design analyze \
  --spec demos/portable/ronda-neon/game-design.json --seed 100 --trials 256
~~~

Com a seed e o número de ensaios acima, a fixture de referência
passou pelas restrições nos três níveis. Isso comprova o contrato,
não que o desafio real seja equilibrado. O cenário de simulação
é uma **alternativa de design** para economia e
combate; não altera o jogo Ronda Neon existente. A prova de integração
também executa uma partida nativa separada de 200 quadros, para conferir
o ponto de entrada real. Seu resultado não prova que a economia ou o
combate simulados estejam instalados no jogo:

~~~sh
make -j2
python3 tests/test_mossrail_design_demo.py build/engine
~~~
