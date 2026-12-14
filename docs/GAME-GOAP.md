# Planejamento GOAP de gameplay

`tools/game_goap.py` é um módulo reutilizável Python, sem dependências de
rede ou de IA generativa. Ele lê um domínio declarativo v1, representa fatos
booleanos e encontra a sequência de ações de menor custo que satisfaz uma
meta. O consumidor pode ser um host local, um agente externo ou um teste.
Nenhum dado de entrada vira comando ou programa.

```json
{
  "domain": {
    "version": 1,
    "facts": ["guard_at_gate", "gate_open", "has_key"],
    "actions": [
      {"id":"patrol_gate","cost":1,"requires":{},"effects":{"guard_at_gate":true}},
      {"id":"take_key","cost":2,"requires":{},"effects":{"has_key":true}},
      {"id":"unlock_gate","cost":3,"requires":{"guard_at_gate":true,"has_key":true},"effects":{"gate_open":true,"has_key":false}}
    ]
  },
  "initial":{"gate_open":false},
  "goal":{"gate_open":true,"has_key":false}
}
```

```sh
python3 tools/game_goap.py plan request.json
python3 tools/game_goap.py apply action.json
python3 tests/game_goap.py
```

A entrada de `apply` é `{"domain":{...},"world":{...},"action":"unlock_gate"}`.
Resultados bem-sucedidos incluem efeitos previstos em `final`. A falta
de um fato no estado significa `false`; falta na meta ou na pré-condição
significa “não restringe”. Pré-condições e efeitos podem definir falso.
Os erros de entrada saem como JSON no stderr, com código e localização.
Uma falha de pré-condição inclui `unmet`, as observações que precisam
ser revistas. `unreachable` significa que todas as alternativas
relevantes foram esgotadas; `limit` significa que um orçamento impediu
a prova e não deve ser tratado como impossibilidade.

Para hosts Python, use `compile_domain`, `plan` e `apply_action`; o
domínio compilado é imutável e pode servir a vários NPCs. Um controlador
chama `plan` quando ganha uma nova meta, revalida a ação proposta contra
o estado atual com `apply_action`, dispara a ação real por ID no jogo e
só atualiza o blackboard quando essa ação termina. Mudanças em
percepção ou falhas de execução devem pedir replanejamento.

## Determinismo e orçamento

- Custo positivo inteiro (1–10000). Busca de custo uniforme; desempate
  por menos passos e, quando ainda igual, ordem determinística de
  descoberta com ações ordenadas por ID.
- 1–32 fatos, até 64 ações; no CLI, até 256 KiB de JSON UTF-8. Não aceita
  membros duplicados, constantes não finitas nem domínios inválidos.
- `limits.max_expansions`: padrão 4096, faixa 0–65536.
  `limits.max_states`: padrão 8192, faixa 1–65536.
  `limits.max_cost`: padrão 1000000, faixa 0–1000000.
  Estados descobertos e avaliações de ações aparecem em métricas.
- Um caminho ainda na fronteira pode não ser retornado se o limite de
  estados impedir provar sua prioridade. Nenhum plano aproximado é
  devolvido como ótimo.
- Os testes conferem 300 domínios pequenos contra um oráculo independente
  por relaxamento do grafo completo, além de entradas inválidas, orçamento,
  consumo de fatos, replanejamento e transportes do CLI local.

Escopo: planejador de GOAP e transição declarativa de fatos. Ainda não
integra física, navegação, sensores, animação ou execução do loop C++;
outros sistemas de IA do tópico 30 continuam abertos.
