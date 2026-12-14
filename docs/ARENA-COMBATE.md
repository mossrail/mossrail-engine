# Arena de combate ficcional (§26)

```sh
./mossrail arena run --scenario fixtures/arena-combat/orchard.json
./mossrail arena run --scenario fixtures/arena-combat/orchard.json \
  --format feedback-track > eventos.json
```

A arena é uma simulação de videogame local em coordenadas inteiras XYZ.
Fixe um eixo para experimentar um recorte 2D. O grafo de combate é um
perfil por ticks, independente do [reducer por turnos](COMBAT-RULES.md).
Acertos comparam caixas em torno da posição do alvo. O orbe varre o
segmento que percorreu no tick, inclusive quando seu passo ultrapassa
a largura inteira do alvo. O feixe ficcional é instantâneo no modelo.
Outras ações incluem curta distância, área e cura de aliado.

A receita `mossrail.arena/v1` declara atores, habilidades e comandos.
Atores têm equipe, raio, vida, escudo, armadura, resistências por tipo
(physical/arcane/frost), energia, mana e stamina. A habilidade descreve
alcance, raio e velocidade em unidades do jogo, recurso, custo, recarga,
windup, carga máxima, combo, multiplicador crítico, stagger,
invulnerabilidade e knockback. `cast` usa `value` para a habilidade
e `target` opcional; `release` solta uma carga pronta, `guard` recebe
`block`, `parry` ou `dodge`, e `lock` fixa um alvo conhecido. Sem
alvo manual ou trava, o modelo seleciona o elegível mais próximo.
O lote é limitado a 600 ticks, 16 atores, 32 habilidades e 512 comandos.

A fila paga recurso apenas na aceitação, inicia recarga no disparo e
encerra carga quando solicitada ou quando atinge o limite. Um cast
interrompido não cobra de novo nem volta depois da recuperação. Bloquear
gasta 8 stamina e dura 4 ticks, aparar 12 por 2, esquivar 16 por 3. Janelas
excluem o tick final. Ordem: esquiva, invulnerabilidade existente, aparo,
bloqueio, resistência, armadura física, crítico, escudo, vida. Bloqueio
reduz o dano para um quarto; perda de vida pode causar stagger. Impacto
no escudo pode acionar invulnerabilidade. O recuo do emissor e empurrão
do alvo são deslocamentos de jogo discretos, não uma simulação de física
de cenário ou animação de personagem.

Cada corte gera hash do estado, dano efetivo, eventos e cues para animação,
áudio e partículas. Hitstop prolonga o relógio de apresentação sem
alterar ticks autoritativos; a maior pausa simultânea vale, não a soma.
A trilha de feedback alimenta o mixer PCM local e pode ser lida por um
consumidor de animação/VFX. O teste toca dois cues nas posições exatas
usando um score procedural de diagnóstico. Isso não produz arte, não
renderiza a arena e não adiciona a lógica automaticamente aos jogos
legados. Não há multiplayer ou netcode nesta rota.

`make test-fantasy-arena` verifica escudo, custos, carga, recarga,
desfechos 2D/3D, fogo amigo, guardas, posição do áudio e determinismo.
