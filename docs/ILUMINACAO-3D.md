# Iluminação 3D e bake de probes (§16)

```sh
./mossrail lighting bake --scene fixtures/lighting/studio.json
./mossrail lighting bake --scene fixtures/lighting/studio.json --format lightmap
```

O plano `mossrail.lighting/v1` descreve amostras receptoras (posição, normal,
albedo, rugosidade e emissivo), caixas de geometria, câmera, luzes,
ambiente, neblina, exposição e orçamento. A CPU calcula RGB linear e
uma projeção de bake em sRGB8 para consumidores. O lightmap é numérico,
indexado por ID de receptor e hash de origem. Não é uma imagem de arte
nem instala luzes automaticamente no renderer do jogo.

Uma luz pontual, spot, área ou direcional usa orientação, intensidade,
alcance e cor declarados. Spot usa limiares de cosseno do cone. A área
tem nove amostras, e a visibilidade é a fração que chega ao receptor.
O tick desloca luzes por sua velocidade; faça bakes em ticks separados
para inspecionar sombra dinâmica. Ray casting CPU contra AABBs calcula
a oclusão real; o relatório mostra raios bloqueados e a contribuição
sem sombra para comparação. Dois mapas numéricos de profundidade
direcional usam texturas de referência de 8×8 com área coberta distinta.
A luz direta ainda usa os raios exatos, não os dois mapas diagnósticos.

A iluminação indireta usa céu/solo analíticos ou amostragem bilinear de
uma grade panorâmica de radiância. A hora do dia altera a intensidade
ambiente. Os probes informam oclusão hemisférica e distância de contato,
um salto difuso aproximado e reflexão contra o primeiro objeto visível.
Há uma estimativa separada de reflexão contra uma grade de profundidade
ortográfica; ela perde objetos fora da projeção e não equivale a SSR do
framebuffer do jogo. Os receptores planos podem usar o raio refletido.
Volume homogêneo aplica transmissão Beer–Lambert e o tone map usa
exposição fixa ou adaptada à média luminosa das amostras.

O orçamento reserva o máximo de raios antes de disparar consultas;
o relatório separa reservados de usados. A fixture tem sombra total da
luz pontual, sombra parcial da área e spot fora do cone. A outra amostra
vê a fonte pontual. Rode `make test-lighting-bake` para testar também
emissivos, dia/noite, reflexo, profundidade por cascata e projeção
determinística. Esses são cálculos CPU para autoria e validação, não
GI multibounce, hardware RT ou prova de FPS do runtime nativo.
