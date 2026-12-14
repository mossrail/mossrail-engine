# Composição e chiptune (SG-98)

```sh
python tools/mossrail_studio_chiptune.py --job fixtures/studio-grade/music/ronda-chiptune.json --zip >/tmp/ronda-score.zip
python tests/acceptance_studio_music.py
```

A partitura JSON tem quatro compassos a 120 BPM, motivos autorados,
acordes, variação por retrogradação/transposição e quatro vozes de
síntese com envelope. Os eventos de interação e saída vêm da Ronda
Neon nativa e mudam camadas no primeiro compasso elegível. As saídas
são áudio PCM estéreo de oito segundos, MIDI SMF 1 e eventos de tracker
em texto JSON Lines (não projeto proprietário).

O teste mede o primeiro e o último sample do loop, sem salto na emenda,
ataques e caudas declarados, ausência de clipping e trilhas/duração do
MIDI. A rampa de oito milissegundos garante o limite numérico na emenda,
não uma avaliação perceptiva externa. Nenhuma placa de som é usada;
parecer de ouvinte externo continua pendente.
