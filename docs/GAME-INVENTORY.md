# Inventário de jogos v1

O módulo `tools/game-inventory-runtime.js` é CommonJS no Node e
`globalThis.MossrailInventory` em navegador offline. Usa JSON, inteiros e
operações explícitas; não depende de DOM, RNG, relógio, imagem ou rede. O
jogo aplica os eventos retornados à saúde, combate e interface. Exemplos:

```js
const {create} = require('./tools/game-inventory-runtime.js');
const inv = create({
  version: 1, id: 'forest.v1', slots: 8, maxWeight: 120, equipment: ['main'],
  items: [
    {id:'wood',kind:'material',maxStack:12,weight:2},
    {id:'tool',kind:'equipment',slot:'main',maxStack:1,weight:8,
     rarity:'rare',maxDurability:20,modifiers:{harvest:3}},
    {id:'tea',kind:'consumable',maxStack:4,weight:1,consume:{heal:5}}
  ],
  recipes: [{id:'shape',inputs:[{item:'wood',count:3}],
             outputs:[{item:'tool',count:1}],cost:1}]
});
let state = inv.initial(8); // 8 moedas e inventário vazio.
const result = inv.apply(state, {expectedRevision:state.revision,operations:[
  {op:'add',item:'wood',count:3},
  {op:'craft',recipe:'shape'},
  {op:'equip',from:0,slot:'main'}
]});
// Só o chamador decide se salva/aplica o resultado.
state = result.state;
inv.inspect(state).modifiers; // {harvest:3}
inv.compareEquipment(state,'tool');
```

## Contrato dos dados

- A versão do catálogo e do estado é `1`. Use um novo ID de catálogo
  para mudanças incompatíveis e migre explicitamente seus saves. O
  leitor rejeita versão/ID incorretos, quantidade ilegal, espaço
  preenchido com tipo errado, durabilidade inválida e excesso de peso.
- Um stack ocupa um slot, com campos `item`, `count` e, quando aplicável,
  `durability`. Um slot vazio é `null`. Peso é um inteiro na unidade
  definida pelo jogo e inclui itens equipados. O máximo é 256 slots
  comuns e 32 de equipamento, por inventário.
- A raridade é só metadado, com `common` como padrão. Cada item
  equipável cabe em um slot do catálogo e tem `maxStack:1`. O
  equipamento dura até chegar a zero e se quebra e é removido do
  estado. Um item sem durabilidade nunca usa esse campo.
- `apply` aceita de 1 a 128 operações por lote e requer a revisão
  exata. Copia o estado, valida a cada operação e em caso de erro
  não retorna efeitos de operações anteriores. Os eventos só devem
  ser consumidos depois de o lote ser aceito. O primeiro erro carrega
  `code` e, dentro de uma operação, seu `opIndex` começando em zero.
- `inspect(state,{kind,rarity,sort})` aceita ordenação `slot`, `item`
  ou `weight` (maior primeiro), sem rearranjar o estado. Fornece peso,
  moedas, itens equipados e soma dos modificadores.
  `compareEquipment(state,item)` informa a disponibilidade na mochila e
  a diferença de peso equipado e de modificadores para o equipamento atual.

## Comandos do lote

| Operação | Campos | Comportamento |
|---|---|---|
| `add` | `item,count,durability?` | Preenche stacks compatíveis em ordem fixa e depois slots livres. |
| `remove` | `item,count` | Remove em ordem dos slots comuns; não remove equipamento. |
| `move` | `from,to,count` | Move, divide, junta ou troca stacks inteiros de itens diferentes. |
| `equip` | `from,slot` | Equipa item válido; o anterior retorna ao slot de origem. |
| `unequip` | `slot` | Exige vaga; preserva a durabilidade. |
| `wear` | `slot,amount` | Aplica desgaste; a zero emite `broken` e remove o equipamento. |
| `consume` | `from` | Debita uma unidade e emite `consumed` com os efeitos declarados. |
| `coins` | `delta` | Adiciona ou debita, sem permitir saldo negativo. |
| `craft` | `recipe` | Debita preço e ingredientes, cria saídas; todos os débitos são revertidos se faltar peso ou vaga. |

## Agentes e testes

`node tools/game-inventory-cli.cjs` lê apenas uma solicitação JSON de até
1 MiB em stdin, não altera arquivos e devolve JSON. A solicitação sempre
leva `catalog`, mais os parâmetros abaixo:

| `action` | Campos |
|---|---|
| `initial` | `coins?` |
| `validate` | `state` |
| `inspect` | `state,filter?` |
| `compare` | `state,item` |
| `apply` | `state,batch` com `expectedRevision` e `operations` |

Sucesso: `{ok:true,result:...}` em stdout. Erros: um diagnóstico JSON
em stderr, código de saída 3 para conflito e 2 para outras rejeições.
O estado passa por JSON serializável e validação no carregamento; o
módulo não cria arquivos de save por conta própria. Não use operações
de coleta ou crédito de moedas recebidas de clientes não confiáveis
como autorização de jogo: essas operações pertencem ao chamador.

```sh
node tests/game_inventory.cjs
OFICINA_CHROMIUM=/path/to/chromium node tests/game_inventory.cjs --browser
```

O segundo comando verifica persistência após recarregar uma página
offline e compara resultados do módulo Web com o Node. Não valida
interface, gameplay de combate, armazenamento durável nativo, tabelas
de drop, lojas, baús, trocas entre personagens nem replicação online.
