# Sprites e animação quadro a quadro (SG-80)

```sh
J=fixtures/studio-grade/sprite-replay/ronda-animation.json
python tools/mossrail_studio_sprite_replay.py --job "$J" --zip > /tmp/ronda-poses.zip
python tests/acceptance_studio_sprite_replay.py
```

A folha ImageGen pinada oferece 16 cels. A direção e a sequência são
autoria explícita; as caixas registram o espaço maior da pose de smear
sem recortar o golpe no retângulo da pose vizinha. Cada recorte fonte
preserva os bytes RGBA nativos. O manifesto aponta pivôs e pés, nomes das
poses, duração em ticks, eventos em entrada, variante e política de loop.
Uma pose de corrida está no ar, sem marcador de apoio inventado.

O replay roda a Ronda Neon na engine. Uma cópia temporária conserva os dados
do sprite nativo e elimina sua tinta, para compor a nova pose nos pixels do
cenário renderizado usando a posição e a câmera do replay. O PNG de contato
e o pingente em sua camada são recortes de uma segunda imagem ImageGen.
As prévias do palco aplicam nearest para escala lógica perto de 30 px e
os recortes originais continuam separados para revisão. A variante muda o
cel selecionado; a transição finita do golpe emite o evento uma vez.

O relatório mostra os saltos brutos de pivô nas bordas dos loops, o estado
do pé de apoio e o deslocamento residual após compensação horizontal
limitada a 4 px; o pivô vertical continua preso à telemetria. As duas
transições de locomoção têm mudanças de pose e não são loops idênticos
pixel a pixel. O movimento-base ainda vem da entrada real do jogo; o preview
não instala combate, mudanças de velocidade, integração de colisão
animada ou máquina de animação no jogo final.
