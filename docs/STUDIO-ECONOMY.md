# Progressão e economia de jogo (SG-95)

```sh
python tools/mossrail_studio_economy.py --job fixtures/studio-grade/economy/relay-economy.json
python tests/acceptance_studio_economy.py
```

A prova começa sem recursos para a receita, emite drops por raridade e
XP com limiares de nível, faz crafting atômico e libera o kit. Uma
tentativa repetida com prêmio adulterado não gasta tempo nem recebe
itens/XP/moedas. O recibo reconcilia o saldo inicial, entradas e saídas.
Sequências de vitórias/derrotas alteram o nível da próxima tentativa
com cooldown; a política amostral aplica esse ajuste de forma limitada.

No laboratório pareado de 64 sementes por estratégia, o caminho
cauteloso concluiu 51/64 e o rápido 36/64. Entre as conclusões, as
medianas foram 300 e 170 ticks, respectivamente. Os outros casos
foram censurados pelo horizonte, não classificados como impossíveis.
O saldo e o índice entre fontes e sumidouros medem pressão monetária
nominal, não inflação de preços de um mercado real. A Ronda Neon
também confirma na engine as concessões de XP do guardião e da saída;
as receitas novas são um laboratório separado.
