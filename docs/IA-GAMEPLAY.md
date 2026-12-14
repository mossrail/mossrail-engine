# IA tradicional de gameplay (§30)

O simulador de NPCs permite revisar decisões e deslocamentos de
personagens de videogame numa grade 2D. A CLI roda de forma local e
headless, sem modelo remoto, sem rede e sem alterar o projeto jogável.
O relatório é uma prova da simulação declarada, não de que ela já
comanda os NPCs do jogo nativo.

~~~sh
./mossrail --workspace ROOT npc simulate --scenario CENARIO.json --require-goal
~~~

O cenário é um arquivo relativo ao workspace, em JSON estrito
`mossrail.npc-simulation/v1`. Declare:

- `rows`: grade de células livres `.` e sólidas `#`;
  `ticks`, `vision`, `hearing` e `ttl`: duração e parâmetros
  de percepção e memória da simulação. A grade permite até 48 × 48 células,
  de 1 a 120 ticks e de 1 a 8 personagens.
- `actors`: lista de personagens com
  `{id,at,group,leader,offset,patrol,relations,hunger,fatigue,mode,schedule}`.
  Dê IDs estáveis, pontos da grade e, quando configurado, uma
  relação de liderança e deslocamento para o seguidor. Patrulha,
  relações, horário, fome e fadiga são dados do cenário.
- `stimuli`: lista de `{tick,id,at,noise,kind,active}`, com tempo
  e posição declarados. Tipos: `threat`, `ally`, `neutral` e `supply`. Um estímulo no mundo não equivale a um
  estímulo percebido pelo personagem.
- `goal`: `{agent,at}` ou `null`. Use uma meta explícita para
  validar o roteiro com `--require-goal`: a CLI preserva o relatório
  e retorna 3 se a meta declarada não for atingida.

## Decisões e observação

Os seletores `hfsm`, `behavior-tree`, `utility` e
`decision-tree` permitem comparar políticas de comportamento
na mesma entrada. O blackboard reúne a percepção, necessidades, rotina e estado
anterior para depuração. O GOAP é usado no planejamento de ações para
necessidades; o rastro permite distinguir escolhas de alto nível
de um plano de ações. Não são quatro implementações do runtime
nativo nem um editor genérico de grafos HFSM/BT.

A visão é limitada pela linha de visão na grade; a audição depende
do alcance e do ruído declarado, não de acústica 3D. A memória é
limitada por TTL em ticks. O relatório permite observar as reações
ficcionais de perseguir, fugir, procurar cobertura ou seguir rota,
com alvos e ameaças definidos pelo cenário de jogo. Movimento
e próxima etapa de rota usam a grade e o caminho A*; líder e
seguidor continuam sujeitos a obstáculos. O simulador não prova
coordenação livre entre grupos, física contínua ou esquiva entre
corpos de um jogo não modelado.

Compare lado a lado percepções, decisões, estados, planos e posições
nos ticks interessantes. Altere um estímulo ou parâmetro de cada
vez. Uma meta atingida mostra que **este** personagem chegou ao
ponto neste cenário; não prova que todas as rotas estão acessíveis
ou que outros níveis ficarão livres de travamentos. Um rastro sem
erro não substitui a integração e o teste do NPC do jogo.

## Exemplo: posto de vigia

Da raiz do pacote:

~~~sh
./mossrail --workspace . npc simulate \
  --scenario fixtures/npc-simulation/watchpost.json --require-goal
~~~

A fixture usa quatro personagens e as quatro políticas. O sino de
jogo é declarado como estímulo por tick; compare o que cada personagem
consegue perceber, o tempo que o registro permanece na memória e a
posição que guia e seguidor alcançam. Na fixture, o guia atinge a célula [9,1] no tick 6.
A parede não muda o estímulo
emitido, mas muda quais personagens têm linha de visão.
