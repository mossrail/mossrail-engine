# Reducer de combate ficcional por turnos

`tools/combat_rules.py` expõe uma máquina de regras pura e determinística,
sem RNG, rede, desenho, física ou chamadas externas. Um jogo pode
declarar seu encontro em JSON v1 e entregar comandos ao reducer.
O estado anterior não é alterado. A saída inclui estado atualizado,
eventos ordenados e equipe vencedora, quando houver.

```json
{
  "encounter":{
    "version":1,
    "fighters":[
      {"id":"reed","team":"blue","max_hp":12,"armor":1,"abilities":["tap"]},
      {"id":"fern","team":"orange","max_hp":12,"armor":2,"abilities":["tap"]}
    ],
    "abilities":[
      {"id":"tap","kind":"damage","power":5,"target":"enemy","cooldown":1,
       "effects":[{"name":"poison","strength":1,"duration":2}]}
    ]
  }
}
```

```sh
python3 tools/combat_rules.py start encounter.json
python3 tools/combat_rules.py step request.json
python3 tests/combat_rules_test.py
```

Em `step`, mande `encounter`, o `state` completo anterior e
`command`. Um comando é `{"op":"use","expected_turn":0,"ability":"tap","target":"fern"}`
ou `{"op":"pass","expected_turn":0}`. `expected_turn` desatualizado falha;
controle de concorrência e persistência ainda são do host. Na API
Python, `compile_encounter`, `bootstrap` e `reduce` evitam recompilar o
encontro a cada turno. Use IDs dos eventos para conectar efeitos, animação e
som. A configuração cabe a um host confiável; validação estrutural do estado
não é autenticação de snapshots ou proteção contra trapaça.

## Regras

- Ordem dos lutadores é a ordem declarada, circular. Mortos são ignorados;
  se o veneno derruba o próximo, o reducer avança até outro candidato.
  A partida termina quando resta no máximo uma equipe.
- Dano é `max(1,poder-armadura)` limitado à vida restante. Cura é limitada
  à vida máxima; alvo `ally` inclui o próprio lutador, `self` não admite
  outro lutador. Alvos mortos não são permitidos.
- Veneno causa dano sem armadura antes da ação do alvo; atordoamento
  obriga a passar. A duração avança apenas quando o afetado chega a seu
  próprio turno. Veneno mais forte substitui o anterior; com força igual
  vale a maior duração. Os efeitos não somam.
- Uma recarga de N proíbe a habilidade nos próximos N turnos próprios;
  um turno atordoado conta. Erros não consomem o turno.
- CLI: JSON UTF-8 até 256 KiB, arquivo regular, chaves duplicadas rejeitadas.
  Até 32 lutadores e 128 habilidades, potência e vida até 10.000, efeitos
  e recarga até 20 turnos. Validações produzem códigos e campos de origem
  em JSON no stderr, e status 2. Derrota/vitória são resultados normais.

A suíte testa replay de 100 encontros com RNG apenas no gerador de comandos do
teste, incluindo equivalência após serializar o estado, recargas, efeitos,
seleção de alvos e a CLI. O módulo não substitui a batalha de arena existente:
integração C++/Web, colisões, projéteis, VFX, balanceamento e networking ficam
fora desta etapa. O tópico 26 segue parcial.
