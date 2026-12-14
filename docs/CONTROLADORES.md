# Controladores de personagens (§24)

```sh
./mossrail controller run --course fixtures/controller/side-course.json
./mossrail controller run --course fixtures/controller/third-person-course.json
./mossrail controller run --course fixtures/controller/side-platform.json
```

O curso `mossrail.controller-course/v1` declara posição inicial dos pés,
modo, mundo e blocos de input. Eixo Y para cima; X/Z no chão. Cada frame
de `mossrail.controller-report/v1` traz estado, posição, velocidade, altura
do colisor, sustentação, ID/normal do contato e posição/direção inteira de
câmera. A CLI não escreve no projeto. Mantenha mesmo código e curso para
reproduzir o mesmo traço, independente de GPU, monitor e relógio.

## Mundo, teclado e estados

O controlador é cinemático e usa caixa ancorada nos pés. Movimento varrido
nos eixos Y/X/Z evita atravessar obstáculos finos, inclusive com os deslocamentos
externos de `root_motion` e `knockback`. O jogo produtor entrega esses vetores
no ponto de entrada, não precisa extrair animações no simulador. O exemplo
tem rampas lineares, degraus sólidos, suporte móvel e volume de escada.
O terreno conhecido no início do tick é estático ou se move com velocidade
inteira declarada. A plataforma carrega o personagem; sobreposição causada
por esmagamento gera diagnóstico, não teletransporte.

Modos: side-scroller (Z fixo), top-down, isométrico (eixos projetados), primeira
pessoa, terceira pessoa e voo. Em cada bloco `repeat`, `x/y/z` valem −1, 0 ou 1.
`run`, `crouch`, `slide`, `dash`, `jump`, `grab`, `climb`, `mantle`
e `vault` são ações lógicas. Água seleciona nado, escadas respondem a Y e
âncoras aceitam `grab` somente no volume. A guarda de teto impede levantar
com colisor maior. Salto aceita curta tolerância após sair da borda e
pedido antes do pouso. Paredes limitam queda ou permitem salto no eixo da
normal. `mantle` e `vault` varrem a folga em altura e caminho à frente;
se bloqueados, a saída é `ledge_blocked`. Dash e manobras na borda são
disparados na pressão, não reaplicados a cada tick da tecla apertada.

O perfil opcional altera velocidades, gravidade, salto, aceleração, freio,
controle aéreo, nado, escalada e vôo dentro dos limites do contrato. Máximo:
1.800 ticks no curso e 300 por bloco, com geometria de caixas/rampas, não
colisão por malha nem física de corpos dinâmicos. A câmera retorna
coordenadas e direção, não imagens. Veja
[Diretor de câmeras](CAMERAS-DE-GAMEPLAY.md) para rasterização de câmeras
nativas. Isso é uma biblioteca local e um runner de avaliação; não substitui
automaticamente os controladores dos templates legados nem valida jogos
em hardware físico.
