# Componentes reutilizáveis

```sh
./mossrail components catalog
./mossrail components catalog --plan fixtures/reusable-components/beacon.json
./mossrail components run --plan fixtures/reusable-components/beacon.json --local-transport
./mossrail components run --plan fixtures/reusable-components/courier.json
./mossrail components run --plan fixtures/reusable-components/native.json --native-check
make test-components
```

Os componentes são módulos opcionais de estado de jogo. Um plano
`mossrail.component-plan/v1` pode instanciar nenhum, um ou vários
componentes de cada tipo, com IDs próprios. `needs` nomeia componentes
cujos estados podem ser lidos. Não existe acesso implícito ao resto do
projeto nem escrita em outro componente: componha várias operações em
uma transação explícita. Cada operação vê as alterações anteriores da
mesma transação. Falha de qualquer operação reverte toda a transação,
não avança o tick e retorna diagnóstico. Um plano inválido falha antes
de aplicar. `expect_revision` fixa o estado de partida da transação.

- **Atores:** personagem, veículo, câmera, interação, habilidade,
  equipamento, objeto de treino fictício e combate de treino.
- **Recursos:** inventário, receita, construção, coleta com recibo de
  uso único por inventário, agricultura, mercado e sobrevivência.
- **História:** diálogo, missão ordenada, XP, tutorial, menu e ajustes.
- **Ambiente:** facção e reputação, furtividade e percepção,
  gerador lógico de entidades e transição de clima.
- **Persistência e pares:** checkpoint, slot com revisão e troca de
  quadros ordenados por par.

O catálogo responde com estado inicial e ações de cada um dos 28 tipos.
As receitas mostram argumentos concretos: a expedição do farol compõe
todos os tipos em uma sessão de recursos e exploração; o correio reutiliza
os mesmos contratos sem agricultura, combate ou multiplayer. A captura de
câmera pode usar personagem ou veículo com a mesma interface de posição.

## Extensão e substituição

Declare `definitions` no plano para introduzir `custom.*` sem editar o
núcleo. Um protótipo aceita estado inicial escalar (inteiro, texto ou booleano)
e ações com regras `set`, `add` com limites, `toggle` e `copy` de um campo
de dependência declarada. A extensão passa pela mesma validação, transação
e checkpoint que os tipos nativos. Não carrega Python ou comandos externos.
O exemplo `custom.beacon` copia o nível já concedido por uma missão,
incrementa pontos e alterna uma flag em uma transação. Use outro ID/instância
em planos independentes para substituir um componente mantendo o contrato;
não se substitui o grafo de um checkpoint antigo. Mudar a definição altera
o hash do catálogo, e a restauração com outro catálogo é rejeitada.

## Fronteiras

`--format checkpoint` gera JSON local; salve-o e retome com
`--restore caminho.json`. A restauração compara checksum, catálogo,
composição, formas e limites. Não é assinatura nem autenticação de
saves vindos de máquina de terceiros. O CLI lê os arquivos do workspace,
não escreve o arquivo por conta própria.

`--local-transport` transporta o recibo de um par declarado a outro em
socket Unix privado desta execução, sem abrir portas, sem servidor e sem
confundir o recibo com autenticação remota. Recebimento valida sequência,
origem/destino, antecedente e checksum e recusa replay. O motor de partidas,
predição e Internet não são fornecidos por esse componente.

`--native-check` liga os dados reais de `engine runtime-check` a personagem
e câmera deste fluxo headless, em um sentido. Não é um sistema genérico de
binding de cada nó do editor. Veículo usa direções discretas; clima, spawn
e percepção são estados lógicos que o jogo/host consome, não efeitos
renderizados ou ray casts automáticos.
