# Jogabilidade: missões e inventário na mesma transação

O adaptador `tools/gameplay-quest-inventory.js` une as bibliotecas
[Inventário](GAME-INVENTORY.md) e [Missões](QUEST-GRAPH.md) sem banco,
rede ou DOM. Carregue as três em ordem no navegador, ou no Node:
`const {createGameplay}=require('./tools/gameplay-quest-inventory')`.

`createGameplay({version:1,id,revision,inventory,quests,rewards})`
recebe os catálogos dos dois sistemas e um mapa opcional de gratificações:
por ID de missão, até oito operações positivas de adicionar item
(`{op:'add',item,count}`) ou moedas (`{op:'coins',delta}`). Mude a
revisão autoral quando editar o projeto. O estado retornado por
`initial(coins)`, `restore(snapshot)` e `apply` tem uma única revisão
de concorrência e encapsula os dois estados. `inspect(snapshot)` calcula
o diário e os resumos para a interface do jogo.

```js
let state=game.initial(12);
state=game.apply(state,{expected_revision:state.revision,kind:'quest',
                        action:{type:'start',quest:'bench'}}).state;
const result=game.apply(state,{expected_revision:state.revision,kind:'inventory',
                               operations:[{op:'craft',recipe:'plank'}]});
state=result.state;
```

Itens adicionados, removidos, equipados, consumidos e receitas
fabricadas emitem `inventory.added`, `inventory.removed`,
`inventory.equipped`, `inventory.consumed` e `inventory.crafted`
para objetivos, com ID de item/receita e quantidade quando houver.
Esses nomes são reservados; uma ação narrativa não pode simulá-los.
Recompensas não disparam a próxima missão por si mesmas, para evitar
recursão. Se uma recompensa não couber, a ação inteira falha sem
publicar nenhum dos estados, inclusive sem cobrar moedas ou concluir a
missão. Cada entrada aceita até 32 operações e um orçamento de eventos.

O chamador persiste e aplica a resposta; o módulo não define permissões,
economia remota, deduplicação de rede ou integração com o motor C++.
Veja `node tests/gameplay_quest_inventory.cjs` para a prova de fluxo,
rollback, conclusão com recompensa e restauração determinística.
