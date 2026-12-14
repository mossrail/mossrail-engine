# Starters por gênero

O catálogo contém 40 starters: dez 2D (três nativos), dez 3D, oito de
estratégia e gestão, cinco de veículos e sete multiplayer local. São
pontos de partida com regras editáveis, objetivo, ações e replay, não
40 jogos completos nem um universo com servidores já publicados.

```sh
./mossrail genres catalog
./mossrail genres demo metroidvania
./mossrail genres demo open-world
./mossrail genres scaffold exploration --directory minha-expedicao
./mossrail genres run exploration --script minha-expedicao/input.json
python3 tests/acceptance_genres.py
```

O scaffold exige uma pasta nova. Nos starters de regras ele inclui
`starter.json`, estado inicial e `input.json`; os 3D também incluem
`space.json`, editável pelo motor Space3D. Os três templates C++ existentes
continuam no caminho nativo `build/engine --new DIR --template platformer`
(ou `topdown-rpg`, `roguelike`); a demo do catálogo também cria, valida e
roda 120 ticks desses projetos em staging. Não substitui o código nativo.

## O contrato dos starters

- 2D: plataforma, top-down, roguelike, metroidvania com travas de
  habilidade, RPG de missão e turnos, shoot 'em up por ondas, beat 'em up
  com sequência/contra-ataque, puzzle de caixas, defesa por alcance e
  visual novel de escolhas. O catálogo distingue os dois starters RPG.
- 3D: FPS, TPS, action RPG, soulslike, sobrevivência, horror, aventura,
  stealth, exploração e mundo aberto. Cada um tem regras independentes e
  uma cena técnica própria. O comando registra as ações no módulo de
  regras e também reproduz o deslocamento no Space3D nativo, registrando
  posição, contato com chão e digest do frame. A lógica de gênero não foi
  convertida em C++ nem substitui a simulação do Space3D. O mundo aberto
  usa a função de terreno Mossrail, cache limitado e recarga por digest.
- Estratégia: ordens paralelas RTS, combate em turnos, cidade com
  utilidades, colônia com ração/trabalho, demanda e preço de tycoon,
  cultivo com maturação, diplomacia grand strategy e prazos de gestão.
- Veículos: circuito com gates ordenados, aderência arcade, kart com
  item/impulso, voo arcade com subida/estol, arena de marcação fictícia.
  Não é um simulador de veículos reais.
- Multiplayer: coop, competitivo, arena, party, MOBA, battle royale e
  mundo persistente pequeno. Dois peers AF_UNIX distintos propõem ações;
  a sessão verifica ator e revisão antes de aplicar a regra. Sem
  matchmaking ou servidor externo. O checkpoint fixa o módulo de
  regras e a revisão; pode voltar em outra sessão local para continuar
  com os dois peers. SHA-256 protege integridade acidental, não é uma
  assinatura do host.

As ações declaradas são JSON e têm limite; o oráculo emite recibo de
estado, revisão e hash. O aceite único percorre os 40 starters, verifica
37 vitórias roteirizadas, três replays nativos, dez replays 3D e uma
partida persistente retomada com estado final idêntico. Não cria arte, não
depende de telefone e não abre porta de rede pública.
