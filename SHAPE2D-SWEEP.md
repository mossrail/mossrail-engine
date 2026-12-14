# Forma 2D: broadphase de varredura

O motor de círculos e caixas orientadas agora seleciona candidatos por intervalos em X e Y antes do teste circular antigo. Os limites usam o raio circunscrito com arredondamento para fora; uma caixa girada não some da consideração. A resolução percorre os pares selecionados na mesma ordem dos IDs do iterador anterior, importante em um solucionador iterativo. Não foi trocada a física de contato, o integrador, as juntas nem a captura de contatos.

A CLI mantém o formato antigo por padrão. Use `"stats":true` no objeto raiz para receber as contagens de pares candidatos e testes geométricos durante toda a simulação. Em `"config"`, `"broadphase":"brute"` executa o caminho de referência, e `"broadphase":"sweep"` força o novo (padrão).

```sh
make
python3 tests/rigid_shape2d.py build/engine
python3 tests/rigid_shape2d_sweep.py build/engine
```

30 cenas de CPU deram o mesmo estado serializado de corpos e contatos nos dois caminhos. No teste esparso de 128 corpos, a seleção passou de 32.512 para 4 testes de pares candidatos em quatro subpassos; os testes geométricos seguintes permaneceram iguais. A métrica não inclui as comparações entre intervalos usadas pela própria varredura, não é tempo de quadro e não é comparação com outro motor. Em cenas densas, o custo continua quadrático no pior caso. O teto de entrada para corpos e trabalho permanece. Colisão contínua de caixas giradas e círculos ainda não foi implementada: a varredura é no estado discreto do subpasso, não no volume percorrido entre passos.
