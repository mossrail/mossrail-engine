# Grafo de gameplay declarativo (v1)

Fatia do tópico **46** e fundação de uma API tipada do tópico **45**.
Este interpretador local serve para um agente criar, validar e testar
regras de um jogo antes de ligar a saída a um runtime de apresentação.
A versão adota JSON estruturado, sem avaliar Python, JavaScript, código
de shell ou caminhos embutidos no grafo. Não há dependências externas.

```sh
python3 tools/mossrail_visual_script.py inspect fixtures/visual-script/harvest.json
python3 tools/mossrail_visual_script.py run fixtures/visual-script/harvest.json fixtures/visual-script/harvest-inputs.json --trace 32
python3 tools/mossrail_visual_script.py diff fixtures/visual-script/harvest.json fixtures/visual-script/harvest.json
python3 tests/test_mossrail_visual_script.py
```

No exemplo, o lote coleta 2, 3 e 1 sementes em três eventos. A porta
abre **uma única vez** no segundo evento (total 5 naquele momento);
o total final é 6. O trace contém 32 instruções, incluindo paradas.
A fixture é estado lógico de teste, não arte nem alteração de um jogo.

## Contrato

- Um documento de esquema `1` declara `variables`, `signals` e `events`.
  Cada variável tem `type` e `initial`; todos os estados fornecem todas
  as variáveis. Estados podem ser devolvidos como entrada a outro lote.
- Os tipos são `bool`, `int` (inteiro assinado de 32 bits, sem conversões
  implícitas), e `text` (até 256 escalares Unicode). Falhas de faixa
  interrompem o lote; não há wrap silencioso.
- Um evento tem `args` (assinatura tipada), `entry` e `nodes`. As
  chaves e referências são identificadores ASCII. Cada evento
  possui seu próprio escopo de nós. A ordem da lista de entradas vale;
  a ordem das chaves de um objeto não muda sua revisão.
- Operações: `set(var,value,next)`, `branch(condition,then,else)`,
  `jump(next)`, `emit(signal,payload,next)` e `stop()`. A transição
  selecionada é registrada. `emit` cria dados tipados na saída, sem
  reentrada, acesso a serviço ou efeito externo.
- Expressões são objetos de um operador: `const`, `var`, `arg`, `not`,
  `and`, `or`, `eq`, `lt`, `add`, `sub`, `mul`. Expressões
  binárias recebem uma lista de dois elementos; `and` e `or` têm curto
  circuito; igualdade exige operandos de mesmo tipo.
- Inspeção verifica tipos, campos, referências, alcançabilidade e
  pelo menos um `stop` alcançável por arestas. Ela reporta pontos de
  retorno DFS no grafo, não prova terminação sob todos os valores.
  Ciclos condicionais são permitidos e respeitam o orçamento global
  de execução. As mensagens localizam o nó de estouro.
- A entrada CLI usa JSON UTF-8 de até 256 KiB por arquivo, arquivos
  regulares, sem chaves repetidas, extensões ou opção implícita de escrita.
  Até 32 eventos declarados, 128 nós por evento, 128 entradas por lote,
  até 10.000 instruções e 256 sinais por lote. Os argumentos de CLI
  têm ajuda em `--help`.
- O estado de entrada permanece intacto. Um lote que falha não devolve
  estado nem sinais parciais; quem hospeda deve aplicar sinais só após
  sucesso. `--state state.json` recebe o objeto de estado, sem gravá-lo.
- A revisão é o SHA-256 do JSON canônico ordenado. `diff` retorna revisão
  anterior/posterior e alterações com endereços JSON Pointer. O consumo
  dessa saída não edita arquivos. Execução e validação devolvem
  `{ok,result}` ou `{ok:false,diagnostic}` (exit 2 para erros do grafo).
  Traces são opt-in e truncáveis; incluem valores anteriores e novos,
  portanto não passe informações privadas como dados de simulação.

## Evidência e lacunas

A suíte invoca a CLI em subprocessos, testa tipos, nós inválidos, referência
faltante, ausência de parada, diffs, regressão de ordem de chaves, limite,
arquivo duplicado, trace truncado e atomicidade em overflow. Um oráculo
independente compara 100 lotes pseudoaleatórios com a execução lógica.
Não executa no player nativo/Web, não faz bind de gameplay/ECS em tempo real
e não há editor de nós, funções/subgrafos, debug interativo, tags de
animação, shaders ou VFX, geração de código, bindings ou LSP. **Não aceitar
os tópicos 45 nem 46 integralmente com esta implementação.**
